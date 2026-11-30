"""Recolecta publicaciones públicas y genera el corpus JSON de Pulso de Bolivia."""
import argparse
import gzip
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from itertools import count
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from clasificar import ACTORS, annotate, assess_tone_and_stance
from paginas import BOLIVIA, Page, article_from_page, clean, date_value, host_key, public_url, url_date


ROOT = Path(__file__).resolve().parents[1]
USER_AGENT = "PulsoBolivia/1.0 (recoleccion editorial)"
BASELINE = date(2026, 11, 16)
LIMIT_BYTES = 28 * 1024 * 1024


class SiteUnavailable(Exception):
    pass


class RedirectWithinHost(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, target):
        if not public_url(request.full_url, target):
            raise SiteUnavailable(f"redirección fuera del dominio: {target}")
        return super().redirect_request(request, response, code, message, headers, target)


class Site:
    def __init__(self, source):
        self.source = source
        self.home = source["home"]
        self.pattern = re.compile(source["article"])
        self.opener = build_opener(RedirectWithinHost())
        self.last_fetch = 0
        self.delay = max(0.45, source.get("delay", 0))
        self.rate_limited = False
        self.robots = RobotFileParser()
        robots_url = urljoin(self.home, "/robots.txt")
        try:
            text = self.request(robots_url)
        except HTTPError as exc:
            feed_is_public = source.get("feedOnly") and exc.code in (401, 403)
            if exc.code not in (404, 410) and not feed_is_public:
                raise SiteUnavailable(f"robots.txt HTTP {exc.code}") from exc
            text = ""
        self.robots.parse(text.splitlines() or ["User-agent: *", "Disallow:"])
        self.delay = max(self.delay, self.robots.crawl_delay(USER_AGENT) or 0)
        self.errors = []

    def request(self, url):
        time.sleep(max(0, self.delay - (time.monotonic() - self.last_fetch)))
        self.last_fetch = time.monotonic()
        with self.opener.open(Request(url, headers={"User-Agent": USER_AGENT,
                                                   "Accept-Encoding": "identity"}), timeout=12) as response:
            payload = response.read(LIMIT_BYTES + 1)
            if len(payload) > LIMIT_BYTES:
                raise SiteUnavailable("respuesta demasiado grande")
            if payload.startswith(b"\x1f\x8b"):
                from io import BytesIO
                with gzip.GzipFile(fileobj=BytesIO(payload)) as compressed:
                    payload = compressed.read(LIMIT_BYTES + 1)
                if len(payload) > LIMIT_BYTES:
                    raise SiteUnavailable("respuesta descomprimida demasiado grande")
            charset = response.headers.get_content_charset()
            if charset:
                return payload.decode(charset, errors="replace")
            try:
                return payload.decode("utf-8")
            except UnicodeDecodeError:
                return payload.decode("windows-1252", errors="replace")

    def allowed(self, address):
        return self.robots.can_fetch(USER_AGENT, address)

    def fetch(self, address):
        if self.rate_limited:
            return None
        if not self.allowed(address):
            self.error("ruta restringida por robots.txt", address)
            return None
        try:
            return self.request(address)
        except HTTPError as error:
            self.rate_limited = error.code == 429
            self.error(str(error), address)
            return None
        except (OSError, URLError, SiteUnavailable) as error:
            self.error(str(error), address)
            return None

    def error(self, message, address):
        if len(self.errors) < 16:
            self.errors.append({"url": address, "reason": message})

    def candidate(self, base, href):
        address = public_url(self.home, urljoin(base, href))
        if address and self.pattern.search(unquote(urlsplit(address).path)):
            return address
        return None


def list_url(site, route, page):
    address = urljoin(site.home, route)
    if page == 0:
        return address
    if site.source.get("paging") == "wp":
        return address.rstrip("/") + f"/page/{page + 1}/"
    if site.source.get("paging") == "numbered-path":
        return address.rstrip("/") + f"/p={page + 1}/"
    delimiter = "&" if "?" in address else "?"
    return address + delimiter + urlencode({"page": page})


def local_day(value):
    moment = date_value(value)
    return moment.date() if isinstance(moment, datetime) else moment


