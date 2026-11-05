# x-feishu-archive

将用户授权访问的网页正文确定性归档到指定飞书 Wiki。正常链路不调用模型：提取 HTML、识别正文结构、生成 Markdown、创建飞书原生文档块、上传图片并回读校验。

> 当前状态：原型开发中。Mock 测试通过，但尚未完成一次结构化表格和图片的真实端到端发布验收；请先在非生产内容上验证。

## 能力边界

- 每次归档默认保留可识别的完整章节层级、段落、列表、引用、代码块、表格（含单元格）、加粗与链接；文章标题写入 Wiki 文档标题，正文标题、正文和表格一律使用飞书原生块格式，无需重复说明。
- 纯文本页面走最短链路；存在内容图片时才下载并上传图片。
- 不总结、翻译、改写正文；不绕过登录、验证码、付费墙或访问限制。
- 公开、私密只是目标路由标签；脚本不会调整 Wiki 或文档的共享权限。

## 前置条件

1. 在飞书开放平台创建并发布自建应用，将应用授予目标 Wiki 的编辑权限。
2. 开通并发布所需的应用身份权限：`wiki:node:create`、`wiki:node:retrieve`、`wiki:space:read`、`docx:document`、`docs:document.content:read`；图片另需 `docs:document.media:upload`。
3. 将 `App ID` 与 `App Secret` 存入 macOS 钥匙串，服务名分别为 `x-feishu-archive-app-id` 与 `x-feishu-archive-app-secret`。不要将任何凭据放入配置或 Git。

## 配置与运行

```bash
cp config.example.json config/local.json
python3 scripts/main.py 'https://example.com/article' --config config/local.json --target private
python3 scripts/main.py 'https://example.com/article' --config config/local.json --target private --publish
```

省略 `--publish` 时只生成本地 Markdown；带 `--publish` 是外部写入，必须得到用户明确授权。

详见 [配置说明](references/configuration.md) 与 [交接 Prompt](docs/HANDOFF_PROMPT.md)。

## 验证

```bash
PYTHONPYCACHEPREFIX=/private/tmp/x-feishu-pycache python3 tests/test_core.py
PYTHONPYCACHEPREFIX=/private/tmp/x-feishu-pycache python3 -m py_compile scripts/*.py
```

## 许可证

本项目采用 [MIT License](LICENSE)。
