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
from extract import _Text, _resource_url
from main import _load_article_override
from publish import publish_article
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

    def test_relative_resource_url_is_resolved_from_article_origin(self):
        self.assertEqual(
            _resource_url("https://developers.openai.com/blog/article", "/images/cover.webp"),
            "https://developers.openai.com/images/cover.webp",
        )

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
