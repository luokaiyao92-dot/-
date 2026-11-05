"""
[INPUT]: 飞书应用身份、已验证目标空间及结构化文章块。
[OUTPUT]: 提供目录解析、Docx 创建、保留行内样式的原生文本/标题/列表/代码/表格写入、有限重试和远端回读。
[POS]: 唯一外部写入边界；以表格单元格子块保证结构化发布，只由获得用户发布确认的调用方使用。
[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
"""
import json
import os
import re
import subprocess
import time
import uuid
from html import unescape
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from convert import article_to_blocks, article_to_markdown


class FeishuError(RuntimeError):
    pass


def _retry_delay(error, attempt):
    retry_after = getattr(error, "headers", {}).get("Retry-After") if getattr(error, "headers", None) else None
    try:
        return min(float(retry_after), 3.0)
    except (TypeError, ValueError):
        return min(0.25 * (2 ** attempt), 1.0)


def _normalized_markdown(value):
    """飞书 Markdown 导出会转义标点；仅消除无损转义后再比较正文。"""
    return unescape(re.sub(r"\\([!\"#$%&'()*+,\-./:;<=>?@[\\\]^_`{|}~])", r"\1", value))


def _remote_matches(article, remote):
    """以实际发布的结构块正文作为锚点，避免页面摘要干扰回读校验。"""
    candidates = [block.get("text", "") for block in article.get("blocks", [])]
    anchors = [text for text in candidates if len(text) >= 24][:3]
    if not anchors:
        anchors = [article["text"][:80]]
    return article["source_url"] in remote and all(anchor in remote for anchor in anchors)


def _credential(env_name):
    if os.environ.get(env_name): return os.environ[env_name]
    service = "x-feishu-archive-app-id" if env_name.endswith("APP_ID") else "x-feishu-archive-app-secret"
    try:
        return subprocess.check_output(["security", "find-generic-password", "-a", os.environ.get("USER", ""), "-s", service, "-w"], text=True).strip()
    except subprocess.CalledProcessError as error:
        raise FeishuError(f"钥匙串中缺少 {env_name}") from error


