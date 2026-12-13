# 170项需求静态追溯审查（第一轮）

审查起点：48af29fbd33847c12f2e16922245daf7a4ba3113。当前追溯快照：645dbd6c0cb1d31b13fecf14e9a1233b201c7e02。

原始需求与矩阵 170/170 条原文和编号逐项一致。本轮对全部170项进行实现路径索引核对，读取 12 个重点源码/指令/测试/基线文件，并对照 PR 的 45 个变更文件。表中“已读”表示本轮直接读取该文件，“PR清单”仅表示实际文件路径存在或关联待核实；路径存在不证明功能正确。未完成全部源码逐项语义审查、真实客户端及业务验收，最终 PASS 仍为 0/170。

## 已定位的缺陷

| 编号 | 影响 | 已提交的修复与待执行回归 |
|---|---|---|
| AUD-01 | test-bind CLI 绑定前写日志导致非忽略目录中原测试Git快照失效 | 先绑定再写日志；test_cli_bind_does_not_write_log_before_exact_snapshot |
| AUD-02 | 导出期间源码或资产漂移可导致产物与验证不一致 | 冻结输入、复制资产哈希、结束前重验、失败清理；test_export_aborts_when_reviewed_source_changes_during_conversion |
| AUD-03 | 缺失章节仍进入证据读取可能异常退出 | 结构不合格时保留 BLOCKED；test_deleted_source_returns_blocked_not_exception |
| AUD-04 | 引用式 Markdown/原始 HTML/自动链接绕过内联引用检查 | 全格式导出前拒绝未规范化语法；test_alternate_markdown_links_block_all_formats |
| AUD-05 | 默认配置浅拷贝共享嵌套对象；交付路径与内部目录上级或registry冲突 | 配置深拷贝与路径检查；test_delivery_root_cannot_overlap_internal_or_registry |
| AUD-06 | 最终交付物审核后变化未在交给 Git finish 前重验 | delivery_review.py --check，接入独立Skill与Hook；test_real_native_report_and_strict_gate 补充篡改断言 |

以上修复均已提交；新测试未取得执行结论，不计 PASS。

## 逐项追溯