def discover_maps(site, add, start, end):
    pending = [urljoin(site.home, value) for value in site.source.get("maps", [])]
    seen = set()
    while pending and len(seen) < 30:
        address = pending.pop(0)
        if address in seen:
            continue
        seen.add(address)
        markup = site.fetch(address)
        if not markup:
            continue
        try:
            root = ElementTree.fromstring(markup)
        except ElementTree.ParseError:
            site.error("mapa XML inválido", address)
            continue
        for entry in root:
            values = {child.tag.rsplit("}", 1)[-1]: child.text for child in entry.iter() if child.text}
            link = public_url(site.home, values.get("loc"))
            if not link:
                continue
            if entry.tag.endswith("sitemap"):
                # Los mapas se visitan por origen y de forma acotada. lastmod de un
                # índice indica la actualización del mapa y no la fecha de sus noticias.
                pending.append(link)
            else:
                stamp = values.get("publication_date")
                hint_day = local_day(stamp) or url_date(link)
                if not hint_day or start <= hint_day <= end:
                    add(address, link, "", stamp)


def discover_lists(site, add, start, end, pages):
    archives = [(start + timedelta(days=offset)).strftime("/%Y/%m/%d/")
                for offset in range((end - start).days + 1)] if site.source.get("dailyArchive") else []
    for route in [site.home, *archives, *site.source["sections"]]:
        seen = set()
        for page_number in range(1 if route == site.home else pages):
            address = list_url(site, route, page_number)
            markup = site.fetch(address)
            if not markup:
                break
            listing = Page(markup)
            page_links = {candidate: listing.link_times.get(href) for href in listing.links
                          if (candidate := site.candidate(address, href))}
            new_links = [link for link in page_links if link not in seen]
            if not new_links:
                if page_number == 0 and route in archives:
                    continue
                break
            seen.update(new_links)
            dates_found = [day for link in new_links if (day := url_date(link))]
            section = "" if route == site.home else unquote(route.strip("/").rsplit("/", 1)[-1])
            for link in new_links:
                hint_day = url_date(link)
                if not hint_day or start <= hint_day <= end:
                    add(address, link, section, page_links[link])
            if dates_found and len(dates_found) == len(new_links) and max(dates_found) < start:
                break


def rss_records(site, address, markup):
    try:
        root = ElementTree.fromstring(markup)
    except ElementTree.ParseError:
        if site.source.get("feedHeadlines"):
            page = Page(markup)
            for href, title in page.headline_links.items():
                url = site.candidate(address, href)
                if url and (published := date_value(page.link_times.get(href)) or url_date(url)) and len(title) >= 12:
                    yield {
                        "url": url, "title": title, "publishedAt": published.isoformat(),
                        "datePrecision": "time" if isinstance(published, datetime) else "day",
                        "subtitle": None, "summary": "", "author": None, "section": None, "text": None,
                        "captureMethod": "headline-index",
                    }
        else:
            site.error("el canal no devolvió RSS válido", address)
        return

    for item in root.findall(".//item"):
        fields = {node.tag.rsplit("}", 1)[-1]: node.text for node in item}
        url = site.candidate(address, fields.get("link") or "")
        title = clean(fields.get("title"))
        published = date_value(fields.get("pubDate"))
        if not url or not title or not published:
            continue
        paragraphs = Page("<article>" + (fields.get("encoded") or "") + "</article>").paragraphs
        text = "\n\n".join(dict.fromkeys(paragraph for _, paragraph in paragraphs if len(paragraph) > 15))
        desc = clean(re.sub(r"<[^>]+>", " ", fields.get("description") or ""))
        categories = [clean(node.text) for node in item.findall("category")]
        yield {
            "url": url, "title": title, "publishedAt": published.isoformat(),
            "datePrecision": "time" if isinstance(published, datetime) else "day",
            "subtitle": desc or None, "summary": desc or text.split("\n", 1)[0][:420],
            "author": clean(fields.get("creator")) or None, "section": ", ".join(filter(None, categories)) or None,
            "text": text or None, "captureMethod": "rss",
        }


def discover_feeds(site, start, end, pages):
    daily_pattern = site.source.get("dailyFeed")
    routes = list(site.source.get("feeds", []))
    if daily_pattern:
        routes = [(start + timedelta(days=offset)).strftime(daily_pattern)
                  for offset in range((end - start).days + 1)] + routes
    for route in routes:
        base = urljoin(site.home, route)
        seen = set()
        for page_number in range(1 if site.source.get("feedHeadlines") else pages):
            address = base if page_number == 0 else base + "?" + urlencode({"paged": page_number + 1})
            markup = site.fetch(address)
            if not markup:
                break
            records = [record for record in rss_records(site, address, markup) if record["url"] not in seen]
            if not records:
                break
            seen.update(record["url"] for record in records)
            dates = [local_day(record["publishedAt"]) for record in records]
            for record in records:
                yield record
            if dates and max(dates) < start:
                break


