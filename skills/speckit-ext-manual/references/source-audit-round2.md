# 行为与异常路径审查（第二轮）

审查起点：303b26c0bfe169714342ef525481ab0995611acd。保持功能冻结及原170项需求。重点审查 test_evidence.py、operation_review.py、capture.py、export_batch.py、delivery_review.py、manual.py、workflow_run.py、maintenance.py、import_manual.py、模板配置、Skill/Extension 指令、上游 test v0.4.0 / git-finish v0.1.1 及对应回归用例。此轮为高风险行为深审，不代表170项语义审查完结。

| 缺陷 | 关联需求 | 已提交修复 | 回归 |
|---|---|---|---|
| AUD-07 | FR-086、097、127、132 | 同目标后续冻结测试使旧 PASS 失效；绑定有效配置哈希 | test_newer_same_target_frozen_run_invalidates_old_pass、test_effective_policy_change_invalidates_binding |
| AUD-08 | FR-119、141、155、157 | 多格式断点保留各格式清单及哈希；恢复时复核格式、输出、范围和清单 | test_export_batch_resume_and_output_drift |
| AUD-09 | FR-095、096、115、132、141 | 交付清单绑定章节元数据和客户修订记录，转换期间冻结修订数据；改变版本也必须重审 | test_real_native_report_and_strict_gate 增加版本漂移断言 |
| AUD-10 | FR-055、071、074、085、086 | 操作断言必须发生于最后一个操作动作之后；快照无效或变更时截图运行标为 BLOCKED | browser_fixture.py 增加前置断言拒绝；实际新回归待验 |
| AUD-11 | FR-066、101、158 | 未注册章节可能持有图片引用；阻断资产隔离直到解决注册状态 | test_unregistered_chapter_blocks_asset_pruning |

文档同步：补齐 strict operation_review 的 BLOCKED 示例，修正 README 中已过时的非Web验证、历史附件恢复、图片校验和范围管理说明。新增 acceptance-protocol.md，为170项需求提供12类真实验收场景及证据要求。

## 集成真实缺项

FR-124 要求开发和测试完成后自动执行。现有 after_implement Hook 在测试之前可能触发；上游测试 Skill v0.4.0 明确只允许显式调用，当前没有测试完成回调。显式测试后调用手册可行，但不能据此确认自动回调已实现。将 FR-124 调整为部分覆盖，保留原始需求。未修改上游 test 或 git-finish。待确认兼容的自动衔接方案或经用户明确批准调整需求。不得用隐式调用测试、旧 PASS 或取消门禁替代。

## 验证状态

审查期间核实旧批次 49134095180 12/15 通过（包括 PDF 实际转换和 macOS 浏览器），其余 macOS 任务排队。第一轮修复回归 49138532931 尚排队。此轮新增测试尚无结果。真实业务环境、客户模板、实际三客户端和 Spec Kit 安装未获得验证资源。全部最终验收仍为0/170，不合并、不发布。

## 兼容边界

预览版旧 test binding 和 delivery manifest 不包含新增哈希字段时将阻断；使用当前证据重新绑定/导出，保留原始历史记录。该变更是严格校验修复，不应迁移旧记录以绕过检查。
