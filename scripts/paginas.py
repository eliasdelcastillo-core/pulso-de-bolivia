import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit


BOLIVIA = timezone(timedelta(hours=-4), "America/La_Paz")
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
ARTICLE_BODY = {
    "articlebody", "article-body", "article-content", "article__body", "articulo__body",
    "body__cuerpo", "nota__body", "field-name-body", "entry-content", "td-post-content",
    "anf-arti-content", "content:encoded", "article-body-content", "article-text",
    "articulos-texto", "cuerpo", "text-article", "body-note", "text-content", "jeg_article_content", "contin",
    "qtexto", "t-content__body",
}
EXCLUDED = re.compile(r"(?:^|[-_ ])(?:related|share|social|footer|sidebar|caption|publicidad|ads|newsletter|tags)(?:$|[-_ ])")
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def clean(value):
    return re.sub(r"\s+", " ", html.unescape(value)).strip() if isinstance(value, str) else ""


def host_key(url):
    return (urlsplit(url).hostname or "").removeprefix("www.").lower()


def public_url(base, href):
    if not href:
        return None
    parts = urlsplit(urljoin(base, href.strip()))
    if parts.scheme not in ("http", "https") or parts.username or parts.password:
        return None
    if host_key(parts.geturl()) != host_key(base):
        return None
    path = quote(parts.path or "/", safe="/:@!$&'()*+,;=-._~%")
    query = urlencode([(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
                       if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}])
    return urlunsplit((parts.scheme, parts.netloc, path, query, ""))


def date_value(raw):
    value = clean(raw)
    if not value:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            timestamp = parsedate_to_datetime(value)
        except (ValueError, TypeError):
            numeric = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})(?:\s+(\d{2}):(\d{2}))?", value)
            month_first = re.fullmatch(r"(" + "|".join(MONTHS) + r")\s+(\d{1,2}),?\s+(\d{4})(?:\s+(\d{2}):(\d{2}))?",
                                       value.lower())
            found = numeric or month_first or re.search(r"(\d{1,2})\s+(?:de\s+)?(" + "|".join(MONTHS) +
                                        r")[,\s]+(?:de\s+)?(\d{4})(?:\D+?(\d{2}):(\d{2}))?", value.lower())
            if not found:
                return None
            day, month, year, hour, minute = found.groups()
            if month_first:
                day, month = month, day
            number = int(month) if numeric else MONTHS.index(month) + 1
            if hour is None:
                return date(int(year), number, int(day))
            timestamp = datetime(int(year), number, int(day), int(hour), int(minute))
    return timestamp.replace(tzinfo=timestamp.tzinfo or BOLIVIA).astimezone(BOLIVIA)


def url_date(url):
    path = unquote(urlsplit(url).path)
    match = re.search(r"(?:/|-)20(\d{2})(?:[/_-]?)(\d{2})(?:[/_-]?)(\d{2})(?:/|[-_.]|[0-9]|$)", path)
    if match:
        try:
            return date(2000 + int(match[1]), int(match[2]), int(match[3]))
        except ValueError:
            pass
    return None