def discover_wordpress_posts(site, start, end):
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        midnight = datetime(day.year, day.month, day.day, tzinfo=BOLIVIA)
        for hour in (0, 6, 12, 18):
            after = midnight + timedelta(hours=hour)
            before = after + timedelta(hours=6, seconds=-1)
            yield from wordpress_archive_window(site, after, before)
            if site.rate_limited:
                return


def wordpress_archive_window(site, after, before):
    endpoint = urljoin(site.home, site.source["wordpressPosts"])
    page_size = 25
    params = {
        "after": after.replace(tzinfo=None).isoformat(),
        "before": before.replace(tzinfo=None).isoformat(),
        "per_page": page_size,
        "_fields": "id,link,date,date_gmt,title,content,excerpt,author,categories,_links,_embedded",
        "_embed": "author,wp:term",
    }
    seen = set()
    for number in count(1):
        address = endpoint + "?" + urlencode({**params, "page": number})
        markup = site.fetch(address)
        if not markup:
            return
        try:
            entries = json.loads(markup)
        except json.JSONDecodeError:
            site.error("el archivo de WordPress no devolvió JSON válido", address)
            return
        if not isinstance(entries, list):
            site.error("el archivo de WordPress no devolvió una lista de publicaciones", address)
            return
        new = [entry for entry in entries if entry["id"] not in seen]
        timestamps = []
        for entry in new:
            seen.add(entry["id"])
            published = date_value((entry.get("date_gmt") or "") + "Z") or date_value(entry.get("date"))
            if not isinstance(published, datetime):
                continue
            timestamps.append(published)
            url = site.candidate(address, entry.get("link") or "")
            title = clean(re.sub(r"<[^>]+>", " ", entry.get("title", {}).get("rendered") or ""))
            if not url or not title or not after <= published <= before:
                continue
            content = entry.get("content") or {}
            body_markup = "" if content.get("protected") else content.get("rendered") or ""
            body_page = Page("<article>" + body_markup + "</article>")
            paragraphs = [text for score, text in body_page.paragraphs if score and len(text) > 15]
            body = "\n\n".join(dict.fromkeys(paragraphs))
            excerpt = clean(re.sub(r"<[^>]+>", " ", entry.get("excerpt", {}).get("rendered") or ""))
            embedded = entry.get("_embedded") or {}
            author = next((clean(item.get("name")) for item in embedded.get("author", []) if item.get("name")), "")
            categories = [clean(item.get("name")) for group in embedded.get("wp:term", [])
                          for item in group if item.get("taxonomy") == "category" and item.get("name")]
            yield {
                "url": url, "title": title, "publishedAt": published.isoformat(),
                "datePrecision": "time",
                "subtitle": excerpt or None, "summary": excerpt or body.split("\n", 1)[0][:420],
                "author": author or None, "section": ", ".join(categories) or None,
                "text": body or None, "captureMethod": "wordpress",
            }
        if len(entries) < page_size or not new or any(published < after for published in timestamps):
            return