class FeishuClient:
    def __init__(self, config, request=None):
        self.base = config["base_url"].rstrip("/"); self.app_id = _credential(config["app_id_env"]); self.secret = _credential(config["app_secret_env"])
        self.request = request or self._request; self.token = None
    def _request(self, method, path, data=None, token=None):
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if token: headers["Authorization"] = f"Bearer {token}"
        body = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
        for attempt in range(3):
            try:
                with urlopen(Request(self.base + path, body, headers, method=method), timeout=25) as response:
                    return json.loads(response.read().decode())
            except HTTPError as error:
                detail = error.read().decode("utf-8", "replace")[:800]
                if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                    raise FeishuError(f"HTTP {error.code}: {detail}") from error
                time.sleep(_retry_delay(error, attempt))
            except URLError as error:
                if attempt == 2:
                    raise FeishuError("飞书网络请求失败") from error
                time.sleep(_retry_delay(error, attempt))
    def call(self, method, path, data=None):
        if self.token is None:
            token_result = self.request("POST", "/auth/v3/tenant_access_token/internal", {"app_id": self.app_id, "app_secret": self.secret})
            self._check(token_result); self.token = token_result.get("tenant_access_token")
        result = self.request(method, path, data, self.token); self._check(result); return result["data"]
    @staticmethod
    def _check(result):
        if result.get("code", 0) != 0: raise FeishuError(f"飞书 API 错误 {result.get('code')}: {result.get('msg', 'unknown')}")
    def list_nodes(self, space_id, parent=None):
        suffix = "?" + urlencode({"parent_node_token": parent}) if parent else ""
        return self.call("GET", f"/wiki/v2/spaces/{space_id}/nodes{suffix}").get("items", [])
    def create_node(self, space_id, title, parent=None):
        data = {"obj_type": "docx", "node_type": "origin", "title": title}
        if parent: data["parent_node_token"] = parent
        return self.call("POST", f"/wiki/v2/spaces/{space_id}/nodes", data)["node"]
    @staticmethod
    def _elements(value):
        runs = value if isinstance(value, list) else [{"text": value}]
        elements = []
        for run in runs:
            style = {}
            if run.get("bold"): style["bold"] = True
            if run.get("url"): style["link"] = {"url": run["url"]}
            text_run = {"content": run["text"]}
            if style: text_run["text_element_style"] = style
            elements.append({"text_run": text_run})
        return elements
    def _children(self, document_id, parent_id):
        return self.call("GET", f"/docx/v1/documents/{document_id}/blocks/{parent_id}/children").get("items", [])
    def _append_children(self, document_id, parent_id, children):
        return self.call("POST", f"/docx/v1/documents/{document_id}/blocks/{parent_id}/children", {"children": children, "index": -1})
    def append_structure(self, document_id, blocks):
        """按原生块写入；表格因单元格是子块而逐格填充。"""
        simple = []
        block_types = {"text": (2, "text"), "heading": (None, None), "bullet": (12, "bullet"), "ordered": (13, "ordered"), "quote": (15, "quote"), "code": (14, "code")}
        def flush_simple():
            while simple:
                batch, simple[:] = simple[:40], simple[40:]
                self._append_children(document_id, document_id, batch)
        for block in blocks:
            if block["kind"] == "divider":
                simple.append({"block_type": 22, "divider": {}})
            elif block["kind"] == "table":
                flush_simple()
                self._append_table(document_id, block["rows"])
            elif block["kind"] in block_types:
                block_type, field = block_types[block["kind"]]
                if block["kind"] == "heading":
                    block_type, field = 2 + block["level"], f"heading{block['level']}"
                content = block.get("elements") or block["text"]
                simple.append({"block_type": block_type, field: {"elements": self._elements(content)}})
        flush_simple()
    def _append_table(self, document_id, rows):
        if not rows:
            return
        columns = max(len(row) for row in rows)
        normalized = [row + [""] * (columns - len(row)) for row in rows]
        created = self._append_children(document_id, document_id, [{"block_type": 31, "table": {"property": {"row_size": len(normalized), "column_size": columns}}}])
        table_id = created["children"][0]["block_id"]
        cells = self._children(document_id, table_id)
        if len(cells) != len(normalized) * columns:
            raise FeishuError("飞书表格单元格数量异常，已停止填充")
        for cell, text in zip(cells, (value for row in normalized for value in row)):
            self._append_children(document_id, cell["block_id"], [{"block_type": 2, "text": {"elements": self._elements(text)}}])
    def markdown(self, document_id):
        return self.call("GET", "/docs/v1/content?" + urlencode({"doc_token": document_id, "doc_type": "docx", "content_type": "markdown", "lang": "zh"}))["content"]
    def _multipart(self, path, fields, file_path):
        boundary = "----xFeishu" + uuid.uuid4().hex
        chunks = []
        for key, value in fields.items():
            chunks.extend([f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()])
        data = open(file_path, "rb").read(); name = os.path.basename(file_path)
        chunks.extend([f"--{boundary}\r\n".encode(), f'Content-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode(), data, b"\r\n", f"--{boundary}--\r\n".encode()])
        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": f"multipart/form-data; boundary={boundary}"}
        with urlopen(Request(self.base + path, b"".join(chunks), headers, method="POST"), timeout=60) as response: return json.loads(response.read().decode())
    def append_images(self, document_id, resources, media_state=None, checkpoint=None):
        media_state = media_state or {}
        for index, resource in enumerate(resources):
            state = media_state.get(str(index), {})
            if state.get("uploaded"):
                continue
            block_id = state.get("block_id")
            if not block_id:
                created = self.call("POST", f"/docx/v1/documents/{document_id}/blocks/{document_id}/children", {"children": [{"block_type": 27, "image": {}}], "index": -1})
                block_id = created["children"][0]["block_id"]
                state = {"block_id": block_id, "source_url": resource.get("url", "")}
                media_state[str(index)] = state
                if checkpoint:
                    checkpoint({"media_state": media_state})
            uploaded = self._multipart("/drive/v1/medias/upload_all", {"file_name": os.path.basename(resource["path"]), "parent_type": "docx_image", "parent_node": block_id, "size": os.path.getsize(resource["path"])}, resource["path"])
            self._check(uploaded); self.call("PATCH", f"/docx/v1/documents/{document_id}/blocks/{block_id}", {"replace_image": {"token": uploaded["data"]["file_token"]}})
            state["uploaded"] = True
            if checkpoint:
                checkpoint({"media_state": media_state})


def publish_article(article, markdown, config, target, client=None, existing_document=None, state=None, checkpoint=None):
    if not target.get("space_id"): raise FeishuError("目标缺少已验证的 space_id")
    client = client or FeishuClient(config["feishu"])
    collection = next((node for node in client.list_nodes(target["space_id"], target.get("parent_node_token")) if node.get("title") == config["feishu"]["collection_title"]), None)
    collection = collection or client.create_node(target["space_id"], config["feishu"]["collection_title"], target.get("parent_node_token"))
    state = state or {}
    document = existing_document
    if not document:
        matches = [node for node in client.list_nodes(target["space_id"], collection["node_token"]) if node.get("title") == article["title"]]
        if len(matches) > 1:
            raise FeishuError("发现多个同标题远端文档；为避免误写入，需先人工确认保留项")
        document = matches[0] if matches else client.create_node(target["space_id"], article["title"], collection["node_token"])
        if checkpoint:
            checkpoint({"status": "publishing", "wiki_node_id": document["node_token"], "document_id": document["obj_token"]})
    document_id = document["obj_token"]
    remote_before = _normalized_markdown(client.markdown(document_id))
    if not _remote_matches(article, remote_before):
        client.append_structure(document_id, article_to_blocks(article, include_resources=False))
        if checkpoint:
            checkpoint({"text_written": True})
    if article.get("content_mode") == "rich":
        client.append_images(document_id, article["resources"], state.get("media_state"), checkpoint)
    remote = _normalized_markdown(client.markdown(document_id))
    if not _remote_matches(article, remote): raise FeishuError("远端回读校验失败")
    wiki_base = config["feishu"].get("wiki_base_url", "").rstrip("/")
    wiki_url = f"{wiki_base}/wiki/{document['node_token']}" if wiki_base else None
    return {"status": "verified", "wiki_node_id": document["node_token"], "document_id": document_id, "wiki_url": wiki_url}