| 编号 | 当前实现类型 | 关联文件/明确测试 | 结论 |
|---|---|---|---|
| FR-001 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_init_idempotent` | 待专项行为验证 |
| FR-002 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-003 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-004 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-005 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-006 | 代码待行为审查 | `scripts/import_manual.py`（PR清单）、`scripts/manual.py`（已读）、`scripts/manual_assets.py`（PR清单） | 待专项行为验证 |
| FR-007 | 代码待行为审查 | `scripts/delivery_templates.py`（PR清单） | 待专项行为验证 |
| FR-008 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-009 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-010 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-011 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-012 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-013 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-014 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-015 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-016 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-017 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-018 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-019 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-020 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-021 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-022 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-023 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-024 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-025 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-026 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-027 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-028 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-029 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-030 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-031 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-032 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-033 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-034 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-035 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_update_preserves_other_chapter` | 待专项行为验证 |
| FR-036 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_add_select_and_duplicate_rejected` | 待专项行为验证 |
| FR-037 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_update_preserves_other_chapter` | 待专项行为验证 |
| FR-038 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_removal_requires_approval` | 待专项行为验证 |
| FR-039 | 代码待行为审查 | `scripts/maintenance.py`（PR清单） | 待专项行为验证 |
| FR-040 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-041 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-042 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-043 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-044 | Agent 待实测 | `scripts/capture.py`（PR清单）、`references/workflow.md`（已读） | 待专项行为验证 |
| FR-045 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-046 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_update_preserves_other_chapter` | 待专项行为验证 |
| FR-047 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-048 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-049 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-050 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-051 | Agent 待实测 | `references/workflow.md`（已读）、`scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-052 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-053 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-054 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-055 | 代码待行为审查 | `scripts/capture.py`（PR清单）、`tests/browser_fixture.py`（PR清单） | 待专项行为验证 |
| FR-056 | 代码待行为审查 | `scripts/capture.py`（PR清单）、`tests/browser_fixture.py`（PR清单） | 待专项行为验证 |
| FR-057 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-058 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-059 | 代码待行为审查 | `scripts/annotate.py`（PR清单） | 待专项行为验证 |
| FR-060 | 代码待行为审查 | `scripts/annotate.py`（PR清单） | 待专项行为验证 |
| FR-061 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-062 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-063 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-064 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-065 | Agent 待实测 | `scripts/test_evidence.py`（已读） | 修复回归待验：AUD-01 |
| FR-066 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_orphan_asset_quarantine` | 待专项行为验证 |
| FR-067 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-068 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-069 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-070 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-071 | Agent 待实测 | `scripts/capture.py`（PR清单）、`references/workflow.md`（已读） | 待专项行为验证 |
| FR-072 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-073 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-074 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-075 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-076 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-077 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-078 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-079 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-03/04 |
| FR-080 | 代码待行为审查 | `scripts/delivery_review.py`（已读）、`scripts/render_checks.py`（PR清单） | 修复回归待验：AUD-02/04/06 |
| FR-081 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-04/06 |
| FR-082 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-083 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-084 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_quality_report_is_internal` | 修复回归待验：AUD-03 |
| FR-085 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-03 |
| FR-086 | 代码待行为审查 | `scripts/capture.py`（PR清单）、`scripts/native_capture.py`（PR清单）、`scripts/operation_review.py`（PR清单） | 修复回归待验：AUD-01/02/06 |
| FR-087 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-06 |
| FR-088 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-089 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-090 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-091 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_add_select_and_duplicate_rejected` | 待专项行为验证 |
| FR-092 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-093 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-094 | 代码待行为审查 | `scripts/manual.py`（已读）、`scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-095 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-096 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-097 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-01/02 |
| FR-098 | 代码待行为审查 | `scripts/maintenance.py`（PR清单）、`scripts/manual_assets.py`（PR清单） | 待专项行为验证 |
| FR-099 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-100 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-101 | 代码待行为审查 | `scripts/quality.py`（已读） | 待专项行为验证 |
| FR-102 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-103 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02/04 |
| FR-104 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02 |
| FR-105 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02 |
| FR-106 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02 |
| FR-107 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02 |
| FR-108 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-109 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-110 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-111 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-112 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-113 | 代码待行为审查 | `scripts/layout.py`（PR清单） | 待专项行为验证 |
| FR-114 | 代码待行为审查 | `scripts/delivery_review.py`（已读）、`scripts/layout.py`（PR清单） | 待专项行为验证 |
| FR-115 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-116 | 代码待行为审查 | `scripts/layout.py`（PR清单） | 待专项行为验证 |
| FR-117 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-118 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-119 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02/06 |
| FR-120 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-05 |
| FR-121 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-122 | 代码待行为审查 | `extensions/manual/commands/deliver.md`（已读）、`extensions/manual/extension.yml`（PR清单） | 待专项行为验证 |
| FR-123 | 代码待行为审查 | `extensions/manual/extension.yml`（PR清单）、`extensions/manual/commands/deliver.md`（已读） | 待专项行为验证 |
| FR-124 | Agent 待实测 | `extensions/manual/commands/deliver.md`（已读） | 修复回归待验：AUD-01/06 |
| FR-125 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-126 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-127 | 代码待行为审查 | `scripts/test_evidence.py`（已读） | 修复回归待验：AUD-01 |
| FR-128 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-129 | Agent 待实测 | `extensions/manual/commands/deliver.md`（已读） | 修复回归待验：AUD-06 |
| FR-130 | Agent 待实测 | `references/workflow.md`（已读）、`extensions/manual/commands/deliver.md`（已读） | 修复回归待验：AUD-06 |
| FR-131 | 代码待行为审查 | `.github/workflows/manual-skill.yml`（PR清单）、`references/workflow.md`（已读） | 待专项行为验证 |
| FR-132 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-01/04/06 |
| FR-133 | 代码待行为审查 | `extensions/manual/commands/deliver.md`（已读） | 待专项行为验证 |
| FR-134 | 代码待行为审查 | `extensions/manual/commands/deliver.md`（已读） | 待专项行为验证 |
| FR-135 | 代码待行为审查 | `SKILL.md`（已读）、`scripts/manual.py`（已读） | 待专项行为验证 |
| FR-136 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-137 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-138 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-139 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-140 | 代码待行为审查 | `SKILL.md`（已读）、`scripts/manual.py`（已读） | 修复回归待验：AUD-03/04 |
| FR-141 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02/06 |
| FR-142 | 代码待行为审查 | `scripts/import_manual.py`（PR清单）、`scripts/manual.py`（已读） | 待专项行为验证 |
| FR-143 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-144 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-145 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-146 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-05 |
| FR-147 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-05 |
| FR-148 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-149 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-150 | 代码待行为审查 | `scripts/capture.py`（PR清单）、`scripts/manual.py`（已读） | 待专项行为验证 |
| FR-151 | Agent 待实测 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-152 | 代码待行为审查 | `scripts/capture.py`（PR清单） | 待专项行为验证 |
| FR-153 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-154 | 代码待行为审查 | `scripts/manual.py`（已读） | 待专项行为验证 |
| FR-155 | 代码待行为审查 | `scripts/workflow_run.py`（PR清单）、`references/workflow.md`（已读） | 待专项行为验证 |
| FR-156 | 代码待行为审查 | `scripts/manual.py`（已读）；`test_repeat_update_is_noop` | 待专项行为验证 |
| FR-157 | 代码待行为审查 | `scripts/runlog.py`（PR清单）、`scripts/workflow_run.py`（PR清单）、`references/workflow.md`（已读） | 修复回归待验：AUD-01 |
| FR-158 | 代码待行为审查 | `scripts/manual.py`（已读） | 修复回归待验：AUD-02 |
| FR-159 | Agent 待实测 | `references/workflow.md`（已读） | 待专项行为验证 |
| FR-160 | Agent 待实测 | `SKILL.md`（已读） | 待专项行为验证 |
| FR-161 | Agent 待实测 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-162 | Agent 待实测 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-163 | Agent 待实测 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-164 | 平台缺项 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-165 | Agent 待实测 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-166 | Agent 待实测 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-167 | Agent 待实测 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-168 | 代码待行为审查 | `README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-169 | Agent 待实测 | `SKILL.md`（已读）、`README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |
| FR-170 | Agent 待实测 | `scripts/manual.py`（已读）、`README.md`（PR清单）、`tutorial.md`（PR清单）、`.github/workflows/manual-skill.yml`（PR清单） | 待专项行为验证 |

## 后续验收边界

- 继续完整行为及异常路径审查，尤其76项Agent实际运行。
- 最新代码取得全量CI，旧批次结果仅适用于原提交。
- 真实Web多角色首次生成、增量更新、客户模板渲染、独立非Web业务、三个Agent实际安装调用卸载以及Spec Kit Hook/Git finish串联。
- CI fixture 和合成审核记录只验证机制，不是客户验收。

## 本轮直接读取文件的blob SHA

- `skills/speckit-ext-manual/references/acceptance-matrix.md`：`c3c577049c1281ce3330674e2a1218787b2baf86`
- `skills/speckit-ext-manual/references/requirements.md`：`beae3258462b93d0b150eae9e5106769a955c030`
- `skills/speckit-ext-manual/scripts/manual.py`：`a86cc7bbc6eb3e17daabac074d43d70c2063a5bb`
- `skills/speckit-ext-manual/scripts/test_evidence.py`：`2404d0387e596f6aea65a2b9682159942d43855c`
- `skills/speckit-ext-manual/scripts/delivery_review.py`：`f231ba17423a726d02135c70035043e2b6fecb85`
- `skills/speckit-ext-manual/scripts/quality.py`：`5c4466d1e723a2a1f05bbcc6da05468b9910d10b`
- `skills/speckit-ext-manual/SKILL.md`：`3d3ac8fafd1fa80c64f544caba4ff5e2cdf8aa5c`
- `skills/speckit-ext-manual/references/workflow.md`：`3c1d5222edcfdeac29c2497f5f7f53cb0c4ea130`
- `skills/speckit-ext-manual/tests/test_manual.py`：`73b38f1e7cd6e28dfb1d1c58257a605925b57392`
- `skills/speckit-ext-manual/tests/test_test_evidence.py`：`de7538f0a939eeac69cca2431cb0650a25f73293`
- `skills/speckit-ext-manual/tests/test_native_capture.py`：`d6bfd1272ac5b75a0faecb3a93628910162eb32c`
- `extensions/manual/commands/deliver.md`：`53b3e839bda26b98a582c419b512fb6a5c7dbb7d`