def collect_source(source, start, end, pages, known_urls, through, checkpoint, repair_urls=None):
    report = {"id": source["id"], "name": source["name"], "discovered": 0, "saved": 0, "existing": 0, "errors": []}
    try:
        site = Site(source)
    except (OSError, URLError, SiteUnavailable) as error:
        report["errors"].append({"url": source["home"], "reason": str(error)})
        return [], report
    if not source.get("feedOnly") and not site.allowed(source["home"]):
        report["errors"].append({"url": source["home"], "reason": "portada restringida por robots.txt"})
        return [], report

    candidates = {}

    def add(base, href, section, stamp):
        candidate = site.candidate(base, href)
        if not candidate:
            return
        previous_section, previous_stamp = candidates.get(candidate, ("", None))
        candidates[candidate] = (previous_section or section, previous_stamp or stamp)

    pending = []

    def keep(article, section):
        published = date_value(article["publishedAt"])
        local = published.date() if isinstance(published, datetime) else published
        if not start <= local <= end or (through and isinstance(published, datetime) and published > through):
            return
        key = url_key(article["url"])
        if key in known_urls:
            report["existing"] += 1
            return
        path = unquote(urlsplit(article["url"]).path.strip("/"))
        path_section = path.rsplit("/", 1)[0].split("/")[-1]
        if path_section.isdigit():
            path_section = path.split("/")[0]
        article["section"] = article["section"] or section or path_section or None
        evaluation = annotate(article, section)
        if evaluation is None:
            return
        article.update({
            "id": hashlib.sha256(f"{source['id']}:{key}".encode()).hexdigest()[:24],
            "sourceId": source["id"], "source": source["name"], "collectedAt": datetime.now(BOLIVIA).isoformat(),
            **evaluation,
        })
        known_urls.add(key)
        pending.append(article)
        report["saved"] += 1
        if len(pending) >= 8:
            checkpoint(pending)
            pending.clear()

    if source.get("wordpressPosts") and repair_urls is None:
        for article in discover_wordpress_posts(site, start, end):
            report["discovered"] += 1
            keep(article, "")

    if source.get("feedOnly"):
        for article in discover_feeds(site, start, end, pages):
            report["discovered"] += 1
            keep(article, "")
    elif not site.rate_limited and (not report["discovered"] or site.errors):
        if repair_urls is None:
            discover_maps(site, add, start, end)
            discover_lists(site, add, start, end, pages)
        else:
            for record in repair_urls:
                add(site.home, record["url"], record.get("section") or "", record["publishedAt"])
        report["discovered"] += len(candidates)
        print(f"{source['name']}: {len(candidates)} enlaces candidatos (intervalo entre peticiones: {site.delay:g} s)",
              flush=True)
        for address, (section, stamp) in candidates.items():
            if url_key(address) in known_urls:
                report["existing"] += 1
                continue
            markup = site.fetch(address)
            if not markup:
                continue
            try:
                article = article_from_page(source, address, markup, stamp)
            except (TypeError, ValueError, UnicodeError) as error:
                site.error(f"metadatos sin interpretar: {error}", address)
                continue
            if not article:
                site.error("sin estructura, titular o fecha verificable", address)
                continue
            keep(article, section)
    if pending:
        checkpoint(pending)
    report["errors"] = site.errors
    print(f"{source['name']}: {report['saved']} recuperados, {report['existing']} registrados, "
          f"{report['discovered']} enlaces candidatos",
          flush=True)
    return [], report


def url_key(url):
    components = urlsplit(url)
    return host_key(url) + unquote(components.path.rstrip("/")) + ("?" + components.query if components.query else "")


def load_articles(path):
    if not path.exists():
        return []
    corpus = json.loads(path.read_text(encoding="utf-8"))
    if corpus.get("schemaVersion") != 1 or not isinstance(corpus.get("articles"), list):
        raise ValueError("El JSON existente tiene un formato inesperado.")
    return corpus["articles"]


def write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    file_name = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
            file_name = file.name
            json.dump(payload, file, ensure_ascii=False, separators=(",", ":"))
            file.write("\n")
        os.replace(file_name, path)
    finally:
        if file_name:
            Path(file_name).unlink(missing_ok=True)


def projection(corpus):
    visible = ("id", "sourceId", "source", "url", "title", "publishedAt", "datePrecision",
               "topic", "department", "actors", "sentiment", "emotions", "stance", "frames")
    return {
        "schemaVersion": corpus["schemaVersion"],
        "generatedAt": corpus["generatedAt"],
        "sources": [{key: source[key] for key in ("id", "name", "url")} for source in corpus["sources"]],
        "actors": {
            actor_id: {key: actor[key] for key in ("label", "type")}
            for actor_id, actor in corpus["actors"].items()
        },
        "articles": [{key: article[key] for key in visible if key in article} for article in corpus["articles"]],
    }


