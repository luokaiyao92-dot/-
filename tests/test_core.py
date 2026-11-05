"""
[INPUT]: 依赖 scripts 的纯函数和临时目录。
[OUTPUT]: 提供无需网络或飞书凭据的单元测试。
[POS]: x-feishu-archive 的本地验收边界，隔离外部服务。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
from convert import article_to_blocks, article_to_markdown
from extract import _Text, _deduplicate_rendered_blocks, _resource_url
from main import _load_article_override
from publish import FeishuClient, _normalized_markdown, publish_article
from utils import article_id, normalize_url


class CoreTests(unittest.TestCase):
    def test_tracking_parameters_do_not_change_identity(self):
        self.assertEqual(normalize_url("https://Example.com/a?utm_source=x&id=1"), "https://example.com/a?id=1")
        self.assertEqual(article_id(normalize_url("https://example.com/a?utm_source=x")), article_id("https://example.com/a"))

    def test_markdown_keeps_body_text(self):
        article = {"title": "标题", "source_url": "https://example.com/a", "text": "第一段\n\n第二段", "complete": True}
        markdown = article_to_markdown(article)
        self.assertIn("第一段\n\n第二段", markdown)
        self.assertIn("来源：https://example.com/a", markdown)

    def test_structured_blocks_preserve_heading_and_table(self):
        article = {"title": "标题", "source_url": "https://example.com/a", "text": "兜底正文", "complete": True, "blocks": [{"kind": "heading", "level": 2, "text": "章节"}, {"kind": "table", "rows": [["字段", "值"], ["模式", "稳定"]]}]}
        blocks = article_to_blocks(article)
        self.assertIn({"kind": "heading", "level": 2, "text": "章节"}, blocks)
        self.assertIn({"kind": "table", "rows": [["字段", "值"], ["模式", "稳定"]]}, blocks)

    def test_resource_detector_ignores_decorative_images(self):
        parser = _Text(); parser.feed('<img src="/logo.png"><article><img src="https://a.test/photo.jpg" alt="正文配图说明文字"></article>')
        self.assertEqual(len(parser.resources), 2)

    def test_parser_preserves_bold_and_link_runs(self):
        parser = _Text(); parser.feed('<article><p>普通<strong>加粗</strong><a href="/guide">链接</a></p></article>')
        self.assertEqual(parser.blocks[0]["elements"], [{"text": "普通"}, {"text": "加粗", "bold": True}, {"text": "链接", "url": "/guide"}])

    def test_html_semantics_cover_text_heading_list_quote_code_table_and_image(self):
        parser = _Text(); parser.feed('<article><h1>标题</h1><h2>章节</h2><p>正文</p><ul><li>列表</li></ul><blockquote>引用</blockquote><pre data-language="python">print(1)</pre><table><tr><th>列</th></tr><tr><td>值</td></tr></table><img src="/image.png" alt="正文图片说明"></article>')
        self.assertEqual([block["kind"] for block in parser.blocks], ["heading", "heading", "text", "bullet", "quote", "code", "table"])
        self.assertEqual(parser.blocks[-1]["rows"], [["列"], ["值"]])
        self.assertEqual(parser.resources[0]["kind"], "img")

    def test_document_title_is_not_repeated_as_body_heading(self):
        article = {"title": "文章标题", "source_url": "https://example.com/a", "text": "正文内容足够用于验证", "complete": True, "blocks": [{"kind": "heading", "level": 1, "text": "文章标题"}, {"kind": "heading", "level": 2, "text": "章节"}]}
        blocks = article_to_blocks(article)
        self.assertNotIn({"kind": "heading", "level": 1, "text": "文章标题"}, blocks)
        self.assertIn({"kind": "heading", "level": 2, "text": "章节"}, blocks)

    def test_feishu_text_elements_keep_bold_and_link(self):
        elements = FeishuClient._elements([{"text": "重点", "bold": True, "url": "https://example.com"}])
        self.assertEqual(elements, [{"text_run": {"content": "重点", "text_element_style": {"bold": True, "link": {"url": "https://example.com"}}}}])

    def test_remote_markdown_normalizes_html_entities_and_escapes(self):
        self.assertEqual(_normalized_markdown("https://x.com/a?a=1&amp;s=2\\!"), "https://x.com/a?a=1&s=2!")

    def test_unsupported_media_is_kept_as_native_source_link(self):
        article = {"title": "标题", "source_url": "https://example.com/a", "text": "正文内容足够用于验证", "complete": True, "unsupported_resources": [{"kind": "video", "url": "https://example.com/a.mp4"}]}
        blocks = article_to_blocks(article)
        self.assertIn({"kind": "text", "text": "未归档video（原文链接）", "elements": [{"text": "未归档video（原文链接）", "url": "https://example.com/a.mp4"}]}, blocks)

    def test_native_block_mapping_covers_all_supported_article_structure(self):
        client = FeishuClient.__new__(FeishuClient); captured = []
        client._append_children = lambda document, parent, children: captured.extend(children)
        client._append_table = lambda document, rows: captured.append({"native_table": rows})
        client.append_structure("doc", [
            {"kind": "heading", "level": 1, "text": "一级章节"}, {"kind": "heading", "level": 2, "text": "二级章节"},
            {"kind": "text", "text": "正文"}, {"kind": "bullet", "text": "无序项"}, {"kind": "ordered", "text": "有序项"},
            {"kind": "quote", "text": "引用"}, {"kind": "code", "text": "print(1)"}, {"kind": "table", "rows": [["列"], ["值"]]},
        ])
        self.assertEqual([item["block_type"] for item in captured[:-1]], [3, 4, 2, 12, 13, 15, 14])
        self.assertEqual(captured[-1], {"native_table": [["列"], ["值"]]})

    def test_relative_resource_url_is_resolved_from_article_origin(self):
        self.assertEqual(
            _resource_url("https://developers.openai.com/blog/article", "/images/cover.webp"),
            "https://developers.openai.com/images/cover.webp",
        )

    def test_complete_repeated_rendering_is_removed_without_text_filtering(self):
        original = [{"kind": "heading", "level": 1, "text": "标题"}] + [{"kind": "text", "text": f"正文段落 {index}：" + "这是用于验证完整重复渲染的内容。" * 8} for index in range(8)]
        self.assertEqual(_deduplicate_rendered_blocks(original + original), original)

    def test_complete_repeated_rendering_after_shell_prefix_is_removed(self):
        original = [{"kind": "heading", "level": 1, "text": "标题"}] + [{"kind": "text", "text": f"正文段落 {index}：" + "这是用于验证完整重复渲染的内容。" * 8} for index in range(8)]
        prefix = [{"kind": "heading", "level": 2, "text": "页面壳"}]
        self.assertEqual(_deduplicate_rendered_blocks(prefix + original + original), prefix + original)

    def test_leading_x_page_shell_heading_is_removed(self):
        blocks = [{"kind": "heading", "level": 2, "text": "Conversation"}, {"kind": "heading", "level": 1, "text": "文章标题"}, {"kind": "text", "text": "正文"}]
        self.assertEqual(_deduplicate_rendered_blocks(blocks), blocks[1:])

    def test_short_repetition_is_not_removed(self):
        block = {"kind": "text", "text": "短段落"}
        self.assertEqual(_deduplicate_rendered_blocks([block, block]), [block, block])

    def test_translation_override_rejects_another_source(self):
        from tempfile import TemporaryDirectory
        import json
        with TemporaryDirectory() as directory:
            path = Path(directory) / "translation.json"
            path.write_text(json.dumps({"source_url": "https://example.com/other", "title": "译文", "text": "完整译文", "complete": True}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "来源 URL"):
                _load_article_override(path, "https://example.com/article")

    def test_publish_refuses_unverified_target(self):
        with self.assertRaisesRegex(RuntimeError, "space_id"):
            publish_article({}, "", {"feishu": {}}, {})

    def test_publish_reuses_collection_and_verifies_remote_text(self):
        class Client:
            def list_nodes(self, space, parent): return [{"title": "文章收藏", "node_token": "folder", "obj_type": "docx"}] if parent is None else []
            def create_node(self, space, title, parent=None): return {"node_token": "doc", "obj_token": "docx"}
            def append_structure(self, document, blocks): self.written = "\n".join(block.get("text", "") for block in blocks)
            def append_images(self, document, resources, media_state=None, checkpoint=None): self.images = resources
            def markdown(self, document): return getattr(self, "written", "")
        article = {"title": "文章", "source_url": "https://example.com/a", "text": "正文内容足够用于验证", "complete": True}
        result = publish_article(article, "https://example.com/a\n正文内容足够用于验证", {"feishu": {"collection_title": "文章收藏"}}, {"space_id": "space"}, Client())
        self.assertEqual(result["status"], "verified")

    def test_rich_publish_routes_images_to_media_method(self):
        class Client:
            def list_nodes(self, space, parent): return [{"title": "文章收藏", "node_token": "folder"}] if parent is None else []
            def create_node(self, space, title, parent=None): return {"node_token": "doc", "obj_token": "docx"}
            def append_structure(self, document, blocks): self.written = "\n".join(block.get("text", "") for block in blocks)
            def append_images(self, document, resources, media_state=None, checkpoint=None): self.images = resources
            def markdown(self, document): return getattr(self, "written", "")
        article = {"title": "文章", "source_url": "https://example.com/a", "text": "正文内容足够用于验证", "complete": True, "content_mode": "rich", "resources": [{"kind": "img", "path": "/tmp/a.jpg"}]}
        client = Client(); publish_article(article, "本地 Markdown", {"feishu": {"collection_title": "文章收藏"}}, {"space_id": "space"}, client)
        self.assertEqual(len(client.images), 1)

    def test_publish_preserves_native_table_block(self):
        class Client:
            def list_nodes(self, space, parent): return [{"title": "文章收藏", "node_token": "folder"}] if parent is None else []
            def create_node(self, space, title, parent=None): return {"node_token": "doc", "obj_token": "docx"}
            def append_structure(self, document, blocks): self.blocks = blocks; self.written = "正文内容足够用于验证"
            def append_images(self, document, resources, media_state=None, checkpoint=None): pass
            def markdown(self, document): return f"https://example.com/a\\n{getattr(self, 'written', '')}"
        article = {"title": "文章", "source_url": "https://example.com/a", "text": "正文内容足够用于验证", "complete": True, "blocks": [{"kind": "heading", "level": 2, "text": "技术要求"}, {"kind": "table", "rows": [["字段", "值"], ["模式", "原生表格"]]}]}
        client = Client(); publish_article(article, "本地 Markdown", {"feishu": {"collection_title": "文章收藏"}}, {"space_id": "space"}, client)
        self.assertIn({"kind": "table", "rows": [["字段", "值"], ["模式", "原生表格"]]}, client.blocks)

    def test_publish_checkpoints_document_before_writing(self):
        updates = []
        class Client:
            def list_nodes(self, space, parent): return [{"title": "文章收藏", "node_token": "folder"}] if parent is None else []
            def create_node(self, space, title, parent=None): return {"node_token": "doc", "obj_token": "docx"}
            def markdown(self, document): return ""
            def append_structure(self, document, blocks): raise RuntimeError("模拟中断")
        article = {"title": "文章", "source_url": "https://example.com/a", "text": "正文内容足够用于验证", "complete": True}
        with self.assertRaisesRegex(RuntimeError, "模拟中断"):
            publish_article(article, "本地 Markdown", {"feishu": {"collection_title": "文章收藏"}}, {"space_id": "space"}, Client(), checkpoint=updates.append)
        self.assertEqual(updates[0]["document_id"], "docx")


if __name__ == "__main__":
    unittest.main()
