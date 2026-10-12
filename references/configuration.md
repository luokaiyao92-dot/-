# 配置与授权

复制 `config.example.json` 为本机私有文件，例如 `config/local.json`；不要把它提交到版本库。

- `app_id_env` / `app_secret_env` 只保存环境变量**名称**。实际值应存放在系统钥匙串或当前 shell 环境。
- `wiki_base_url` 是租户域名，仅用于生成返回的 Wiki 链接；公开仓库中必须保留占位符，真实值只写入 `config/local.json`。
- `targets` 为 public/private 分别保存 `space_id`、可选 `parent_node_token` 与标签。首次真实写入前，用飞书 API 验证空间、父节点和应用权限。
- `collection_title` 默认是 `文章收藏`。程序会在指定父节点下查找或创建该目录；发布中断后以 records 中持久化的 `document_id` 恢复，不能仅依赖标题匹配。
- 需要的权限至少包括：`wiki:node:create`、`wiki:node:retrieve`、`wiki:space:read`、`docx:document`、`docs:document.content:read`；有媒体需求时另加 `docs:document.media:upload`。

应用不得变更既有空间或节点的共享权限。新文档继承目标父节点权限。
