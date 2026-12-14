# speckit-ext-test v0.5.0 阶段0交付包

**整体阶段状态：PARTIAL / BLOCKED。**

本阶段已取得固定源码历史 CI 基线（63项自测，6个CI任务成功，7种实际fixture场景在两平台符合预期），完成详细技术设计、评测协议、116项FR机器可读追踪及评测聚合原型。未更改GitHub仓库，也未重新执行原版CI。真实Agent基线、独立隐藏集和真实Token采集仍待落实，所有v0.5.0 FR验收均NOT_RUN。

| 文件 | 用途 |
|---|---|
| 00_功能需求与验收基线.md | 原冻结需求，无改动 |
| 01_详细技术设计.md | 架构、数据契约、失效、同步、运行、接口和开发任务 |
| 02_原版能力审计.md | 实际GitHub源码及历史CI证据、63项自测清单 |
| 03_评测方案.md | 配对对照、独立真值、用量、漏检和消融协议 |
| 04_FR逐项追踪.json | 116条需求映射至开发任务，状态均NOT_RUN |
| score.py / test_score.py | 独立评测结果汇总原型及14个自测 |
| sample_results.json / sample_summary.json | 纯合成格式演示，不是实测 |
| scorer_selftest.log | 本次实际执行的聚合原型14项自测日志 |
| SHA256SUMS.txt | 包内文件完整性清单 |

PowerShell 7 / Python 3.10+，在解压目录执行：

```powershell
python -m unittest -v test_score
python score.py sample_results.json
```

输出的 `assessment=SYNTHETIC_ONLY` 说明示例不能作为产品效果证据；脚本永远不自动授权发布。正式计量需要真实宿主原始用量、隔离评测环境和独立真值。实际数据格式与评测规则见03文档。当前网络限制使本地Git clone失败；可复现旧版CI的命令见02文档。

开发前：冻结真实评测项目/模型/用量方式与隐藏样本；保留旧版独立 checkout 及证据；建立实际Agent基线；再按详细设计T01起进行阶段1开发。暂不修改main或正式发布。
