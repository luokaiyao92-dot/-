"""
 * [INPUT]: 依赖带有章节、列表、代码与表格块的结构化文章字典。
 * [OUTPUT]: 提供 article_to_blocks 与 article_to_markdown，保持原文层级、表格矩阵和行内语义，且不重复文档标题。
 * [POS]: scripts 的纯转换层；为 Markdown 和飞书原生块提供同一内容模型。
 * [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
from datetime import date


def _source_blocks(article):
    blocks = article.get("blocks") or [{"kind": "text", "text": part} for part in article["text"].split("\n\n") if part]
    if blocks and blocks[0].get("kind") == "heading" and blocks[0].get("level") == 1 and blocks[0].get("text") == article["title"]:
        return blocks[1:]
    return blocks


def _markdown_text(block):
    elements = block.get("elements")
    if not elements:
        return block["text"]
    rendered = []
    for element in elements:
        value = element["text"]
        if element.get("url"):
            value = f"[{value}]({element['url']})"
        if element.get("bold"):
            value = f"**{value}**"
        rendered.append(value)
    return "".join(rendered)


def _unsupported_media_blocks(article):
    blocks = []
    for resource in article.get("unsupported_resources", []):
        label = f"未归档{resource['kind']}（原文链接）"
        blocks.append({"kind": "text", "text": label, "elements": [{"text": label, "url": resource["url"]}]})
    return blocks


def article_to_blocks(article, include_resources=True):
    """构造与飞书原生块一一对应的中间结构，不经由 Markdown 回读解析。"""
    if not article.get("complete") or not article.get("text"):
        raise ValueError("不完整文章不可转换")
    blocks = [
        {"kind": "text", "text": f"来源：{article['source_url']}"},
        {"kind": "text", "text": f"归档日期：{date.today().isoformat()}"},
        {"kind": "divider"},
    ]
    blocks.extend(_source_blocks(article))
    if include_resources:
        blocks.extend({"kind": "image", **resource} for resource in article.get("resources", []) if resource["kind"] == "img")
    blocks.extend(_unsupported_media_blocks(article))
    blocks.extend([{"kind": "divider"}, {"kind": "text", "text": f"原文链接：{article['source_url']}"}])
    return blocks


def article_to_markdown(article, include_resources=True):
    if not article.get("complete") or not article.get("text"):
        raise ValueError("不完整文章不可转换")
    resource_lines = []
    for resource in article.get("resources", []) if include_resources else []:
        if resource["kind"] == "img": resource_lines.append(f"![{resource['alt'] or '原文配图'}]({resource['url']})")
        else: resource_lines.append(f"[{resource['kind']} 资源]({resource['url']})")
    resource_lines.extend(f"[未归档{resource['kind']}（原文链接）]({resource['url']})" for resource in article.get("unsupported_resources", []))
    rendered = []
    for block in _source_blocks(article):
        kind = block["kind"]
        if kind == "heading": rendered.append("#" * block["level"] + " " + _markdown_text(block))
        elif kind == "bullet": rendered.append("- " + _markdown_text(block))
        elif kind == "ordered": rendered.append("1. " + _markdown_text(block))
        elif kind == "quote": rendered.append("> " + _markdown_text(block))
        elif kind == "code": rendered.append(f"```{block.get('language', '')}\n{block['text']}\n```")
        elif kind == "table":
            rows = block["rows"]
            if rows:
                width = max(len(row) for row in rows)
                normalized = [row + [""] * (width - len(row)) for row in rows]
                rendered.append("| " + " | ".join(normalized[0]) + " |")
                rendered.append("| " + " | ".join(["---"] * width) + " |")
                rendered.extend("| " + " | ".join(row) + " |" for row in normalized[1:])
        elif kind == "text": rendered.append(_markdown_text(block))
    body = "\n\n".join(rendered) or article["text"]
    return "\n".join([f"# {article['title']}", "", f"> 来源：{article['source_url']}", f"> 归档日期：{date.today().isoformat()}", ">", "---", "", body, "", *resource_lines, "", "---", "", f"原文链接：{article['source_url']}", ""])
