# x-feishu-archive - 链接正文到飞书 Wiki 的确定性归档器

Python 标准库 + 飞书 REST API；正文语义提取、Markdown 与原生飞书块转换、记录恢复与远端校验均不依赖模型。

<directory>
scripts/ - 命令入口、提取、转换、发布与校验（职责单一的模块）
references/ - 配置与授权边界
tests/ - 本地 Mock 与纯函数验收
docs/ - 维护交接与发布验收约束
</directory>

<config>
config.example.json - 非敏感的目标与环境变量名示例
CHANGELOG.md - 已发布版本、变更摘要与可回退标签
</config>
