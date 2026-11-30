import json
import unittest
from datetime import date

from clasificar import annotate, assess_tone_and_stance
from paginas import Page, article_from_page, date_value, public_url, url_date
from recolectar import discover_lists, discover_wordpress_posts, projection, rss_records


class ArticleTest(unittest.TestCase):
    def test_original_date_timezone_and_precision(self):
        self.assertEqual(date_value("2026-11-30T02:15:00Z").isoformat(), "2026-11-29T22:15:00-04:00")
        self.assertEqual(date_value("27 de noviembre, 2026 - 16:52").isoformat(), "2026-11-27T16:52:00-04:00")
        self.assertEqual(date_value("noviembre 29, 2026 17:17").isoformat(), "2026-11-29T17:17:00-04:00")
        self.assertEqual(date_value("29/11/2026 14:50").isoformat(), "2026-11-29T14:50:00-04:00")
        self.assertEqual(url_date("https://example.test/politica/20261129/article.html"), date(2026, 11, 29))

    def test_public_link_and_editorial_body(self):
        base = "https://example.test/"
        address = base + "politica/20261129/noticia-de-prueba.html"
        markup = """
          <meta property="og:type" content="article">
          <link rel="canonical" href="?utm_source=correo">
          <article>
            <h1>Rodrigo Paz anuncia un acuerdo en Tarija</h1>
            <div class="qdate">29 de noviembre, 2026 - 11:02</div>
            <div class="anf-arti-content">
              <p>El Órgano Ejecutivo anunció un acuerdo tras reunirse con representantes.</p>
            </div>
            <aside><p>Contenido ajeno al cuerpo del artículo que se debe descartar.</p></aside>
          </article>
        """
        article = article_from_page({"home": base, "article": r"^/politica/[0-9]{8}/[^/]+\.html$"}, address, markup)
        self.assertEqual(article["url"], address)
        self.assertEqual(article["publishedAt"], "2026-11-29T11:02:00-04:00")
        self.assertNotIn("Contenido ajeno", article["text"])
        analysis = annotate(article, "politica")
        self.assertEqual(analysis["department"], "Tarija")
        self.assertEqual(analysis["actors"], ["rodrigo-paz", "ejecutivo"])
        self.assertIsNone(analysis["sentiment"])

    def test_list_metadata_and_private_projection(self):
        page = Page('<ku-card url="/politica/nota" created-at="29/11/2026 14:50"></ku-card>')
        self.assertEqual(page.link_times["/politica/nota"], "29/11/2026 14:50")
        self.assertIsNone(public_url("https://example.test", "https://otro.test/nota"))
        child = {"id": "n1", "url": "https://example.test/nota", "text": "Texto reservado", "author": "Autora"}
        source = {"id": "medio", "name": "Medio", "url": "https://example.test", "diagnostics": "Privado"}
        actor = {"label": "Referente", "type": "Institución", "notes": "Privadas"}
        public = projection({"schemaVersion": 1, "generatedAt": "", "sources": [source],
                             "actors": {"actor": actor}, "articles": [child], "lastRun": {"errors": []}})
        self.assertEqual(public["articles"], [{"id": "n1", "url": "https://example.test/nota"}])
        self.assertEqual(public["sources"], [{key: source[key] for key in ("id", "name", "url")}])
        self.assertEqual(public["actors"], {"actor": {"label": "Referente", "type": "Institución"}})
        self.assertNotIn("lastRun", public)

    def test_classification_requires_explicit_assessment(self):
        self.assertIsNone(assess_tone_and_stance({"text": "“Es lamentable”, dijo el dirigente."})["sentiment"])
        self.assertIsNone(assess_tone_and_stance({"text": "Es preocupante. Es alentador."})["sentiment"])
        self.assertEqual(assess_tone_and_stance({"text": "Es alentador. Merece reconocimiento."})["sentiment"], "positive")
        self.assertEqual(assess_tone_and_stance({"section": "Noticias", "text": "Respaldamos a Rodrigo Paz."})["stance"], {})
        self.assertEqual(assess_tone_and_stance({"section": "Opinión", "text": "No apoyamos a Rodrigo Paz."})["stance"],
                         {"rodrigo-paz": "negative"})
        self.assertEqual(assess_tone_and_stance({"section": "Opinión", "text": "Respaldamos a Rodrigo Paz y a Edman Lara."})["stance"], {})
        self.assertEqual(assess_tone_and_stance({"section": "Editorial",
                         "text": "El Gobierno de Rodrigo Paz, pese al nuevo anuncio, sigue siendo un gobierno sin rumbo."})["stance"],
                         {"ejecutivo": "negative"})
        self.assertEqual(assess_tone_and_stance({"section": "Editorial", "text": "Rodrigo Paz no se equivocó."})["stance"], {})

    def test_specific_body_overrides_layout_selectors(self):
        for name in ("entry-content no-share", "qtexto pt-3", "t-content__body"):
            with self.subTest(name=name):
                page = Page(f'<div class="layout-with-sidebar"><article><div class="{name}">'
                            '<p>El bloque de lectura se reconoce a pesar de las clases de la plantilla.</p>'
                            '<aside><p>La publicidad anidada se descarta.</p></aside>'
                            '</div></article></div>')
                self.assertEqual(len(page.paragraphs), 1)
                self.assertEqual(page.paragraphs[0][0], 2)

    def test_feed_keeps_original_timestamp_author_and_text(self):
        class Feed:
            source = {}

            def candidate(self, base, href):
                return public_url(base, href)

        url = "https://example.test/feed/"
        xml = """<rss xmlns:dc="urn:author" xmlns:content="urn:content"><channel><item>
          <title>Noticia de prueba</title><link>https://example.test/noticia</link>
          <pubDate>Mon, 30 Nov 2026 02:10:00 +0000</pubDate><dc:creator>Autora</dc:creator>
          <content:encoded><![CDATA[<p>Este es el cuerpo completo que devuelve el canal.</p>]]></content:encoded>
          </item></channel></rss>"""
        article, = rss_records(Feed(), url, xml)
        self.assertEqual(article["publishedAt"], "2026-11-29T22:10:00-04:00")
        self.assertEqual(article["author"], "Autora")
        self.assertIn("cuerpo completo", article["text"])

    def test_headline_archive_only_accepts_linked_headings(self):
        page = Page('<h3><a href="/2026/11/29/noticia">Titular <em>completo</em></a></h3>'
                    '<div class="jeg_meta_date"><a href="/2026/11/29/noticia">noviembre 29, 2026 17:17</a></div>'
                    '<nav><a href="/2026/11/29/otra">Enlace lateral</a></nav>')
        self.assertEqual(page.headline_links, {"/2026/11/29/noticia": "Titular completo"})
        self.assertEqual(page.link_times, {"/2026/11/29/noticia": "noviembre 29, 2026 17:17"})

    def test_daily_archive_can_have_articles_after_empty_first_page(self):
        class Site:
            home = "https://example.test/"
            source = {"sections": [], "dailyArchive": True, "paging": "wp"}

            def fetch(self, address):
                if address.endswith("/page/2/"):
                    return '<a href="/2026/11/noticia">Titular de prueba</a>'
                return "<nav>Archivo diario</nav>"

            def candidate(self, base, href):
                return public_url(base, href)

        found = []
        discover_lists(Site(), lambda _, url, section, stamp: found.append(url),
                       date(2026, 11, 23), date(2026, 11, 23), 3)
        self.assertEqual(found, ["https://example.test/2026/11/noticia"])

    def test_wordpress_archive_uses_original_date_and_respects_protected_content(self):
        class Site:
            home = "https://example.test/"
            source = {"wordpressPosts": "/wp-json/wp/v2/posts"}
            rate_limited = False

            def fetch(self, address):
                return json.dumps([{
                    "id": 42,
                    "link": "https://example.test/2026/11/noticia",
                    "date_gmt": "2026-11-30T02:15:00",
                    "title": {"rendered": "Titular &amp; contexto"},
                    "content": {"rendered": "<p>Este contenido se declara protegido.</p>", "protected": True},
                    "_embedded": {
                        "author": [{"name": "Autora"}],
                        "wp:term": [[{"name": "Economía", "taxonomy": "category"}]],
                    },
                }])

            def candidate(self, base, href):
                return public_url(base, href)

        day = date(2026, 11, 29)
        article, = discover_wordpress_posts(Site(), day, day)
        self.assertEqual(article["publishedAt"], "2026-11-29T22:15:00-04:00")
        self.assertEqual(article["title"], "Titular & contexto")
        self.assertEqual(article["author"], "Autora")
        self.assertEqual(article["section"], "Economía")
        self.assertIsNone(article["text"])


if __name__ == "__main__":
    unittest.main()
