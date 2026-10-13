"""
 * [INPUT]: 依赖 extract、convert、publish 与 utils 的单篇归档能力。
 * [OUTPUT]: 提供 CLI，校验可选结构化译文、生成 Markdown、持久化幂等记录并控制发布入口。
 * [POS]: scripts 的任务编排层；不含网页解析或飞书协议细节。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import argparse
import json
from pathlib import Path
from convert import article_to_markdown
from extract import extract_article
from media import stage_resources
from publish import publish_article
from utils import article_id, normalize_url, read_json, safe_name, write_json_atomic


def _load_article_override(path, source):
    """加载显式提供的结构化译文，并拒绝与当前来源不一致的内容。"""
    article = read_json(path, {})
    if not article.get("complete") or not article.get("text") or not article.get("title"):
        raise ValueError("结构化译文缺少 title、text 或完整性标记")
    if normalize_url(article.get("source_url", "")) != source:
        raise ValueError("结构化译文的来源 URL 与当前归档链接不一致")
    return article


def run(url, config_path, publish=False, target=None, article_path=None):
    config = read_json(config_path, {})
    targets = config.get("targets", {})
    if not target:
        target = input("请选择目标 [public=公开 / private=私密]：").strip().lower()
    if target not in targets:
        raise ValueError("目标必须是 public 或 private")
    storage = Path(config.get("storage_dir", "./data")).expanduser()
    source = normalize_url(url); key = article_id(source); record_path = storage / "records" / f"{key}.json"
    record = read_json(record_path, {})
    if record.get("status") == "verified" and record.get("target") == target: return record
    article = _load_article_override(article_path, source) if article_path else extract_article(source)
    if article["content_mode"] == "rich":
        article["resources"] = stage_resources(article, storage / "output" / f"{key}_assets")
    markdown = article_to_markdown(article)
    output = storage / "output" / f"{safe_name(article['title'])}_{key}.md"
    output.parent.mkdir(parents=True, exist_ok=True); output.write_text(markdown, encoding="utf-8")
    record = {**record, "article_id": key, "source_url": source, "target": target, "content_mode": article["content_mode"], "resource_count": len(article.get("resources", [])), "language": article.get("language", "source"), "translation_mode": article.get("translation_mode", "none"), "markdown_path": str(output), "status": record.get("status", "markdown_ready")}
    write_json_atomic(record_path, record)
    if publish:
        def checkpoint(update):
            record.update(update)
            write_json_atomic(record_path, record)
        existing = None
        if record.get("document_id") and record.get("wiki_node_id"):
            existing = {"obj_token": record["document_id"], "node_token": record["wiki_node_id"]}
        record.update(publish_article(article, markdown, config, targets[target], existing_document=existing, state=record, checkpoint=checkpoint)); write_json_atomic(record_path, record)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(); parser.add_argument("url"); parser.add_argument("--config", required=True); parser.add_argument("--target", choices=("public", "private")); parser.add_argument("--publish", action="store_true"); parser.add_argument("--article-json", help="经人工或获授权模型翻译后的结构化文章 JSON")
    args = parser.parse_args()
    try:
        result = run(args.url, args.config, args.publish, args.target, args.article_json)
        print(f"[1/3] Markdown：{result['markdown_path']}"); print(f"[2/3] 状态：{result['status']}"); print("[3/3] 完成")
    except Exception as error:
        raise SystemExit(f"归档失败：{error}")
