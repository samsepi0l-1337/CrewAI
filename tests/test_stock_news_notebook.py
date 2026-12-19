import ast
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

NOTEBOOK = Path(__file__).resolve().parents[1] / "crew.ipynb"


def stock_news_tool(ticker_factory):
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    tools = next(
        node
        for cell in cells if cell["cell_type"] == "code"
        for node in ast.parse("".join(cell["source"])).body
        if isinstance(node, ast.ClassDef) and node.name == "Tools"
    )
    tools.body = [node for node in tools.body if getattr(node, "name", "") == "stock_news"]
    scope = {"tool": lambda _: lambda function: function,
             "yf": SimpleNamespace(Ticker=ticker_factory)}
    exec(compile(ast.Module(body=[tools], type_ignores=[]), str(NOTEBOOK), "exec"), scope)
    return scope["Tools"].stock_news


class StockNewsTest(unittest.TestCase):
    def urls(self, rows):
        return stock_news_tool(lambda _: SimpleNamespace(news=rows))("TEST")

    def test_mixed_shapes_preserve_order_and_link_precedence(self):
        rows = [
            {"content": {"canonicalUrl": {"url": "https://example.test/canonical"},
                         "clickThroughUrl": {"url": "https://example.test/other"}}},
            {"link": "http://example.test/legacy", "content": {
                "canonicalUrl": {"url": "https://example.test/nested"}}},
            {"content": {"canonicalUrl": None,
                         "clickThroughUrl": {"url": "https://example.test/fallback"}}},
        ]
        self.assertEqual(self.urls(rows), [
            "https://example.test/canonical", "http://example.test/legacy",
            "https://example.test/fallback",
        ])

    def test_bad_or_linkless_items_do_not_hide_valid_urls(self):
        rows = [
            None, {"content": []}, {},
            {"link": "file:///tmp/story"},
            {"link": "https://user@example.test/story"},
            {"link": "https://exa mple.test/story"},
            {"link": "https://[invalid"},
            {"content": {"canonicalUrl": "incorrect", "clickThroughUrl": {"url": "/relative"}}},
            {"content": {"canonicalUrl": {"url": 7},
                         "clickThroughUrl": {"url": "https://example.test/good"}}},
        ]
        self.assertEqual(self.urls(rows), ["https://example.test/good"])
        self.assertEqual(self.urls([]), [])

    def test_provider_error_is_not_treated_as_empty_news(self):
        class OfflineTicker:
            @property
            def news(self):
                raise RuntimeError("provider unavailable")

        with self.assertRaisesRegex(RuntimeError, "provider unavailable"):
            stock_news_tool(lambda _: OfflineTicker())("TEST")


if __name__ == "__main__":
    unittest.main()
