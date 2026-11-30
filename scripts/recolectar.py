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
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree

from clasificar import ACTORS, annotate
from paginas import BOLIVIA, Page, article_from_page, date_value, host_key, public_url, url_date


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
        self.delay = 0.45
        self.rate_limited = False
        self.robots = RobotFileParser()
        robots_url = urljoin(self.home, "/robots.txt")
        try:
            text = self.request(robots_url)
        except HTTPError as exc:
            if exc.code not in (404, 410):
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
    routes = list(site.source["sections"])
    if site.source.get("dailyArchive"):
        routes = [(start + timedelta(days=offset)).strftime("/%Y/%m/%d/")
                  for offset in range((end - start).days + 1)] + routes
    for route in [site.home, *routes]:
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


def collect_source(source, start, end, pages, known_urls, through):
    report = {"id": source["id"], "name": source["name"], "discovered": 0, "saved": 0, "existing": 0, "errors": []}
    try:
        site = Site(source)
    except (OSError, URLError, SiteUnavailable) as error:
        report["errors"].append({"url": source["home"], "reason": str(error)})
        return [], report
    if not site.allowed(source["home"]):
        report["errors"].append({"url": source["home"], "reason": "portada restringida por robots.txt"})
        return [], report

    candidates = {}

    def add(base, href, section, stamp):
        candidate = site.candidate(base, href)
        if not candidate:
            return
        previous_section, previous_stamp = candidates.get(candidate, ("", None))
        candidates[candidate] = (previous_section or section, previous_stamp or stamp)

    discover_maps(site, add, start, end)
    discover_lists(site, add, start, end, pages)
    report["discovered"] = len(candidates)
    records = []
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
        published = date_value(article["publishedAt"])
        local = published.date() if isinstance(published, datetime) else published
        if not start <= local <= end or (through and isinstance(published, datetime) and published > through):
            continue
        path_section = unquote(urlsplit(address).path.strip("/")).rsplit("/", 1)[0].split("/")[-1]
        if path_section.isdigit():
            path_section = unquote(urlsplit(address).path.strip("/")).split("/")[0]
        article["section"] = article["section"] or section or path_section or None
        evaluation = annotate(article, section)
        if evaluation is None:
            continue
        key = url_key(article["url"])
        article.update({
            "id": hashlib.sha256(f"{source['id']}:{key}".encode()).hexdigest()[:24],
            "sourceId": source["id"], "source": source["name"], "collectedAt": datetime.now(BOLIVIA).isoformat(),
            **evaluation,
        })
        records.append(article)
    report["saved"] = len(records)
    report["errors"] = site.errors
    print(f"{source['name']}: {len(records)} nuevos, {report['existing']} registrados, {len(candidates)} enlaces candidatos",
          flush=True)
    return records, report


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
        "sources": corpus["sources"],
        "actors": corpus["actors"],
        "articles": [{key: article[key] for key in visible if key in article} for article in corpus["articles"]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-date", type=date.fromisoformat)
    parser.add_argument("--to-date", type=date.fromisoformat)
    parser.add_argument("--daily", action="store_true")
    parser.add_argument("--pages", type=int, default=14, help="Máximo de páginas por archivo o sección")
    parser.add_argument("--source", action="append", help="Limita esta ejecución a un ID de fuente")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "noticias.json")
    parser.add_argument("--public-output", type=Path, default=ROOT / "public" / "datos" / "noticias.json")
    args = parser.parse_args()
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
        existing.setdefault(article["sourceId"], set()).add(url_key(article["url"]))
    through = now if end >= now.date() else None
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(collect_source, source, start, end, args.pages, existing.get(source["id"], set()), through)
                   for source in sources]
        results = [future.result() for future in futures]

    reports = [report for _, report in results]
    complete = load_articles(args.output)
    merged = {(article["sourceId"], url_key(article["url"])): article for article in complete}
    for records, _ in results:
        for article in records:
            merged.setdefault((article["sourceId"], url_key(article["url"])), article)
    corpus = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(BOLIVIA).isoformat(),
        "lastRun": {"from": start.isoformat(), "to": end.isoformat(), "sources": reports},
        "sources": [{"id": source["id"], "name": source["name"], "url": source["home"]} for source in all_sources],
        "actors": {key: {"label": name, "type": kind} for key, (name, kind, _) in ACTORS.items()},
        "articles": sorted(merged.values(), key=lambda article: article["publishedAt"], reverse=True),
    }
    print(json.dumps({"total": len(merged), "sources": reports}, ensure_ascii=False))
    if not merged:
        return 2
    write_json(args.output, corpus)
    write_json(args.public_output, projection(corpus))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
