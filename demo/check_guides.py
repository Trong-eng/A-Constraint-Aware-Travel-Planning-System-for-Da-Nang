"""Recheck live article URLs separately from the offline demo and test suite."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from pathlib import Path
import re
from time import sleep
import unicodedata
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import httpx


GUIDES = Path(__file__).with_name("guides.json")
ERROR_TITLES = ("just a moment", "access denied", "page not found", "không tìm thấy trang", "404 not found")


def normalized(text):
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " " + " ".join(re.findall(r"[a-z0-9]+", text)) + " "


def inspect_article(html, guide):
    soup = BeautifulSoup(html, "html.parser")

    def text(node):
        return " ".join(node.stripped_strings) if node else ""

    title = text(soup.title)
    if not title or any(error in title.casefold() for error in ERROR_TITLES):
        raise ValueError("Không có tiêu đề bài viết hợp lệ")
    fragment = unquote(urlsplit(guide["url"]).fragment)
    if fragment:
        body = soup.find(id=fragment)
        if not body:
            raise ValueError("Không tìm thấy mục được liên kết")
        title = text(body.find(["h1", "h2", "h3", "h4"]))
    else:
        title += " " + text(soup.h1)
        for tag in soup.select("script, style, noscript, nav, header, footer, aside, form, iframe, svg"):
            tag.decompose()
        # Some sites render an empty <article> or several small related-story cards first.
        blocks = soup.select(
            ".entry-content, .post-content, .article-content, .detail-content, .single-content,"
            " .post_content, [itemprop=articleBody], .journal-content-article, #explus-editor"
        )
        body = max(blocks, key=lambda tag: len(text(tag)), default=None)
        if len(text(body)) < 280:
            body = max(soup.find_all("article"), key=lambda tag: len(text(tag)), default=None)
        if not body:
            body = soup.find("main") or soup.body
    content = normalized(text(body))
    if len(content) < 280:
        raise ValueError("Nội dung quá ngắn để xác nhận")
    match = normalized(guide["match"])
    headline = match in normalized(title)
    if not headline and match not in content:
        raise ValueError("Không khớp tên trong tiêu đề và nội dung")
    if normalized(guide["context"]) not in content:
        raise ValueError("Thiếu chi tiết đối chiếu trong nội dung")
    return "Mục riêng" if fragment else "Tiêu đề" if headline else "Nội dung"


def check(client, guide):
    url = guide["url"]
    for attempt in range(3):
        try:
            response = client.get(url)
            if response.status_code in (502, 503, 504) and attempt < 2:
                sleep(attempt + 1)
                continue
            response.raise_for_status()
            if response.status_code != 200 or "text/html" not in response.headers.get("content-type", ""):
                raise ValueError("Phản hồi không phải trang HTML 200")
            if response.url.scheme != "https" or response.url.path == "/":
                raise ValueError("Chuyển về trang chủ hoặc kết nối không an toàn")
            if response.url.host != urlsplit(url).hostname:
                raise ValueError("Chuyển sang tên miền khác, cần xem lại")
            return ("200", inspect_article(response.text, guide))
        except httpx.TransportError as exc:
            if attempt == 2:
                return ("Lỗi mạng", str(exc))
            sleep(attempt + 1)
        except httpx.HTTPStatusError as exc:
            return (str(exc.response.status_code), "Không tải được bài")
        except ValueError as exc:
            return (str(response.status_code), "Cần xem lại · " + str(exc))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Save a Markdown table with the results.")
    args = parser.parse_args()
    guides = list(json.loads(GUIDES.read_text(encoding="utf-8")).values())
    if len(guides) != 100 or len({g["url"] for g in guides}) != len(guides):
        raise SystemExit("Cần 100 liên kết riêng cho 100 điểm tham quan.")
    with httpx.Client(timeout=18, follow_redirects=True, max_redirects=5,
                      headers={"User-Agent": "DanangGo/1.0 (visitor guide link verification)"}) as client:
        def visit(guide):
            result = check(client, guide)
            sleep(0.4)
            return result
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(visit, guides))
    rows = []
    passed = 0
    for i, (guide, (status, where)) in enumerate(zip(guides, results), 1):
        if status == "200" and where in {"Tiêu đề", "Nội dung", "Mục riêng"}:
            passed += 1
        else:
            print(i, guide["name"], status, where, guide["url"])
        rows.append(f'| {i} | [{guide["name"]}]({guide["url"]}) | {status} | {where} | {guide["context"]} |')
    checked = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%H:%M ngày %d/%m/%Y")
    summary = f"{passed}/{len(guides)} liên kết đạt cả hai kiểm tra lúc {checked} (giờ Việt Nam)."
    print(summary)
    if args.report:
        lines = [
            "# Kiểm tra bài giới thiệu địa điểm", "", summary, "",
            "Bấm tên địa điểm để mở đúng liên kết trong DanangGo. Ga Đà Nẵng chỉ dùng làm điểm hẹn nên không nằm trong bảng.",
            "", "## Cách đọc kết quả", "",
            "- **Truy cập** ghi mã HTTP sau khi tải trang và theo chuyển hướng. Mã 200 nghĩa là máy chủ trả lại trang.",
            "- **Khớp tên** cho biết nơi tìm thấy tên hoặc tên gọi khác của địa điểm. Với liên kết đến một mục riêng, chỉ nội dung của mục đó được xét.",
            "- **Chi tiết đối chiếu** là một cụm từ được kiểm tra thêm trong nội dung, chẳng hạn tên khu vực, hiện vật hoặc hoạt động. Khi so khớp, công cụ bỏ qua dấu tiếng Việt, chữ hoa và dấu câu.",
            "", "Kết quả phản ánh thời điểm kiểm tra. Bài viết có thể thay đổi. Giờ mở cửa và giá vé trong lịch lấy từ dữ liệu của bộ giải.",
            "", "| STT | Địa điểm và bài viết | Truy cập | Khớp tên | Chi tiết đối chiếu |",
            "| ---: | --- | ---: | --- | --- |", *rows,
        ]
        args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return int(passed != len(guides))


if __name__ == "__main__":
    raise SystemExit(main())
