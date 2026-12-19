"""Capture the public, unfiltered FantastiCity map catalogue."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html.parser import HTMLParser
import json
import math
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

CATALOG_URL = (
    "https://vrmap.danangfantasticity.com/globe/index.php?code=c4ca4238a0b923820dcc509a6f75849b"
)
ARTICLE_UNAVAILABLE_MESSAGE = "Không thể kết nối API. Kiểm tra lại tham số."


def _clean(text):
    return " ".join(text.split()) if isinstance(text, str) and text.strip() else None


def _article_url(source_url, article_id):
    return urljoin(source_url, "article-api.php?" + urlencode({"post_id": article_id}))


def _coordinate(value, bound):
    try:
        coordinate = float(value)
    except (ValueError, TypeError):
        return None
    return coordinate if math.isfinite(coordinate) and abs(coordinate) <= bound else None


class _ArticleSummary(HTMLParser):
    fields = {
        "post-title": "title",
        "post-date": "publication_label",
        "post-excerpt": "excerpt",
        "source-link": "source",
    }
    void_tags = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__()
        self._tag = None
        self._depth = 0
        self._active = None
        self._text = {}
        self._publisher_url = None

    def handle_starttag(self, tag, attrs):
        properties = dict(attrs)
        if tag == "a" and self._active == "source":
            self._publisher_url = properties.get("href")
        if self._active:
            if tag == self._tag:
                self._depth += 1
            if tag in {"br", "p", "div", "li"}:
                self.handle_data(" ")
            return
        for class_name in properties.get("class", "").split():
            if class_name in self.fields and tag not in self.void_tags:
                self._tag = tag
                self._depth = 1
                self._active = self.fields[class_name]
                self._text[self._active] = []
                return

    def handle_endtag(self, tag):
        if tag == self._tag:
            self._depth -= 1
            if not self._depth:
                self._tag = self._active = None

    def handle_data(self, data):
        if self._active:
            self._text[self._active].append(data)

    def summary(self):
        return {
            "title": _clean("".join(self._text.get("title", []))),
            "publication_label": _clean("".join(self._text.get("publication_label", []))),
            "excerpt": _clean("".join(self._text.get("excerpt", []))),
            "publisher_url": self._publisher_url,
        }


def _get_article(source_url, article_id):
    url = _article_url(source_url, article_id)
    for attempt in range(3):
        try:
            request = Request(url, headers={"User-Agent": "Da Nang B4 public tourism catalogue"})
            with urlopen(request, timeout=20) as response:
                body = response.read()
            break
        except HTTPError as error:
            if error.code in {404, 410}:
                return {"status": "unavailable", "http_status": error.code, "url": url}
            if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                if ARTICLE_UNAVAILABLE_MESSAGE in error.read().decode("utf-8", errors="replace"):
                    return {
                        "status": "unavailable",
                        "http_status": error.code,
                        "observed_message": ARTICLE_UNAVAILABLE_MESSAGE,
                        "url": url,
                    }
                raise ValueError(f"FantastiCity detail {article_id} failed: HTTP {error.code}") from error
        except (URLError, TimeoutError) as error:
            if attempt == 2:
                raise ValueError(f"FantastiCity detail {article_id} failed: {error}") from error
        time.sleep(2 ** attempt)
    return _article_result(article_id, url, body)


def _article_result(article_id, url, body):
    html = body.decode("utf-8")
    parser = _ArticleSummary()
    parser.feed(html)
    summary = parser.summary()
    if summary["title"]:
        return {"status": "ok", "url": url, **summary}
    if ARTICLE_UNAVAILABLE_MESSAGE in html:
        return {"status": "unavailable", "url": url, "observed_message": ARTICLE_UNAVAILABLE_MESSAGE}
    raise ValueError(f"FantastiCity detail {article_id} returned no public article title")


def _embedded_points(html):
    match = re.search(r"(?m)^\s*window\.points\s*=\s*", html)
    if match is None:
        raise ValueError("FantastiCity HTML contains no published place payload")
    points, _ = json.JSONDecoder().raw_decode(html, match.end())
    return points


def _verify_list(listing, points):
    if listing.get("area_label") != "Tất cả" or listing.get("search") != "":
        raise ValueError("FantastiCity list is filtered; expected Tất cả and an empty search")
    badge = listing["total_label"]
    match = re.fullmatch(r"\s*(\d+)\s+địa điểm\s*", badge, re.IGNORECASE)
    if not match or int(match[1]) == 0:
        raise ValueError(f"FantastiCity did not report a positive list total: {badge!r}")
    displayed = listing["source_ids"]
    reported_total = int(match[1])
    if len(displayed) != reported_total:
        raise ValueError(f"FantastiCity reported {reported_total} places but only {len(displayed)} cards were read")
    if any(not isinstance(source_id, str) or not source_id.isdecimal() for source_id in displayed):
        raise ValueError("FantastiCity list contains a card without a valid source ID")
    if len(set(displayed)) != len(displayed):
        raise ValueError("FantastiCity list contains repeated source IDs")
    by_id = {point["id"]: point for point in points}
    if len(by_id) != len(points):
        raise ValueError("FantastiCity payload contains repeated source IDs")
    missing = set(displayed) - by_id.keys()
    if missing:
        raise ValueError(f"FantastiCity published no detail record for cards {sorted(missing)}")
    return reported_total, by_id


def _read_browser():
    try:
        from playwright.sync_api import Error as PlaywrightError, sync_playwright
    except ImportError as error:
        raise RuntimeError("FantastiCity refresh requires Playwright and Chromium") from error

    try:
        with sync_playwright() as playwright:
            chromium = playwright.chromium
            browser = chromium.launch(executable_path=os.getenv("B4_CHROME_EXECUTABLE") or None)
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="vi-VN")
                response = page.goto(CATALOG_URL, wait_until="domcontentloaded", timeout=60_000)
                if response is None or not response.ok:
                    raise ValueError("FantastiCity catalogue returned an unsuccessful response")
                points = _embedded_points(response.text())
                page.locator("#background_loading").wait_for(state="hidden", timeout=30_000)
                page.get_by_text("Danh sách", exact=True).click(timeout=20_000)
                panel = page.locator("#s4-list-panel")
                panel.locator(".item-tour").first.wait_for(timeout=20_000)
                listing = page.evaluate(
                    """() => {
                        const panel = document.querySelector('#s4-list-panel');
                        return {
                            area_label: document.querySelector('#s4-dist-opts .s4-csel-opt.active')
                                ?.textContent.trim(),
                            search: panel.querySelector('#search_tour').value,
                            total_label: panel.querySelector('#s4-lt-count').textContent.trim(),
                            source_ids: Array.from(panel.querySelectorAll('.item-tour'), item =>
                                item.getAttribute('onclick')?.match(/^flyToAndOpenPopup\\((\\d+)\\)$/)?.[1] ?? null),
                        };
                    }"""
                )
                _verify_list(listing, points)
                return page.url, listing, points
            finally:
                browser.close()
    except PlaywrightError as error:
        message = str(error).splitlines()[0]
        raise RuntimeError(f"FantastiCity browser failed: {message}") from error


def capture():
    """Return a replayable capture of the rendered list and its published data."""
    source_url, listing, points = _read_browser()
    _, by_id = _verify_list(listing, points)
    article_ids = sorted({
        by_id[source_id]["article_link"]
        for source_id in listing["source_ids"]
        if by_id[source_id].get("article_link")
    })
    with ThreadPoolExecutor(max_workers=4) as executor:
        summaries = executor.map(lambda article_id: _get_article(source_url, article_id), article_ids)
        articles = dict(zip(article_ids, summaries, strict=True))
    raw = {
        "source_url": source_url,
        "captured_at": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(timespec="seconds"),
        "listing": listing,
        "points": points,
        "articles": articles,
    }
    return (json.dumps(raw, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def decode(raw: bytes) -> tuple[dict, list[dict]]:
    data = json.loads(raw)
    source_url = data["source_url"]
    listing = data["listing"]
    reported_total, by_id = _verify_list(listing, data["points"])
    source_ids = listing["source_ids"]
    article_counts = Counter(
        by_id[source_id]["article_link"] for source_id in source_ids if by_id[source_id].get("article_link")
    )
    missing_articles = article_counts.keys() - data["articles"].keys()
    if missing_articles:
        raise ValueError(f"FantastiCity has no recorded response for articles {sorted(missing_articles)}")

    records = []
    for source_id in source_ids:
        point = by_id[source_id]
        name = _clean(point.get("title"))
        if not name:
            raise ValueError(f"FantastiCity card {source_id} has no name")
        article_id = point.get("article_link")
        article = data["articles"].get(article_id, {})
        if article_id and article.get("status") not in {"ok", "unavailable"}:
            raise ValueError(f"FantastiCity article {article_id} has invalid status")
        is_shared = article_counts[article_id] > 1
        category = _clean(point.get("name_cate_lang") or point.get("name_cate"))
        vr_url = (
            urljoin(source_url, "../viewer/index.php?" + urlencode({"code": point["code"], "lang": "vi"}))
            if str(point.get("is_article")) == "0" and point.get("code")
            else None
        )
        latitude = _coordinate(point.get("lat"), 90)
        longitude = _coordinate(point.get("lon"), 180)
        if latitude is None or longitude is None:
            latitude = longitude = None
        records.append({
            "source_id": source_id,
            "name": name,
            "aliases": [],
            "url": _article_url(source_url, article_id) if article_id else vr_url or source_url,
            "categories": [category] if category else [],
            "area": _clean(point.get("district_name")),
            "address": None,
            "latitude": latitude,
            "longitude": longitude,
            "description": _clean(point.get("description")) or (article.get("excerpt") if not is_shared else None),
            "article_id": article_id or None,
            "article_is_shared": is_shared,
            "article_status": article.get("status"),
            "publisher_url": article.get("publisher_url"),
            "map_url": _clean(point.get("place_id")),
            "vr_url": vr_url,
        })

    return {
        "source_url": source_url,
        "captured_at": data["captured_at"],
        "reported_total": reported_total,
        "embedded_count": len(by_id),
        "embedded_not_listed_ids": sorted(by_id.keys() - set(source_ids), key=int),
        "article_count": len(article_counts),
        "articles_ok": sum(data["articles"][i]["status"] == "ok" for i in article_counts),
        "articles_unavailable": sorted(i for i in article_counts if data["articles"][i]["status"] == "unavailable"),
    }, records
