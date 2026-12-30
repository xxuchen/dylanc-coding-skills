# speckit-ext-test

**v0.5.0-dev+conservative.2 · 手动验收业务功能，输出测试报告和问题清单。**

根据已确认的需求和代码变更，审查并补充测试用例，检查边界、异常、权限及关联功能。Web 项目用 Playwright 实际操作浏览器，按需核对接口和数据库记录。

增量验收会汇总改动和关联测试，可复用同一目标的测试设计草稿。配置业务数据核对后，接口返回成功但回读或落库值不符也会报错。每轮重新执行测试。

**你确认缺陷后，手动启动 Spec Kit Bug 修复流程。** 测试 Skill 不改业务代码或已确认的规格，不自动提交、合并或部署。

## 怎么用

本版保留 Codex、Antigravity 和 Grok Build。Claude Code 调用返回 `BLOCKED`，不启动验收。宿主识别与选用的模型无关。

在开发或测试环境中使用，需要 Git 和 Python 3.10+。禁止操作生产环境或触发真实扣费、发货。

```powershell
npx skills add https://github.com/xxuchen/dylanc-coding-skills/tree/master --skill speckit-ext-test -g -a codex antigravity
```

在终端安装后，打开目标项目，在 Agent 对话中按需输入命令。

| 什么时候用 | Codex 命令示例 | 做什么 |
| --- | --- | --- |
| 首次使用 | `$speckit-ext-test init` | 盘点工具，按授权准备依赖和配置 |
| 检查环境 | `$speckit-ext-test doctor` | 只读检查，返回 `READY` 或 `BLOCKED`，不启动服务 |
| 功能开发完成 | `$speckit-ext-test 订单导出` | 按功能名或模块名验收并回归 |
| 指定需求 | `$speckit-ext-test spec=023-order-export` | 按 Spec ID 核对验收条件 |
| Bug 修复后 | `$speckit-ext-test bug=excel-export-garbled` | 复测原问题和关联场景，不启动修复 |
| 发布前 | `$speckit-ext-test all` | 全量回归，说明未覆盖范围 |
| 测试资产过期 | `$speckit-ext-test maintain` | 检查索引和用例，执行回归并报告维护结果 |

把示例名称和标识换成项目中的实际值。Antigravity 和 Grok Build 支持斜杠命令时可用 `/speckit-ext-test 订单导出`。不带参数只显示用法。

## 看结果，决定下一步

| 结果 | 含义与处理 |
| --- | --- |
| `PASS` | 本次代码快照在验收范围内达标，不代表上线授权 |
| `FAIL` | 测试失败或质量指标未达标。核对问题清单，区分业务缺陷与测试脚本问题 |
| `BLOCKED` | 缺少明确的验收依据、可用环境、必要证据或独立审核。补齐后重测 |

报告保存在 `.specify/verification/runs/<run-id>/`。查看 `report.generated.md` 了解操作、预期、实际结果和证据，最终判定以 `gate.json` 为准。

[环境准备](references/setup.md) · [验收标准](references/quality-gates.md) · [报告模板](references/report-template.md) · [MIT 许可](LICENSE)

生成客户手册需单独调用 [speckit-ext-manual](../speckit-ext-manual/README.md "This skill never invokes manual generation automatically.")。
