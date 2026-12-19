"""Acquire and decode the complete Du lịch Bản Địa public JSON feed."""

import json
import os
from datetime import date
from http.client import HTTPException
from urllib.request import Request, urlopen


SOURCE_URL = "https://mytour.danang.vn/ai/local-attractions.json"


def _text(value):
    return value if isinstance(value, str) and value.strip() else None


def _text_list(value):
    return [item for item in value if _text(item)] if isinstance(value, list) else []


def _decode_record(item, index):
    if not isinstance(item, dict) or not _text(item.get("id")) or not _text(item.get("name")):
        raise ValueError(f"Du lịch Bản Địa: thiếu mã hoặc tên ở places[{index}].")

    name = item["name"]
    location = item.get("location")
    if not isinstance(location, dict):
        location = {}
    source_region = _text(location.get("region_label_in_source"))
    source_city = _text(location.get("city"))
    aliases = _text_list(item.get("alternate_names")) + _text_list(item.get("search_aliases"))
    categories = [_text(item.get("category_id")), _text(item.get("place_type"))]
    latitude, longitude = location.get("latitude"), location.get("longitude")
    if not (
        type(latitude) in (int, float) and -90 <= latitude <= 90
        and type(longitude) in (int, float) and -180 <= longitude <= 180
    ):
        latitude = longitude = None

    return {
        "source_id": item["id"],
        "source_index": index,
        "name": name,
        "url": _text(item.get("source_url")) or SOURCE_URL,
        "categories": list(dict.fromkeys(value for value in categories if value)),
        "area": source_region or source_city,
        "address": _text(location.get("description")),
        "latitude": latitude,
        "longitude": longitude,
        "description": _text(item.get("description")),
        "aliases": list(dict.fromkeys(alias for alias in aliases if alias != name)),
        "record_kind": _text(item.get("record_kind")),
        "place_type": _text(item.get("place_type")),
        "source_region": source_region,
        "source_city": source_city,
        "conversation_region": _text(item.get("conversation_region")),
        "parent_source_id": _text(item.get("parent_id")),
    }


def decode(raw: bytes) -> tuple[dict, list[dict]]:
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("Du lịch Bản Địa: phản hồi không phải JSON hợp lệ.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("places"), list):
        raise ValueError("Du lịch Bản Địa: thiếu mảng places.")
    stats = data.get("statistics")
    if not isinstance(stats, dict):
        raise ValueError("Du lịch Bản Địa: thiếu statistics để đối chiếu số lượng.")

    places = data["places"]
    published_counts = {
        field: stats[field]
        for field in ("current_record_count", "total_places", "primary_records")
        if field in stats
    }
    total_fields = [field for field in ("current_record_count", "total_places") if field in published_counts]
    for field in total_fields or ["primary_records"]:
        total = published_counts.get(field)
        if type(total) is not int or total <= 0:
            raise ValueError(f"Du lịch Bản Địa: tổng số bản ghi công bố {field} không hợp lệ.")
        if len(places) != total:
            raise ValueError(f"Du lịch Bản Địa: thu được {len(places)}/{total} bản ghi trong places ({field}).")

    source_updated = _text(data.get("date_updated"))
    try:
        if source_updated is None or date.fromisoformat(source_updated).isoformat() != source_updated:
            raise ValueError
    except ValueError as exc:
        raise ValueError("Du lịch Bản Địa: date_updated phải có dạng YYYY-MM-DD.") from exc

    records = []
    source_ids = set()
    for index, place in enumerate(places):
        record = _decode_record(place, index)
        source_id = record["source_id"]
        if source_id in source_ids:
            raise ValueError(f"Du lịch Bản Địa: mã nguồn bị trùng: {source_id}.")
        source_ids.add(source_id)
        records.append(record)

    return {
        "source_url": SOURCE_URL,
        "reported_total": len(places),
        "published_counts": published_counts,
        "source_updated": source_updated,
        "source_version": _text(data.get("version")),
        "dataset_id": _text(data.get("dataset_id")),
    }, records


def _fetch_http():
    request = Request(SOURCE_URL, headers={"Accept": "application/json"})
    with urlopen(request, timeout=30) as response:
        return response.read()


def _fetch_browser():
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise RuntimeError("Du lịch Bản Địa: cần Playwright để tải bằng trình duyệt.") from exc

    def is_json(response):
        mime_type = response.headers.get("content-type", "").partition(";")[0].lower()
        return response.url == SOURCE_URL and response.ok and mime_type == "application/json"

    response = None
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.getenv("B4_CHROME_EXECUTABLE") or None)
            try:
                page = browser.new_page()
                with page.expect_response(is_json, timeout=30000) as result:
                    response = page.goto(SOURCE_URL, wait_until="domcontentloaded", timeout=30000)
                return result.value.body()
            finally:
                browser.close()
    except Error as exc:
        detail = str(exc).partition("\n")[0]
        if response is not None:
            content_type = response.headers.get("content-type", "không rõ kiểu nội dung")
            detail = f"HTTP {response.status} ({content_type}). {detail}"
        raise RuntimeError(f"Du lịch Bản Địa: trình duyệt chưa tải được JSON. {detail}") from exc


def capture() -> bytes:
    try:
        raw = _fetch_http()
        decode(raw)
    except (OSError, HTTPException, ValueError) as http_error:
        try:
            raw = _fetch_browser()
            decode(raw)
        except (ValueError, RuntimeError) as browser_error:
            raise RuntimeError(f"Tải JSON Du lịch Bản Địa thất bại. HTTP: {http_error}. {browser_error}") from browser_error
    return raw
