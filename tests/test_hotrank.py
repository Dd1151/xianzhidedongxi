import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import hotrank
from hotrank import Item

SAMPLE_HTML = """
<html><body>
<a href="https://example.com/1">AI 模型发布了全新的版本功能</a>
<a href="https://example.com/2">短</a>
<a href="https://example.com/3">AI 模型发布了全新的版本功能</a>
<a href="/local">本地链接的标题示例文本内容</a>
</body></html>
"""


class TestParse(unittest.TestCase):
    def test_parse_html_dedupes_and_filters_short(self):
        titles = hotrank.parse_html_titles(SAMPLE_HTML)
        self.assertEqual([t for t, _ in titles],
                         ["AI 模型发布了全新的版本功能", "本地链接的标题示例文本内容"])

    def test_parse_json_list(self):
        data = [{"title": "标题一", "url": "https://a", "heat": 10}, "标题二"]
        self.assertEqual(hotrank.parse_json_items(data),
                         [("标题一", "https://a", 10.0), ("标题二", "", 0.0)])

    def test_parse_json_dict(self):
        data = {"items": [{"title": "标题一"}]}
        self.assertEqual(hotrank.parse_json_items(data), [("标题一", "", 0.0)])


class TestRank(unittest.TestCase):
    def setUp(self):
        self.items = [
            Item("AI 大模型更新", "源A", heat=5),
            Item("AI大模型更新！", "源B", heat=9),
            Item("足球比赛结果", "源A", heat=100),
            Item("AI 芯片新闻", "源A", heat=1),
        ]

    def test_dedupe_merges_mentions_and_sources(self):
        ranked = hotrank.dedupe_and_rank(list(self.items))
        top = ranked[0]
        self.assertEqual(top.mentions, 2)
        self.assertEqual(top.sources, ["源A", "源B"])
        self.assertEqual(top.heat, 9)

    def test_keyword_filter(self):
        ranked = hotrank.dedupe_and_rank(list(self.items), keyword="ai")
        self.assertTrue(all("AI" in it.title for it in ranked))
        self.assertEqual(len(ranked), 2)

    def test_limit(self):
        self.assertEqual(len(hotrank.dedupe_and_rank(list(self.items), limit=1)), 1)


class TestCollect(unittest.TestCase):
    def test_failure_degrades_gracefully(self):
        sources = {"bad": {"name": "坏源", "url": "https://invalid", "type": "html"},
                   "ok": {"name": "好源", "url": "https://ok", "type": "html"}}

        def fake_fetch(url):
            if "invalid" in url:
                raise OSError("network down")
            return SAMPLE_HTML

        items, warnings = hotrank.collect(["bad", "ok", "nope"], sources=sources,
                                          fetcher=fake_fetch, interval=0)
        self.assertEqual(len(items), 2)
        self.assertEqual(len(warnings), 2)


class TestSecurity(unittest.TestCase):
    """code_security_audit 自查回归：SSRF/URL 白名单。"""

    def test_rejects_non_https_and_private(self):
        for bad in ["http://example.com", "https://localhost/x",
                    "https://127.0.0.1/x", "https://192.168.1.1/x",
                    "https://10.0.0.1/x", "file:///etc/passwd"]:
            with self.assertRaises(ValueError):
                hotrank.validate_url(bad)

    def test_allows_public_https(self):
        self.assertEqual(hotrank.validate_url("https://news.ycombinator.com/"),
                         "https://news.ycombinator.com/")


class TestOutput(unittest.TestCase):
    def test_markdown_and_json(self):
        items = hotrank.dedupe_and_rank([Item("测试标题示例", "源A", "https://a")])
        self.assertIn("测试标题示例", hotrank.to_markdown(items))
        self.assertEqual(json.loads(hotrank.to_json(items))[0]["title"], "测试标题示例")


if __name__ == "__main__":
    unittest.main()
