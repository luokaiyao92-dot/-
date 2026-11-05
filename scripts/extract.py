"""
 * [INPUT]: 依赖 urllib 获取用户授权的公开 HTML，依赖 utils 规范化来源。
 * [OUTPUT]: 提供 extract_article，输出正文文本、行内加粗/链接、章节、列表、代码与表格块及完整性标记。
 * [POS]: scripts 的只读网页边界；将可识别 HTML 语义保留为中间块，页面不可读或正文为空时明确失败。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from utils import normalize_url


class _Text(HTMLParser):
    blocked = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form"}
    breaks = {"p", "div", "section", "article", "br", "li", "h1", "h2", "h3", "h4", "pre", "blockquote"}
    def __init__(self):
        super().__init__(); self.title = ""; self.lines = []; self._skip = 0; self._in_title = False; self._content_depth = 0; self.resources = []; self.blocks = []; self._active = None; self._lists = []; self._table = None; self._row = None; self._cell = None; self._bold_depth = 0; self._links = []
    def _flush(self):
        if not self._active:
            return
        text = "".join(self._active["parts"]).strip()
        if text:
            self.blocks.append({key: value for key, value in self._active.items() if key != "parts"} | {"text": text})
        self._active = None
    def _start_block(self, kind, **values):
        self._flush(); self._active = {"kind": kind, "parts": [], "elements": [], **values}
    def _append_element(self, data):
        if self._active is None:
            return
        element = {"text": data}
        if self._bold_depth:
            element["bold"] = True
        if self._links:
            element["url"] = self._links[-1]
        previous = self._active["elements"][-1] if self._active["elements"] else None
        if previous and previous.get("bold") == element.get("bold") and previous.get("url") == element.get("url"):
            previous["text"] += data
        else:
            self._active["elements"].append(element)
    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag in self.blocked: self._skip += 1
        if tag in {"article", "main"}: self._content_depth += 1
        if tag == "title": self._in_title = True
        if not self._skip and tag in self.breaks: self.lines.append("\n")
        if not self._skip and self._content_depth:
            if tag in {"strong", "b"}: self._bold_depth += 1
            elif tag == "a" and attributes.get("href") and not attributes["href"].startswith(("data:", "javascript:")):
                self._links.append(attributes["href"])
            if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}: self._start_block("heading", level=int(tag[1]))
            elif tag == "p": self._start_block("text")
            elif tag == "blockquote": self._start_block("quote")
            elif tag == "pre": self._start_block("code", language=attributes.get("data-language", ""))
            elif tag in {"ul", "ol"}: self._lists.append("ordered" if tag == "ol" else "bullet")
            elif tag == "li": self._start_block(self._lists[-1] if self._lists else "bullet", level=len(self._lists))
            elif tag == "table": self._flush(); self._table = []
            elif tag == "tr" and self._table is not None: self._row = []
            elif tag in {"th", "td"} and self._row is not None: self._cell = []
        if not self._skip and tag in {"img", "video", "audio", "source", "iframe", "a"}:
            source = attributes.get("src") or attributes.get("data-src") or attributes.get("href")
            if source and not source.startswith(("data:", "javascript:")):
                self.resources.append({"kind": tag, "url": source, "alt": attributes.get("alt", ""), "in_content": bool(self._content_depth), "width": attributes.get("width", ""), "height": attributes.get("height", "")})
    def handle_endtag(self, tag):
        if tag in self.blocked and self._skip: self._skip -= 1
        if tag in {"article", "main"} and self._content_depth: self._content_depth -= 1
        if tag == "title": self._in_title = False
        if self._content_depth and not self._skip:
            if tag in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "blockquote", "pre", "li"}: self._flush()
            elif tag in {"ul", "ol"} and self._lists: self._lists.pop()
            elif tag in {"th", "td"} and self._cell is not None:
                self._row.append("".join(self._cell).strip()); self._cell = None
            elif tag == "tr" and self._row is not None:
                self._table.append(self._row); self._row = None
            elif tag == "table" and self._table is not None:
                if self._table: self.blocks.append({"kind": "table", "rows": self._table})
                self._table = None
            if tag in {"strong", "b"} and self._bold_depth: self._bold_depth -= 1
            elif tag == "a" and self._links: self._links.pop()
    def handle_data(self, data):
        if self._in_title: self.title += data
        if not self._skip: self.lines.append(data)
        if self._active is not None and not self._skip:
            self._active["parts"].append(data); self._append_element(data)
        if self._cell is not None and not self._skip: self._cell.append(data)


def _resource_url(source_url, resource_url):
    """将页面内相对资源地址稳定地解析为可下载的绝对地址。"""
    return urljoin(source_url, resource_url)


def _deduplicate_rendered_blocks(blocks):
    """移除页面壳层重复渲染的完整正文，不按内容关键词过滤原文。"""
    normalized = list(blocks)
    while normalized and normalized[0].get("kind") == "heading" and normalized[0].get("text", "").strip().lower() == "article":
        normalized = normalized[1:]
    if len(normalized) >= 2 and normalized[0].get("kind") == "heading" and normalized[0].get("text", "").strip().lower() == "conversation" and normalized[1].get("kind") == "heading" and normalized[1].get("level") == 1:
        normalized = normalized[1:]
    minimum_blocks, minimum_text = 8, 500
    for start in range(len(normalized)):
        for size in range((len(normalized) - start) // 2, minimum_blocks - 1, -1):
            repeated = normalized[start:start + size]
            if repeated == normalized[start + size:start + size * 2] and sum(len(block.get("text", "")) for block in repeated) >= minimum_text:
                return normalized[:start] + repeated + normalized[start + size * 2:]
    return normalized


def _body_from_blocks(blocks, fallback):
    """以已去重的语义块构造正文，缺少语义块时保留文本提取兜底。"""
    parts = []
    for block in blocks:
        if block.get("kind") == "table":
            parts.extend(" | ".join(row) for row in block.get("rows", []))
        elif block.get("text"):
            parts.append(block["text"])
    return "\n\n".join(parts) or fallback


def _absolute_inline_links(blocks, source_url):
    """将正文中保留的相对超链接解析为可直接写入飞书的绝对地址。"""
    for block in blocks:
        for element in block.get("elements", []):
            if element.get("url"):
                element["url"] = urljoin(source_url, element["url"])
    return blocks


def extract_article(url, timeout=20):
    source_url = normalize_url(url)
    request = Request(source_url, headers={"User-Agent": "x-feishu-archive/0.1 (+authorized personal archiving)"})
    with urlopen(request, timeout=timeout) as response:
        if response.status != 200: raise RuntimeError(f"页面读取失败: HTTP {response.status}")
        content_type = response.headers.get_content_type()
        if content_type not in {"text/html", "application/xhtml+xml"}: raise RuntimeError(f"不支持的内容类型: {content_type}")
        html = response.read(5_000_000).decode(response.headers.get_content_charset() or "utf-8", "replace")
    parser = _Text(); parser.feed(html)
    lines = [" ".join(unescape(x).split()) for x in "".join(parser.lines).splitlines()]
    fallback_body = "\n\n".join(x for x in lines if len(x) > 1)
    blocks = _absolute_inline_links(_deduplicate_rendered_blocks(parser.blocks), source_url)
    body = _body_from_blocks(blocks, fallback_body)
    if len(body) < 80: raise RuntimeError("未提取到足够正文；页面可能需要登录或由 JavaScript 渲染")
    resources = []
    resource_urls = set()
    ignored = ("logo", "avatar", "icon", "emoji", "sprite", "pixel", "tracker", "profile_images", "card_img")
    for resource in parser.resources:
        resource = {**resource, "url": _resource_url(source_url, resource["url"])}
        url_lower = resource["url"].lower()
        if any(word in url_lower for word in ignored): continue
        if resource["kind"] == "img" and resource["width"].isdigit() and int(resource["width"]) <= 64: continue
        if resource["url"] in resource_urls: continue
        if resource["kind"] in {"img", "video", "audio", "iframe"} and (resource["in_content"] or len(resource["alt"]) >= 8):
            resources.append(resource); resource_urls.add(resource["url"])
    article_heading = next((block["text"] for block in blocks if block.get("kind") == "heading" and block.get("level") == 1), None)
    return {"source_url": source_url, "title": article_heading or " ".join(unescape(parser.title).split()) or source_url, "text": body, "blocks": blocks, "resources": resources, "content_mode": "rich" if resources else "text", "complete": True}
