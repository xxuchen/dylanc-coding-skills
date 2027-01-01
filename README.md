# DylanC Coding Skills

**澄清需求、提取业务规则、验收业务功能、编写客户手册、合并本地分支。** 五个 Skill 可单独安装。

emap 可独立使用，也可配合 Spec Kit。业务规则库面向 Codex 和 Codex 中的 Spec Kit。测试、手册和 Git 收尾支持 Codex、Antigravity 和 Grok Build，已停止支持 Claude Code。

## 什么时候用

| 场景 | 在 Codex 对话中输入 | 执行结果 |
| --- | --- | --- |
| 开发前澄清需求 | $emap 订单防重复提交 | 用实例明确规则、验收结果和待确认问题 |
| 首次提取或同步业务规则 | $speckit-ext-rules | 根据当前实现建库或增量更新，接入项目指引 |
| 日常开发、编写规格 | 直接描述需求或使用 $speckit-specify | 已接入的 Codex 项目按需检索相关编号，核对当前实现 |
| 项目首次测试 | `$speckit-ext-test init` | 检查工具，准备项目测试配置 |
| 功能开发完成 | `$speckit-ext-test 订单导出` | 测试当前功能和受影响的功能，输出报告和问题清单 |
| Bug 修复完成 | `$speckit-ext-test bug=excel-export-garbled` | 复测原问题，检查相关功能是否受影响 |
| 发布前回归 | `$speckit-ext-test all` | 在可识别的范围内执行全量回归，列出未覆盖项 |
| 交付或更新手册 | `$speckit-ext-manual module=订单管理` | 按实际功能生成或更新手册，默认保存到 `docs/manuals/` |
| 验证后合并 | `$speckit-ext-git-finish verify` | 核对本次变更，完成必要的构建、测试和验证后合并 |
| 直接合并 | `$speckit-ext-git-finish` | **跳过业务和代码验证**，提交全部已跟踪改动和未被忽略的新文件后合并 |

功能名、模块名和 Bug 标识按项目替换。Antigravity 和 Grok Build 支持斜杠命令时，将 `$` 换成 `/`。

## 使用边界

- **[emap](tutorial.md#11-emap)** 默认在对话中梳理本次要做的功能。可只读参考已有业务规则，明确要求后才更新目标规格的验收场景。单个 [SKILL.md](skills/emap/SKILL.md) 即可使用。
- **[业务规则](tutorial.md#10-speckit-ext-rules)** 通过当前代码、SQL 和生效配置定位现状。历史基线和原则仅用于比对。每个项目首次运行后，Codex 按项目指引只读查阅相关规则。需 Python 3.10+。
- **[测试](skills/speckit-ext-test/README.md)** 可补充用例，用真实浏览器验证 Web 功能，按需核对 API 和数据库。测试不改业务代码。你确认缺陷后，手动启动 Spec Kit Bug 修复流程。
- **[手册](skills/speckit-ext-manual/README.md)** 只写当前可用的功能。需要时单独调用，不自动对外发布。
- **[Git](skills/speckit-ext-git-finish/SKILL.md)** 只在本地将临时分支合回原父分支，成功后安全清理临时分支。不自动推送、创建 PR 或部署。

## 安装

以下命令从默认分支 `main` 按通配符将全部 Skill 全局安装到 Codex 和 Antigravity。规则库的默认关联面向 Codex。需要 Node.js 和 npm。

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill '*' -g -a codex antigravity
```

只给 Codex 安装 emap 可执行

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill emap -g -a codex
```

只给 Codex 安装业务规则库可执行

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-rules -g -a codex
```

只装测试工具时，将 `'*'` 换成 `speckit-ext-test`。其他安装方式见[使用教程](tutorial.md)。

[MIT 许可](LICENSE) · Git 合并功能改编自 Jesse Vincent 的 [Superpowers](https://github.com/obra/superpowers/tree/main/skills/finishing-a-development-branch)。
