"""
[INPUT]: 依赖文章资源清单、urllib 与本地资源目录。
[OUTPUT]: 提供图片下载、SHA-256 去重和严格资源完整性检查。
[POS]: 富媒体链路的本地资源层；不调用飞书且不解析正文。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import hashlib
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class MediaError(RuntimeError):
    pass


def stage_resources(article, asset_dir, timeout=30):
    resources = article.get("resources", [])
    unsupported = [item["kind"] for item in resources if item["kind"] != "img"]
    if unsupported:
        raise MediaError(f"暂不支持的富媒体类型：{', '.join(sorted(set(unsupported)))}")
    staged, seen = [], set()
    asset_dir = Path(asset_dir); asset_dir.mkdir(parents=True, exist_ok=True)
    for item in resources:
        request = Request(item["url"], headers={"User-Agent": "x-feishu-archive/0.1 (+authorized personal archiving)"})
        try:
            with urlopen(request, timeout=timeout) as response:
                data = response.read(20_000_001)
                content_type = response.headers.get_content_type()
        except Exception as error:
            raise MediaError(f"图片下载失败：{item['url']}") from error
        if len(data) > 20_000_000 or not content_type.startswith("image/"):
            raise MediaError(f"图片不可归档：{item['url']}")
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen: continue
        seen.add(digest)
        suffix = Path(urlsplit(item["url"]).path).suffix or ".img"
        path = asset_dir / f"image_{len(staged) + 1:02d}_{digest[:12]}{suffix}"
        path.write_bytes(data)
        staged.append({**item, "path": str(path), "sha256": digest, "content_type": content_type})
    return staged
