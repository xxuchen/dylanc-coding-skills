# 实际 Agent 客户端验收（开发预览）

本文件用于 FR-124、FR-161～170 及真实业务验收。项目级安装，不覆盖全局安装，不修改正式业务系统。CI fixture 不能替代本流程。

## 1. 固定两个开发版本

手册：feat/speckit-ext-manual；测试端：feat/test-manual-handoff，基于 v0.4.0 的 0.4.1-dev 预览。两者均未正式发布。使用前检查 [PR #1](https://github.com/xxuchen/dylanc-coding-skills/pull/1) 和 [PR #2](https://github.com/xxuchen/dylanc-coding-skills/pull/2) 的实际回归结果。验收必须记录确切 Git SHA；禁止用 main 中的旧版测试 Skill 替代。

Windows PowerShell 7（在已获批准的独立验收项目根目录执行）：

```powershell
$Project = (Get-Location).Path
$Scratch = Join-Path ([System.IO.Path]::GetTempPath()) ("manual-accept-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $Scratch | Out-Null
git clone --single-branch --branch feat/speckit-ext-manual https://github.com/xxuchen/dylanc-coding-skills.git (Join-Path $Scratch manual)
if ($LASTEXITCODE -ne 0) { throw "manual clone failed" }
git clone --single-branch --branch feat/test-manual-handoff https://github.com/xxuchen/dylanc-coding-skills.git (Join-Path $Scratch test)
if ($LASTEXITCODE -ne 0) { throw "test clone failed" }
git -C (Join-Path $Scratch manual) rev-parse HEAD
git -C (Join-Path $Scratch test) rev-parse HEAD

# 根据当前客户端实际发现机制选择一次路径；Grok Terminal UI 也可用 .grok/skills。
$SkillRoot = Join-Path $Project '.agents/skills'
New-Item -ItemType Directory -Force -Path $SkillRoot | Out-Null
foreach ($name in @('speckit-ext-manual','speckit-ext-test')) {
    $dest = Join-Path $SkillRoot $name
    if (Test-Path $dest) { throw "Existing project Skill: $dest; use an isolated project" }
    $repo = if ($name -eq 'speckit-ext-manual') { 'manual' } else { 'test' }
    Copy-Item -Recurse -LiteralPath (Join-Path $Scratch "$repo/skills/$name") -Destination $dest
    Get-FileHash (Join-Path $dest 'SKILL.md') -Algorithm SHA256
}
```

上述是仓库文档声明的项目目录，必须在实际客户端中确认发现机制与版本。若同名全局 Skill 干扰发现，使用隔离客户端配置，避免删除或覆盖已有安装。记录实际客户端版本、操作系统、Skill 目录、两处 SHA 和发现截图。各客户端使用独立验收项目或经审核的干净副本，避免测试状态串扰。

## 2. 初始化和配置

在项目根目录打开实际客户端，先明确执行：

- Codex：`$speckit-ext-manual init`、`$speckit-ext-test init`、`$speckit-ext-test doctor`
- Antigravity / Grok Build：使用实际发现的 `/speckit-ext-manual init`、`/speckit-ext-test init`、`/speckit-ext-test doctor`；若未暴露斜杠命令，明确指示 Agent 使用相应已安装 Skill。

确认依赖、实际开发环境及工具可用。用真实批准的 Spec 目标替换以下示例。合并到项目本地 .specify/manual/config.json，保留其余配置：

```json
{
  "auto": true,
  "post_test_auto": true,
  "post_test_targets": {
    "023-order-export": ["023-order-export"]
  },
  "formats": ["md", "html", "docx", "pdf"]
}
```

PDF 需要已验证的引擎与字体，Word/PDF 需实际目标渲染器。配置所有必需依赖后再测试；不要在验收开始后更改配置以降低门禁。审查 Git ignore，确保内部证据、日志、私有原件、临时交付物不进入提交；不要忽略业务实现和批准规格。使用可安全重置的开发数据，禁止生产和真实外部业务副作用。

## 3. 实际执行场景（每个客户端均运行）

| ID | 操作 | 必须得到的结果 |
|---|---|---|
| C01 | 确认两个预览 Skill 实际加载，并执行 init/doctor | 记录加载路径、版本、环境与结果，无功能自动验收 |
| C02 | 完成第一版功能，显式执行 test，等待真实 PASS | 同一轮自动调用 manual；取得 READY_FOR_MANUAL、实际手册、审核回执、COMPLETED |
| C03 | 变更一个真实页面按钮、字段或操作规则，再显式测试 | 新手册只更新受影响章节，原无关章及人工保护块哈希不变；旧截图与证据正确失效 |
| C04 | 使用真实负例触发 FAIL/BLOCKED | 不自动生成手册，不改写测试结果，不进入 Git finish |
| C05 | 分别关闭自动开关、排除 Spec、使用无映射目标 | 禁用及完全排除时跳过；缺失映射或混合范围阻断 |
| C06 | 同一有效测试 run 再次申请 begin | COMPLETED 时 ALREADY_COMPLETED；中断状态不自动重放 |
| C07 | 使用新测试、改动实现或篡改交付物后重验 | 原绑定或交付审核阻断；不得复用过期 PASS |
| C08 | 按项目实际要求执行最终 Word/PDF/HTML 渲染审查 | 客户模板、图片、链接、页码、水印和隐私审核证据齐全 |
| C09 | 明确执行 Git finish（独立验收分支） | 先核对手册审核清单与实际待提交范围，按项目 Git/PR 政策完成；不得自动合并 |
| C10 | 项目级卸载、重新安装、升级及实际发现验证 | 仅移除本轮安装的两个目录，保留其他 Skill 与用户全局配置 |

C02/C03 必须由真实 Agent 执行，而非测试脚本预填文字或合成审核。真实 UI、业务数据和断言来自开发系统；不同角色按实际权限分别验收。测试 PASS 后不得再手工输入 manual 命令来冒充同一轮自动衔接。若客户端停止于测试报告，记 FR-124 BLOCKED 或 FAIL，并保留实际会话证据。

## 4. 记录和交接

每个场景记录：客户端、版本、操作系统、两处源码 SHA、项目代码 SHA、实际 Spec、运行时间、命令、实际状态、证据路径与 SHA、审核者和阻塞原因。检查 .specify/verification/runs/<run-id>/gate.json、.specify/manual/test-bindings/<run-id>.json、.specify/manual/post-test/<run-id>.json、.specify/manual/delivery-reviews/*/manifest.json 及 review.json；最终交付前调用 delivery_review.py --check。仅提交允许公开的脱敏证据摘要，不上传原始客户数据、凭据、Trace 或含敏感信息的截图。

项目级卸载前退出客户端，核对安装清单及目录，仅移除本轮自己安装的两个 Skill。保留业务源码和验收报告。使用工具支持的安装器、全局升级及卸载验证另见 acceptance-protocol.md AT-12；上述项目级复制测试不能证明所有安装器功能已验收。

本文件是可执行验收指引，未在实际 Codex、Antigravity、Grok Build 客户端运行。