def save_run(args, start, end, all_sources, reports, received):
    merged = {(article["sourceId"], url_key(article["url"])): article for article in load_articles(args.output)}
    for article in received:
        key = (article["sourceId"], url_key(article["url"]))
        previous = merged.get(key, {})
        improved = {field: value for field, value in article.items() if value is not None}
        merged[key] = {**previous, **improved, "collectedAt": previous.get("collectedAt", article["collectedAt"])}
    if not merged:
        return 0
    corpus = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(BOLIVIA).isoformat(),
        "lastRun": {"from": start.isoformat(), "to": end.isoformat(), "sources": reports},
        "sources": [{"id": source["id"], "name": source["name"], "url": source["home"]} for source in all_sources],
        "actors": {key: {"label": name, "type": kind} for key, (name, kind, _) in ACTORS.items()},
        "articles": sorted(merged.values(), key=lambda article: article["publishedAt"], reverse=True),
    }
    write_json(args.output, corpus)
    write_json(args.public_output, projection(corpus))
    return len(merged)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-date", type=date.fromisoformat)
    parser.add_argument("--to-date", type=date.fromisoformat)
    parser.add_argument("--daily", action="store_true")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--assess-existing", action="store_true", help="Evalúa el corpus existente sin consultar los medios")
    modes.add_argument("--project-existing", action="store_true", help="Genera el JSON público desde el corpus guardado")
    parser.add_argument("--repair-from", type=Path, help="Revisa las publicaciones sin cuerpo registradas en este JSON")
    parser.add_argument("--pages", type=int, help="Máximo de páginas por archivo o sección")
    parser.add_argument("--source", action="append", help="Limita esta ejecución a un ID de fuente")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "noticias.json")
    parser.add_argument("--public-output", type=Path, default=ROOT / "public" / "datos" / "noticias.json")
    args = parser.parse_args()
    if args.pages is None:
        args.pages = 3 if args.daily else 14
    if args.project_existing:
        if args.from_date or args.to_date or args.daily or args.source or args.repair_from:
            parser.error("--project-existing no admite filtros de recolección.")
        if args.output.resolve() == args.public_output.resolve():
            parser.error("El JSON público y el corpus privado deben guardarse en rutas distintas.")
        corpus = json.loads(args.output.read_text(encoding="utf-8"))
        if corpus.get("schemaVersion") != 1 or not isinstance(corpus.get("articles"), list) or not corpus["articles"]:
            parser.error("El corpus privado no contiene publicaciones en el formato esperado.")
        write_json(args.public_output, projection(corpus))
        print(f"{len(corpus['articles'])} publicaciones en la proyección pública")
        return 0
    if args.assess_existing:
        if args.from_date or args.to_date or args.daily or args.source:
            parser.error("--assess-existing actúa sobre el corpus guardado y no admite filtros de recolección.")
        corpus = json.loads(args.output.read_text(encoding="utf-8"))
        for article in corpus["articles"]:
            assessment = assess_tone_and_stance(article)
            article.update(assessment)
            article["actors"] = sorted(set(article.get("actors", ())) | assessment["stance"].keys())
        corpus["generatedAt"] = datetime.now(BOLIVIA).isoformat()
        write_json(args.output, corpus)
        write_json(args.public_output, projection(corpus))
        tones = sum(bool(article["sentiment"]) for article in corpus["articles"])
        positions = sum(len(article["stance"]) for article in corpus["articles"])
        print(f"{len(corpus['articles'])} publicaciones, {tones} con tono y {positions} evaluaciones de posición")
        return 0
    now = datetime.now(BOLIVIA)
    if args.daily and (args.from_date or args.to_date):
        parser.error("--daily es incompatible con las fechas explícitas")
    start = max(BASELINE, now.date() - timedelta(days=1)) if args.daily else args.from_date
    end = now.date() if args.daily else args.to_date
    if not start or not end or start > end or args.pages < 1:
        parser.error("Indica un rango válido o usa --daily. --pages debe ser positivo.")

    all_sources = json.loads((ROOT / "scripts" / "fuentes.json").read_text(encoding="utf-8"))
    sources = [source for source in all_sources if not args.source or source["id"] in args.source]
    if not sources or (args.source and set(args.source) != {source["id"] for source in sources}):
        parser.error("Indica IDs de fuente definidos en scripts/fuentes.json.")
    old = load_articles(args.output)
    existing = {}
    for article in old:
        if article.get("text") or (article.get("captureMethod") == "headline-index" and article["datePrecision"] == "time"):
            existing.setdefault(article["sourceId"], set()).add(url_key(article["url"]))
    repairs = None
    if args.repair_from:
        repairs = {}
        for article in load_articles(args.repair_from):
            if not article.get("text") and start <= local_day(article["publishedAt"]) <= end:
                repairs.setdefault(article["sourceId"], []).append(article)
    through = now if end >= now.date() else None
    reports = []
    total = 0
    lock = Lock()

    def checkpoint(records):
        nonlocal total
        with lock:
            total = save_run(args, start, end, all_sources, reports, records)

    with ThreadPoolExecutor(max_workers=len(sources)) as pool:
        futures = {pool.submit(collect_source, source, start, end, args.pages, existing.get(source["id"], set()), through,
                               checkpoint, repairs.get(source["id"], []) if repairs is not None else None): source
                   for source in sources}
        for future in as_completed(futures):
            source = futures[future]
            try:
                records, report = future.result()
            except (AssertionError, LookupError, TypeError, ValueError, OSError, SiteUnavailable) as error:
                records = []
                report = {"id": source["id"], "name": source["name"], "saved": 0,
                          "errors": [{"url": source["home"], "reason": str(error)}]}
            with lock:
                reports.append(report)
                total = save_run(args, start, end, all_sources, reports, records)
    print(json.dumps({"total": total, "sources": reports}, ensure_ascii=False))
    return 0 if total else 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
