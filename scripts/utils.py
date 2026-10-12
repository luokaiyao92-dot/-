"""
 * [INPUT]: Python 标准库的文件与 URL 工具。
 * [OUTPUT]: 提供原子 JSON 记录、URL 规范化与安全文件名。
 * [POS]: scripts 的基础设施层；不依赖提取、转换或飞书实现。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def normalize_url(url):
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("需要一个 http(s) 链接")
    kept = [(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith(("utm_", "fbclid", "gclid"))]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", urlencode(kept), ""))


def article_id(url):
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def safe_name(value):
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", value).strip(" ._")[:80] or "untitled"


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json_atomic(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
