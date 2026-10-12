# scripts/
> L2 | 父级: ../CLAUDE.md

成员清单
main.py: 单篇归档命令入口，协调提取、Markdown、原子发布检查点与受控发布。
extract.py: 只读 HTML 正文提取器，提取章节、列表、代码与表格中间块，对登录墙与空正文安全失败。
media.py: 富媒体资源下载、SHA-256 去重与严格完整性校验；不处理未支持媒体类型。
convert.py: 将完整正文确定性转换为同一中间块驱动的 Markdown 与飞书原生块。
publish.py: 飞书外部写入边界，创建或恢复 Docx、以原生标题/正文/列表/代码/表格块发布、回读防重写，并以可恢复的图片三步流程发布资源。
utils.py: URL 规范化、内容身份、文件命名与原子 JSON 记录工具。

[PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md
