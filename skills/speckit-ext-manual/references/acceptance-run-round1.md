# 实际运行验收记录（第一轮）

本轮冻结新增功能，仅补充验收用例与实际执行指引。未改变170项需求或最终验收状态。

## 已取得的实际 CI 证据

| 运行 | 实际结果 | 边界 |
|---|---|---|
| 49134095180 | 15/15 PASS | 历史提交，包含三平台 helper/browser/document、Windows/Linux上游联合及Ubuntu PDF实际转换 |
| 49138532931 | 11/15 PASS，4项macOS排队，0失败 | 第一轮审查修复提交 |
| 49141059323 | 15项排队 | 第二轮审查修复提交 |
| 49141670284 | 15项排队 | FR-124改造阶段 |
| 49142188603 | 排队 | 新增完整生命周期和联合交付验收源码 |
| 49142264191 | 排队 | 新增客户端验收指引后的提交 |

上述是本轮最后一次读取 Actions 的结果；各结果只适用于各自提交。禁止将历史通过替代最新代码验证。

## 新增可运行验收用例

- tests/integration_test_evidence.py：在真实上游 HTTP/SQLite/Chromium fixture gate PASS 后取得唯一 claim，生成章节、绑定实际浏览器测试结果、导出 Markdown、验证审核回执、完成 claim，再次调用得到 ALREADY_COMPLETED；保留 FAIL/BLOCKED 和截图篡改检查。审查记录为明确标记的合成 fixture，不证明 Agent 自动执行。
- tests/lifecycle_fixture.py：真实 localhost HTTP、SQLite、Chromium；初次生成客户与管理员章节；实际新增必填字段和变更按钮；检查源码快照漂移、重新捕获、仅更新客户章节、原管理员章节与人工保护内容、历史截图及旧交付证据保护；真实数据库值和角色访问拒绝。三平台浏览器 CI 已配置，尚未取得执行结果。
- tests/browser_fixture.py：补充合法后置断言恢复机械门禁的正向回归。
- [client-acceptance.md](client-acceptance.md)：Windows PowerShell 7 隔离项目安装两开发分支及实际客户端 C01–C10 验收步骤。

## 本轮实际环境检查

Linux 容器：Python 3.13.5、Git 2.47.3、Playwright 1.57.0、Pillow 12.3.0、python-docx 1.2.0、pypdf 5.9.0、Pandoc 3.1.11.1、XeLaTeX、LibreOffice 25.2.3.2 均检测到。默认 Playwright Chromium 浏览器二进制缺失，显式指定系统 /usr/bin/chromium 的独立页面断言烟测实际 PASS；该烟测不等于 Skill 的 capture.py 运行通过。直接 git ls-remote 因 github.com DNS 不可解析而失败，无法在本容器检出最新源码；通过 GitHub 连接器完成源文件检查及验收代码提交。

## 实际客户端与项目阻塞

当前环境未发现 Codex、Antigravity、Grok Build 可执行程序；无法操作用户本地真实客户端或开发项目，未取得批准的客户模板或实际业务系统验收数据。因此真实三客户端、真实项目端到端生成、实际客户模板渲染、独立真实审核及全部170项逐项最终验收仍待执行。FR-124 保留 Agent 路径待实测，FR-164 保留部分覆盖。未合并、未发布。最终验收 0/170。
