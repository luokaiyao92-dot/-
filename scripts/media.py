"""
[INPUT]: 依赖文章资源清单、urllib 与本地资源目录。
[OUTPUT]: 提供并行图片下载、持久化 URL 缓存、SHA-256 去重和严格资源完整性检查。
[POS]: 富媒体链路的本地资源层；不调用飞书且不解析正文。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class MediaError(RuntimeError):
    pass


def _download_image(item, timeout):
    request = Request(item["url"], headers={"User-Agent": "x-feishu-archive/0.1 (+authorized personal archiving)"})
    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(20_000_001)
            content_type = response.headers.get_content_type()
    except Exception as error:
        raise MediaError(f"图片下载失败：{item['url']}") from error
    if len(data) > 20_000_000 or not content_type.startswith("image/"):
        raise MediaError(f"图片不可归档：{item['url']}")
    return data, content_type


def stage_resources(article, asset_dir, timeout=30):
    resources = article.get("resources", [])
    article["unsupported_resources"] = [item for item in resources if item["kind"] != "img"]
    resources = [item for item in resources if item["kind"] == "img"]
    staged, seen = [], set()
    asset_dir = Path(asset_dir); asset_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = asset_dir / "resources.json"
    try:
        cached = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        cached = {}
    pending, resolved = [], {}
    for item in resources:
        previous = cached.get(item["url"])
        if previous and Path(previous["path"]).is_file():
            resolved[item["url"]] = previous
        else:
            pending.append(item)
    if pending:
        with ThreadPoolExecutor(max_workers=min(4, len(pending))) as executor:
            futures = {executor.submit(_download_image, item, timeout): item for item in pending}
            for future in as_completed(futures):
                item = futures[future]
                data, content_type = future.result()
                digest = hashlib.sha256(data).hexdigest()
                suffix = Path(urlsplit(item["url"]).path).suffix or ".img"
                path = asset_dir / f"image_{len(resolved) + 1:02d}_{digest[:12]}{suffix}"
                path.write_bytes(data)
                resolved[item["url"]] = {"path": str(path), "sha256": digest, "content_type": content_type}
    for item in resources:
        saved = resolved[item["url"]]
        cached[item["url"]] = saved
        if saved["sha256"] in seen:
            continue
        seen.add(saved["sha256"])
        staged.append({**item, **saved})
    manifest_path.write_text(json.dumps(cached, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return staged
