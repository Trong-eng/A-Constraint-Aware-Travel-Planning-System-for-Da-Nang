import json
import unittest

from data_pipeline.sources import fantasticity


def snapshot():
    return {
        "source_url": "https://vrmap.danangfantasticity.com/globe/index.php?code=map",
        "captured_at": "2026-11-30T15:00:00+07:00",
        "listing": {
            "area_label": "Tất cả",
            "total_label": "2 Địa điểm",
            "search": "",
            "source_ids": ["12", "13"],
        },
        "points": [
            {
                "id": "12",
                "title": "Bảo tàng",
                "name_cate": "Lịch sử",
                "district_name": "Hải Châu",
                "lat": "16.0",
                "lon": "108.0",
                "article_link": "999",
            },
            {"id": "13", "title": "Bãi biển", "article_link": "999"},
            {"id": "14", "title": "Không hiện trên danh sách"},
        ],
        "articles": {"999": {"status": "ok", "title": "Di tích", "excerpt": "Bài chung"}},
    }


class FantasticityTests(unittest.TestCase):
    def test_only_list_items_and_no_shared_article_description(self):
        meta, records = fantasticity.decode(json.dumps(snapshot()).encode())
        self.assertEqual(meta["reported_total"], 2)
        self.assertEqual(meta["embedded_not_listed_ids"], ["14"])
        self.assertEqual([record["source_id"] for record in records], ["12", "13"])
        self.assertEqual(records[0]["latitude"], 16.0)
        self.assertEqual(records[0]["categories"], ["Lịch sử"])
        self.assertIsNone(records[0]["description"])
        self.assertTrue(records[0]["article_is_shared"])
        self.assertTrue(records[0]["url"].endswith("article-api.php?post_id=999"))

    def test_count_gate_reports_missing_visible_card(self):
        raw = snapshot()
        raw["listing"]["source_ids"].pop()
        with self.assertRaisesRegex(ValueError, "2.*1"):
            fantasticity.decode(json.dumps(raw).encode())

    def test_duplicate_visible_ids_are_rejected(self):
        raw = snapshot()
        raw["listing"]["source_ids"] = ["12", "12"]
        with self.assertRaisesRegex(ValueError, "repeated"):
            fantasticity.decode(json.dumps(raw).encode())

    def test_missing_detail_request_is_distinguished_from_no_article(self):
        raw = snapshot()
        raw["articles"].clear()
        with self.assertRaisesRegex(ValueError, "999"):
            fantasticity.decode(json.dumps(raw).encode())

    def test_reports_published_error_page_as_unavailable(self):
        url = "https://vrmap.danangfantasticity.com/globe/article-api.php?post_id=9511"
        response = "<p>Không thể kết nối API. Kiểm tra lại tham số.</p>".encode()
        article = fantasticity._article_result("9511", url, response)
        self.assertEqual(article["status"], "unavailable")
        self.assertIn("Kiểm tra lại tham số", article["observed_message"])

    def test_unexpected_article_response_stops_refresh(self):
        with self.assertRaisesRegex(ValueError, "9511"):
            fantasticity._article_result("9511", "https://example.com", b"partial response")

    def test_parses_article_metadata_without_copying_body(self):
        parser = fantasticity._ArticleSummary()
        parser.feed('''
            <h1 class="post-title">A &amp; B</h1>
            <div class="post-date">Ngày đăng: 30/11/2026</div>
            <div class="post-excerpt">Một <b>câu</b> &hellip;</div>
            <div class="post-content">Bỏ qua thân bài</div>
            <div class="source-link"><a href="https://example.com/a">Nguồn</a></div>
        ''')
        self.assertEqual(parser.summary(), {
            "title": "A & B",
            "publication_label": "Ngày đăng: 30/11/2026",
            "excerpt": "Một câu …",
            "publisher_url": "https://example.com/a",
        })


if __name__ == "__main__":
    unittest.main()
