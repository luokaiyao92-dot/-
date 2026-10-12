# x-feishu-archive：完整交接 Prompt

将以下内容直接交给后续 Codex。它描述的是当前真实状态，不得把未经过真实飞书验收的能力说成已验证。

```text
你正在维护 Codex Skill：x-feishu-archive。

目标
将用户明确授权访问的任意网页链接归档到用户选择的飞书 Wiki。工作流必须以确定性脚本为核心：读取网页 → 提取结构化正文 → 分类纯文本/富媒体 → 生成本地 Markdown → 创建飞书 Wiki Docx → 用飞书原生标题、正文、列表、代码、表格和图片块发布 → 回读验证 → 保存可恢复的归档记录。

不可违反的约束
1. 不使用模型阅读、改写、总结、翻译正文；正常 CLI 归档的模型 Token 消耗应为 0。
2. 不绕过登录、验证码、付费墙、robots 或其他访问控制。正文不足或不完整时，停止发布。
3. 每次发布前向用户询问目标：public（公开 Wiki）或 private（私密 Wiki）；“公开/私密”只是目标路由名，绝不修改共享权限。
4. `--publish` 是外部写入，必须获得用户对本次写入的明确确认。不得覆盖、删除或修改无关 Wiki 文档。
5. 同一规范化 URL 只能产生一份已验证归档。发布过程必须在远端文档创建后立即原子保存 `wiki_node_id` 与 `document_id`；任何重试都先恢复该文档，不得盲目新建。
6. 远端回读必须验证来源 URL、正文、标题层级、表格维度/单元格、代码和资源。缺少 `docs:document.content:read` 时必须明确报权限错误，不能标记成功。
7. 不输出 App Secret、tenant_access_token、完整原文、完整 HTML 或完整 API 响应。

当前目录与职责
- `scripts/extract.py`：标准库 HTML 解析。输出 `text` 和可识别的 `blocks`（heading/text/bullet/ordered/quote/code/table）。网页不具备可识别语义时保留文本兜底，但不得声称章节或表格已保真。
- `scripts/convert.py`：从同一中间结构生成 Markdown 和飞书原生块输入；禁止两套正文转换逻辑漂移。
- `scripts/media.py`：仅在 content_mode=rich 时下载内容图片，限制大小、校验内容类型、SHA-256 去重。视频、音频和 iframe 仍应严格失败或明确标记为不支持。
- `scripts/publish.py`：唯一飞书外部写入边界。普通内容必须使用 Docx 原生块；表格先创建 `block_type=31`，再按行优先填写 TableCell 子块；图片走块创建、媒体上传、replace_image 三阶段并持久化检查点。
- `scripts/main.py`：维护 records 的状态机，目标选择与发布授权由调用方负责。

现状与必须优先解决的问题
1. 本地 Mock 测试已覆盖 URL 规范化、Markdown、结构块、媒体路由与“创建文档后中断”的检查点；尚未完成真实飞书表格/图片端到端验收。
2. 历史版本在缺少 `docs:document.content:read` 时发生过重复创建。不要自动删除历史重复文档；先只读核验，并获得用户明确的删除授权和所需 API 权限后才清理。
3. 当前网页提取器仅能保留标准 HTML 语义。复杂 CSS 布局、脚本渲染内容、嵌套列表、合并单元格与非图片媒体应在发布前明确报告限制，不得静默扁平化。
4. 技术债：为实现真正稳定的富媒体恢复，需要在真实 API 验证“图片块创建—上传—替换”返回结构、分页获取表格单元格、限流退避和远端图片对应关系。

飞书安全配置
- App ID / Secret 仅读取 macOS Keychain：`x-feishu-archive-app-id`、`x-feishu-archive-app-secret`。
- 配置文件只保存环境变量名、space_id、父节点 token 和目标标签；`config/local.json` 必须被 Git 忽略。
- 最小权限：`wiki:node:create`、`wiki:node:retrieve`、`wiki:space:read`、`docx:document`、`docs:document.content:read`；含图片时 `docs:document.media:upload`。

验收顺序
1. 运行本地 Mock 测试与语法检查。
2. 使用用户授权的纯文本网页，以 private 或 public 目标进行一次真实发布；回读验证标题和正文后重复运行，确认不新增文档。
3. 使用用户授权的含标题、代码、表格、图片的网页；验证飞书原生块和图片数量/对应关系。
4. 在文档创建、正文写入、单张图片上传三个阶段分别模拟中断；每次重试确认继续同一 document_id。
5. 所有校验通过前，不得把 Skill 标注为“正式可用”。

交付时必须报告
- 哪些 API 在真实环境验证过，哪些仅经 Mock 验证；
- 本地 Markdown 路径、Wiki URL、目标标签与最终状态；
- Token 消耗：正常 CLI 0%，经 Codex 对话发起约 1–3%，仅异常诊断才可能更高；
- 外部费用或平台限制，以及任何未解决的数据完整性问题。
```
