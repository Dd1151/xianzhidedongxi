#!/usr/bin/env python3
"""hotrank - 多平台公开热榜聚合工具。

仅聚合公开榜单的标题信息，不抓取需登录/授权的内容，
不绕过任何验证码或访问控制。版权归原平台所有。
零第三方依赖，仅使用 Python 标准库。
"""

import argparse
import ipaddress
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser

USER_AGENT = "hotrank/0.1 (+https://github.com/Dd1151/xianzhidedongxi)"
REQUEST_INTERVAL = 1.0  # 秒，抓取礼仪：请求间隔
TIMEOUT = 15
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 响应大小上限，防超大响应耗尽内存

# 内置公开数据源示例（均为公开页面，无需登录）
# type: "html" 通用标题解析；"json" 按 json_path 取列表
BUILTIN_SOURCES = {
    "hackernews": {
        "name": "Hacker News",
        "url": "https://news.ycombinator.com/",
        "type": "html",
    },
    "github-trending": {
        "name": "GitHub Trending",
        "url": "https://github.com/trending",
        "type": "html",
    },
    "v2ex-hot": {
        "name": "V2EX 热门",
        "url": "https://www.v2ex.com/?tab=hot",
        "type": "html",
    },
}


@dataclass
class Item:
    title: str
    source: str
    url: str = ""
    heat: float = 0.0
    mentions: int = 1
    sources: list = field(default_factory=list)


NOISE_RE = re.compile(r"(comments?$|hours? ago$|^[\w-]+\.(com|net|org|io)$)", re.I)
NAV_STOPWORDS = {"sign in", "sign up", "security", "contact", "about", "blog",
                 "pricing", "features", "docs", "support", "home", "login"}


class TitleParser(HTMLParser):
    """从 HTML 中提取链接文本作为候选标题（通用解析）。"""

    def __init__(self):
        super().__init__()
        self.items = []
        self._in_a = False
        self._href = ""
        self._buf = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self._in_a = True
            self._href = dict(attrs).get("href", "")
            self._buf = []

    def handle_data(self, data):
        if self._in_a:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self._in_a:
            text = " ".join("".join(self._buf).split())
            if 12 <= len(text) <= 120 and text.lower() not in NAV_STOPWORDS and not NOISE_RE.search(text):
                self.items.append((text, self._href))
            self._in_a = False


def parse_html_titles(html_text):
    """解析 HTML，返回 [(标题, 链接), ...]，按出现顺序去重。"""
    parser = TitleParser()
    try:
        parser.feed(html_text)
    except Exception:
        pass
    seen, out = set(), []
    for title, href in parser.items:
        if title not in seen:
            seen.add(title)
            out.append((title, href))
    return out


def parse_json_items(data, title_key="title", url_key="url", heat_key="heat"):
    """从 JSON 列表解析条目；data 可为 list 或含 list 的 dict。"""
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list):
                data = v
                break
        else:
            return []
    out = []
    for entry in data if isinstance(data, list) else []:
        if isinstance(entry, dict) and entry.get(title_key):
            out.append((str(entry[title_key]), str(entry.get(url_key, "")),
                        float(entry.get(heat_key, 0) or 0)))
        elif isinstance(entry, str):
            out.append((entry, "", 0.0))
    return out


def validate_url(url):
    """URL 白名单校验（SSRF 防护）：仅 https、拒绝本机/私网/保留地址。

    数据源为内置配置或用户本地配置，不接受远程下发的 URL；
    此校验是纵深防御，防止误配指向内网服务。
    """
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"仅允许 https 数据源: {url}")
    host = parsed.hostname or ""
    if host in ("localhost",) or host.endswith(".local"):
        raise ValueError(f"拒绝本机地址: {url}")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return url  # 域名形式，交由 DNS 解析
    if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_link_local:
        raise ValueError(f"拒绝私网/保留地址: {url}")
    return url


def fetch(url):
    """抓取公开页面；失败抛异常由调用方降级处理。

    无凭据、无 Cookie；带超时与响应大小上限。
    """
    validate_url(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        validate_url(resp.geturl())  # 重定向落点同样校验
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read(MAX_RESPONSE_BYTES + 1)[:MAX_RESPONSE_BYTES].decode(
            charset, errors="replace")


def collect(source_ids, sources=None, fetcher=fetch, interval=REQUEST_INTERVAL):
    """聚合多源条目；单源失败优雅降级（跳过并记录警告）。"""
    sources = sources or BUILTIN_SOURCES
    items, warnings = [], []
    for i, sid in enumerate(source_ids):
        cfg = sources.get(sid)
        if not cfg:
            warnings.append(f"未知数据源: {sid}")
            continue
        if i and interval:
            time.sleep(interval)
        try:
            raw = fetcher(cfg["url"])
            if cfg.get("type") == "json":
                parsed = parse_json_items(json.loads(raw))
                items += [Item(t, cfg["name"], u, h) for t, u, h in parsed]
            else:
                items += [Item(t, cfg["name"], u) for t, u in parse_html_titles(raw)]
        except Exception as exc:  # 网络/解析失败不中断整体
            warnings.append(f"{cfg['name']} 抓取失败，已跳过: {exc}")
    return items, warnings


def normalize(title):
    return re.sub(r"[\s\W_]+", "", title.lower())


def dedupe_and_rank(items, keyword=None, limit=30):
    """关键词过滤、按归一化标题去重合并、按出现次数与热度排序。"""
    if keyword:
        kw = keyword.lower()
        items = [it for it in items if kw in it.title.lower()]
    merged = {}
    for it in items:
        key = normalize(it.title)
        if key in merged:
            m = merged[key]
            m.mentions += 1
            m.heat = max(m.heat, it.heat)
            if it.source not in m.sources:
                m.sources.append(it.source)
        else:
            it.sources = [it.source]
            merged[key] = it
    ranked = sorted(merged.values(),
                    key=lambda x: (x.mentions, x.heat), reverse=True)
    return ranked[:limit]


def to_markdown(items, title="热榜聚合"):
    lines = [f"# {title}", ""]
    for i, it in enumerate(items, 1):
        src = "/".join(it.sources or [it.source])
        link = f"[{it.title}]({it.url})" if it.url.startswith("http") else it.title
        lines.append(f"{i}. {link}（{src}，出现{it.mentions}次）")
    return "\n".join(lines) + "\n"


def to_json(items):
    return json.dumps(
        [{"title": it.title, "url": it.url, "sources": it.sources or [it.source],
          "mentions": it.mentions, "heat": it.heat} for it in items],
        ensure_ascii=False, indent=2) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="多平台公开热榜聚合工具")
    ap.add_argument("--sources", default=",".join(BUILTIN_SOURCES),
                    help="逗号分隔的数据源 id，默认全部内置源")
    ap.add_argument("--keyword", default=None, help="只保留含关键词的标题")
    ap.add_argument("--limit", type=int, default=30, help="输出条数上限")
    ap.add_argument("--format", choices=["markdown", "json"], default="markdown")
    ap.add_argument("--list-sources", action="store_true", help="列出内置数据源")
    args = ap.parse_args(argv)

    if args.list_sources:
        for sid, cfg in BUILTIN_SOURCES.items():
            print(f"{sid}\t{cfg['name']}\t{cfg['url']}")
        return 0

    items, warnings = collect([s.strip() for s in args.sources.split(",") if s.strip()])
    for w in warnings:
        print(f"[警告] {w}", file=sys.stderr)
    ranked = dedupe_and_rank(items, keyword=args.keyword, limit=args.limit)
    print(to_json(ranked) if args.format == "json" else to_markdown(ranked), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