class Page(HTMLParser):
    def __init__(self, markup):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.meta = {}
        self.links = []
        self.link_times = {}
        self.headline_links = {}
        self.publication_times = []
        self.title = []
        self.description = []
        self.paragraphs = []
        self.scripts = []
        self.canonical = ""
        self.feed(markup)
        self.close()

    def handle_starttag(self, tag, pairs):
        attrs = dict(pairs)
        if tag == "meta":
            key = attrs.get("property") or attrs.get("name") or attrs.get("itemprop")
            if key and attrs.get("content"):
                self.meta.setdefault(key.lower(), attrs["content"])
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs.get("href", "")
        if tag == "a" and attrs.get("href"):
            self.links.append(attrs["href"])
        elif tag == "link" and attrs.get("rel") == "next" and attrs.get("href"):
            self.links.append(attrs["href"])
        elif tag == "ku-card" and attrs.get("url"):
            self.links.append(attrs["url"])
            self.link_times[attrs["url"]] = attrs.get("created-at")
        if tag == "time" and attrs.get("datetime"):
            tag_info = f"{attrs.get('class', '')} {attrs.get('itemprop', '')}".lower()
            if "publish" in tag_info or any(frame[0] == "article" for frame in self.stack):
                self.publication_times.append(attrs["datetime"])
        if tag == "br":
            self.handle_data("\n")
        if tag in VOID:
            return
        self.stack.append((tag, attrs, []))

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] != tag:
                continue
            _, attrs, bits = self.stack[index]
            body = self.stack[:index]
            self.stack = body
            value = clean("".join(bits))
            if not value:
                return
            if tag == "script" and attrs.get("type") == "application/ld+json":
                try:
                    self.scripts.append(json.loads("".join(bits)))
                except json.JSONDecodeError:
                    pass
            elif tag == "h1":
                self.title.append(value)
            elif tag == "h2" and any(mark in (attrs.get("class") or "").lower() for mark in ("subtitle", "bajada", "entradilla")):
                self.description.append(value)
            elif tag == "div" and "qdate" in (attrs.get("class") or "").split():
                self.publication_times.append(value)
            elif tag == "a" and attrs.get("href"):
                if any(parent in ("h2", "h3", "h4") for parent, _, _ in body):
                    self.headline_links.setdefault(attrs["href"], value)
                if any("jeg_meta_date" in (attributes.get("class") or "").split() for _, attributes, _ in body):
                    self.link_times.setdefault(attrs["href"], value)
            elif tag == "p":
                score = 0
                for parent, attributes, _ in reversed(body):
                    keys = " ".join(str(attributes.get(key) or "").lower() for key in ("class", "id", "itemprop", "property"))
                    if parent in ("nav", "aside", "footer", "header"):
                        return
                    if ARTICLE_BODY.intersection(keys.split()):
                        score = 2
                        break
                    if EXCLUDED.search(keys):
                        return
                    if parent in ("article", "main"):
                        score = max(score, 1)
                self.paragraphs.append((score, value))
            return

    def handle_data(self, value):
        for tag, attrs, bits in reversed(self.stack):
            if tag in ("style", "noscript"):
                return
            if tag == "script":
                if attrs.get("type") == "application/ld+json":
                    bits.append(value)
                return
            if tag == "a":
                bits.append(value)
                continue
            if tag in ("p", "h1", "h2") or (tag == "div" and "qdate" in (attrs.get("class") or "").split()):
                bits.append(value)
                return


def structured_article(scripts):
    pending = list(scripts)
    while pending:
        item = pending.pop(0)
        if isinstance(item, list):
            pending.extend(item)
        elif isinstance(item, dict):
            kinds = item.get("@type", [])
            if isinstance(kinds, str):
                kinds = [kinds]
            if any(kind.rsplit("/", 1)[-1].endswith("Article") or kind == "BlogPosting" for kind in kinds):
                return item
            pending.extend(item[key] for key in ("@graph", "mainEntity") if key in item)
    return {}


def article_author(value):
    if isinstance(value, list):
        return ", ".join(filter(None, (article_author(name) for name in value)))
    return clean(value.get("name")) if isinstance(value, dict) else clean(value)


def article_from_page(site, address, markup, hint=None):
    page = Page(markup)
    entry = structured_article(page.scripts)
    meta = page.meta
    publication = next((parsed for field in (
        entry.get("datePublished"), meta.get("article:published_time"), meta.get("datepublished"),
        meta.get("publishdate"), meta.get("date"), *page.publication_times, hint,
    ) if (parsed := date_value(field))), None)
    age_from_path = url_date(address)
    if publication is None:
        publication = age_from_path
    title = clean(entry.get("headline") or (page.title or [""])[0] or meta.get("og:title"))
    if not title or publication is None:
        return None
    section = entry.get("articleSection") or meta.get("article:section")
    if isinstance(section, list):
        section = ", ".join(filter(None, map(clean, section)))
    paragraph_tier = max((score for score, text in page.paragraphs if len(text) > 45), default=0)
    paragraphs = [text for score, text in page.paragraphs
                  if score == paragraph_tier and len(text) > 22] if paragraph_tier else []
    body = "\n\n".join(dict.fromkeys(paragraphs)) or clean(entry.get("articleBody"))
    if not body and not (entry or meta.get("og:type") == "article" or meta.get("article:published_time")):
        return None
    subtitle = clean((page.description or [""])[0] or entry.get("description") or meta.get("description") or meta.get("og:description"))
    canonical = next((candidate for value in (page.canonical, meta.get("og:url"), address)
                      if (candidate := public_url(address, value)) and
                      re.search(site["article"], unquote(urlsplit(candidate).path))), None)
    if canonical is None:
        return None
    return {
        "url": canonical,
        "title": title,
        "subtitle": subtitle or None,
        "summary": subtitle or body.split("\n", 1)[0][:420],
        "author": article_author(entry.get("author") or meta.get("author") or meta.get("article:author")) or None,
        "publishedAt": publication.isoformat(),
        "datePrecision": "time" if isinstance(publication, datetime) else "day",
        "section": clean(section) or None,
        "text": body or None,
    }
