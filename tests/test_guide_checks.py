"""Static fixtures for live article checks. No outbound network access."""

from importlib.util import find_spec
import unittest

if not all(find_spec(module) for module in ("bs4", "httpx")):
    raise unittest.SkipTest("Install the optional guide checker dependencies to run these tests.")

import httpx

from demo.check_guides import check, inspect_article


class GuideChecks(unittest.TestCase):
    guide = {"url": "https://example.org/bai-viet", "match": "Chùa Linh Ứng", "context": "Bãi Bụt"}
    content = "<p>Chùa Linh Ứng nằm ở Bãi Bụt trên bán đảo Sơn Trà.</p>" * 8

    def test_empty_teaser_then_article(self):
        html = f"<title>Chùa Linh Ứng</title><article></article><article>{self.content}</article>"
        self.assertEqual(inspect_article(html, self.guide), "Tiêu đề")

    def test_unrelated_same_named_temple_and_sidebar_dont_pass(self):
        html = (f"<title>Chùa Linh Ứng</title><nav>Bãi Bụt</nav>"
                f"<article>{self.content.replace('Bãi Bụt', 'Non Nước')}</article>")
        with self.assertRaises(ValueError):
            inspect_article(html, self.guide)

    def test_exact_fragment_and_no_other_section(self):
        html = (f'<title>Du lịch</title><article id="chua">{self.content}</article>'
                f'<article id="khac">{"Địa điểm khác " * 40}</article>')
        link = self.guide["url"] + "#"
        self.assertEqual(inspect_article(html, {**self.guide, "url": link + "chua"}), "Mục riêng")
        for fragment in ("khac", "missing"):
            with self.assertRaises(ValueError):
                inspect_article(html, {**self.guide, "url": link + fragment})

    def test_soft_error_page_cannot_pass_with_http_200(self):
        def page(request):
            return httpx.Response(200, text=f"<title>Access denied</title><article>{self.content}</article>",
                                  headers={"content-type": "text/html"})
        with httpx.Client(transport=httpx.MockTransport(page)) as client:
            status, result = check(client, self.guide)
            self.assertEqual(status, "200")
            self.assertIn("Cần xem lại", result)
