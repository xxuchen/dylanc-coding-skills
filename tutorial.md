# DylanC Coding Skills 安装与使用教程

版本：speckit-ext-test v0.4.1-dev / speckit-ext-git-finish v0.1.1 / speckit-ext-manual v0.1.0-dev / speckit-ext-show v1.0.0  
更新日期：2026-12-14  
仓库：https://github.com/xxuchen/dylanc-coding-skills

## 1. 功能介绍与环境准备

| Skill | 用途 |
| --- | --- |
| speckit-ext-test | 基于已确认 Spec 的真实功能测试、回归测试和质量验收 |
| speckit-ext-git-finish | 本地 Git 提交、合并前后验证、合并及临时分支清理 |
| speckit-ext-show | 查询 Spec Kit 需求和有实际修复记录的 Bug，生成离线 HTML 清单 |

两个 Skill 独立维护、按需安装，不修改 Spec Kit 官方命令，不需要安装仓库根目录的 CI 工程。推荐先测试验收，再进行 Git 收尾。

安装命令在 PowerShell 7 或 Bash 中执行；Skill 调用命令在 Coding Agent 对话框中输入。安装器为 Vercel Skills CLI，要求 Node.js 22.20 或更高版本；测试 Skill 的证据脚本要求 Git 和 Python 3.10+。应用本身还需相应运行环境及测试组件。

```powershell
node -v
npm -v
git --version
python --version
```

查看仓库中可安装的 Skill：

```powershell
npx skills add xxuchen/dylanc-coding-skills --list
```

## 2. 四种安装方式

以下命令安装至 Codex 和 Antigravity，Grok Build Agents Window 可发现共享目录。Grok Build Terminal UI 建议按第 3 节单独确认安装位置。安装时审查提示及目标路径。

### 2.1 全局安装所有 Skill

适合个人电脑的所有项目；通配符表示仓库中所有可发现的 Skill。

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill '*' -g -a codex antigravity
```

### 2.2 全局安装单个 Skill

根据需求任选一条：

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-test -g -a codex antigravity
```

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-git-finish -g -a codex antigravity
```

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-show -g -a codex antigravity
```

### 2.3 在项目中安装所有 Skill

先进入目标项目根目录；-p 显式指定项目级安装，避免全局配置影响安装范围。

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill '*' -p -a codex antigravity
```

### 2.4 在项目中安装单个 Skill

在目标项目根目录根据需求任选一条：

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-test -p -a codex antigravity
```

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-git-finish -p -a codex antigravity
```

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-show -p -a codex antigravity
```

### 2.5 安装参数

| 参数 | 作用 |
| --- | --- |
| --skill '*' | 选择仓库中所有可发现的 Skill |
| --skill 名称 | 选择指定 Skill |
| -g / -p | 全局 / 项目级安装 |
| -a codex antigravity | 指定安装目标 Agent |
| -y / --copy | 跳过确认 / 复制文件而非链接 |
| --list | 查看可安装项，不执行安装 |

## 3. 安装位置、检查与调用

| 客户端 | 全局目录 | 项目目录 | 调用前缀 |
| --- | --- | --- | --- |
| Codex | ~/.agents/skills/ | .agents/skills/ | $ |
| Antigravity | ~/.gemini/config/skills/ | .agents/skills/ | / |
| Grok Build Agents Window | ~/.agents/skills/ | .agents/skills/ | / |
| Grok Build Terminal UI | ~/.grok/skills/ | .grok/skills/ | / |

Grok Build Terminal UI 可使用以下命令安装全部 Skill；仅安装单个时将 '*' 替换为具体名称。全局或项目级二选一，避免重复版本。

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill '*' -g -a grok
npx skills add xxuchen/dylanc-coding-skills --skill '*' -p -a grok
```

Codex 也可通过原生 Skill 安装器按目录安装（在 Agent 对话框内输入）：

```text
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/speckit-ext-test
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/speckit-ext-git-finish
```

检查全局和项目安装：

```powershell
npx skills list -g
npx skills list
```

确认对应目录中存在 SKILL.md 及完整支持文件，并在客户端 Skill 选择器或斜杠菜单检查。项目级安装通常会生成 skills-lock.json，可按团队规则管理。云端或远程 SSH Agent 需使用其自身的安装/同步机制。

调用示例：Codex 使用 $speckit-ext-test init，Antigravity 和 Grok Build 使用 /speckit-ext-test init（以实际客户端支持为准）。如果命令未注册，可明确要求“使用 speckit-ext-test Skill 执行 init”。安装或升级后可刷新或重启客户端。避免全局和项目重复安装同名 Skill。

## 4. speckit-ext-test 使用教程

### 4.1 首次初始化与诊断

每个实际项目首次使用时，在 Agent 对话框输入：

```text
$speckit-ext-test init
```

Agent 先输出完整工具清单（要求级别、安装状态、版本及依据、本次操作），再复用或按需补齐兼容的测试组件、复用现有开发配置和启动方式，并检查组件、服务及连接的实际可用性。最终报告先展示更新后的工具清单，再汇报项目及真实联调状态；工具就绪与项目就绪分别判断。配置保存在 .specify/verification/config.json。默认 environment.mode=development，允许开发与测试共用数据库、Schema、账号、缓存及服务，不要求独立测试环境或隔离审批。旧版 v2 配置没有 mode 时按 development 处理，approved=false 不再阻断。仅项目明确要求隔离时启用 isolated-test 模式。禁止连接生产数据库或触发真实外部业务；初始化数据库检查采用只读查询，功能验收保护已有数据并仅清理本次测试数据。init 可重复执行，保留已有配置。

```text
$speckit-ext-test doctor
```

doctor 检查依赖、版本、配置及已运行服务。READY 表示已配置的必要检查通过；BLOCKED 表示存在缺项或未验证条件。doctor 不安装依赖、不修改项目、不自动启动服务。功能验收会先预检，再按批准配置启动服务和执行实际探测。

### 4.2 功能验收命令

| 场景 | Codex 调用示例 |
| --- | --- |
| 新功能 | $speckit-ext-test 订单导出功能 |
| 功能优化 | $speckit-ext-test 报价页面优化 |
| 指定 Spec | $speckit-ext-test spec=023-order-export |
| Bug 修复 | $speckit-ext-test bug=tracking-actor-dropped |
| 历史功能 | $speckit-ext-test 用户登录功能 |
| 模块回归 | $speckit-ext-test 订单管理模块 |
| 全量回归 | $speckit-ext-test 全量回归 |

Spec ID、Bug slug 以实际项目为准。规格冲突、缺失验收标准或环境不安全时，Skill 应阻断验收。测试阶段允许补充测试资产，禁止擅自修改业务代码及已确认的规格。

### 4.3 执行流程

1. 定位已确认的 Spec、验收标准及相关变更。
2. 审查实现一致性，分析直接和间接影响。
3. 独立设计测试，建立需求与测试用例追踪。
4. 启动真实前后端、数据库及必要中间件。
5. 执行单元、集成、UI、API、数据库及业务规则验证。
6. 执行关联回归及适用的性能、安全、架构、变异测试。
7. 独立审查执行证据，使用 verify.py 判定质量门禁。
8. 输出验收报告，保留测试资产和证据。

Web 项目强制真实 Playwright 浏览器验收，即使 Spec 仅定义单元/API 测试，也必须覆盖当前功能、受影响关联功能、核心冒烟与探索性测试。每个浏览器用例需要独立的 JUnit、Trace ZIP、截图和计划要求的 HTTP 响应。默认本地可视化，CI 或无显示环境允许真实无头浏览器。最终优先输出业务操作、预期、实际、结果和证据；旧版测试计划需重新生成，已有初始化配置可保留。

测试方案自主审查：将已有 Spec Kit 测试作为候选，独立提取业务需求和回归范围，审查后保留、优化、替换、合并或有依据排除，补充缺失用例。生成 test-case-review.md、test-plan.md、test-matrix.json、test-plan-review.md；独立审查通过后冻结，禁止执行后为通过验收而删改用例。旧版运行计划需重新生成，已有 init 配置保留。

### 4.4 默认质量门禁

| 指标 | 目标 |
| --- | --- |
| Spec 需求及验收标准覆盖 | 100% |
| 必测场景、已识别关联回归覆盖 | 100% |
| 必测任务完成率及通过率 | 100% |
| 变更业务代码行覆盖率 | ≥90%（适用时） |
| 变更业务代码分支覆盖率 | ≥85%（适用时） |
| 核心领域变异测试得分 | ≥80%（适用时） |
| 阻断性缺陷、高危或严重安全漏洞 | 0 |
| 独立测试设计及独立审查 | 必须有证据 |

项目可在执行前依据批准的质量政策调整门禁；必测项或必需指标无法验证时应 BLOCKED。PASS 仅表示已定义范围和当前代码快照满足门禁，不承诺软件零缺陷。

### 4.5 成果物与验收状态

运行目录：.specify/verification/runs/<run-id>/。

| 成果物 | 内容 |
| --- | --- |
| plan.json / freeze.json | 测试计划、代码快照和计划指纹 |
| design.md / review.md / review.json | 测试设计、独立审查及其依据 |
| metrics.json / gate.json | 适用质量指标及程序化门禁结果 |
| report.md | 可读验收报告 |
| XML、日志、截图、Trace | 实际执行证据 |

PASS：满足本次门禁，进入项目交付流程。FAIL：发现失败项，回到修复流程。BLOCKED：验证依据、工具或证据不足，补齐后重测。保留原始失败记录，代码或计划变化时创建新运行记录；原始证据不要提交至 Git，也不要包含密钥。

### 4.6 实战示例：订单 Excel 导出乱码

完成 Bug 修复后调用：

```text
$speckit-ext-test bug=excel-export-garbled
```

依据关联 Spec 设计并实际执行以下验证：

| 测试内容 | 验证方式 |
| --- | --- |
| 原始乱码问题 | Playwright 操作页面并下载 Excel |
| 中文内容 | 解析 Excel 并断言真实文本 |
| 数据正确性 | 文件、API 与数据库数据比对 |
| 筛选条件 | 页面操作与导出结果比对 |
| 权限、空数据 | 不同账号及异常边界场景 |
| 关联功能 | 执行受影响导出功能回归 |

示例场景及门禁为设计示范，实际测试范围取决于已确认的 Spec 和影响分析。

## 5. speckit-ext-git-finish 使用教程

### 5.1 基本使用

在已完成开发和验收的临时开发分支上执行：

```text
$speckit-ext-git-finish
```

明确指定真实合并目标：

```text
$speckit-ext-git-finish 将当前开发分支合并回 develop
```

如实际父分支是 main，可将 develop 替换为 main。目标不明确时 Skill 会停止并要求确认；切勿猜测父分支。

### 5.2 执行流程

1. 检查 Git 状态，确认源分支、父分支、变更范围。
2. 核对 Spec 和验收条件，提交本次尚未提交的成果。
3. 对已提交的开发分支执行必需的合并前测试。
4. 本地合并至确认的目标分支（默认保留合并提交）。
5. 对合并结果重新执行必需回归测试。
6. 确认提交可达、工作区干净且安全后删除本地临时分支。
7. 输出提交 SHA、前后测试结果、分支及工作区状态。

### 5.3 实战示例：完成订单导出开发

假设当前在 023-order-export 临时分支，已确认它来自 develop。

```text
$speckit-ext-test spec=023-order-export
```

验收 PASS 后执行：

```text
$speckit-ext-git-finish 将当前分支合并回 develop
```

预期结果：订单导出代码和 Spec 保留在 Git 历史中，develop 包含合并结果，合并后测试通过后删除本地 023-order-export 分支。默认不推送远端。

### 5.4 安全约束

| 操作 | 默认行为 |
| --- | --- |
| 本地 Commit、Merge、合并前后测试 | 条件满足时自动执行 |
| 删除本地临时分支 | 仅通过全部安全门禁后执行 |
| Push、Pull、Fetch、创建 PR | 不执行 |
| 删除远程分支、强制覆盖或重写历史 | 禁止 |
| 自动解决合并冲突 | 禁止 |

若发现无关变更、冲突、父分支不明确或必测项失败，停止后续操作。合并后测试失败时，本地目标分支可能已有合并提交；保留源分支，报告恢复信息。受保护分支、必须 PR/CI 等项目规则优先。仅在确认归属和授权后清理符合条件的 Worktree。

## 6. 与 Spec Kit 配合使用

每个命令单独在 Agent 对话框执行，检查阶段结果后再继续。以下 /speckit-* 为项目已注册的官方命令示例，以实际 Spec Kit 版本和扩展为准；Codex 也可按已安装的 Skill 调用方式使用 $ 前缀。

### 6.1 新功能开发

```text
/speckit-specify 新增订单导出功能
/speckit-plan
/speckit-tasks
/speckit-implement
$speckit-ext-test 订单导出功能
$speckit-ext-git-finish 将当前分支合并回 develop
```

### 6.2 Bug 修复

```text
/speckit-bug-assess 修复订单导出中文乱码
/speckit-bug-fix slug=excel-export-garbled
/speckit-bug-test slug=excel-export-garbled
$speckit-ext-test bug=excel-export-garbled
$speckit-ext-git-finish 将当前分支合并回 develop
```

先根据项目需要执行 init；验收通过后才调用 Git 收尾。若验收 FAIL 或 BLOCKED，先处理问题。官方 Bug 扩展需要已安装，示例 slug 必须替换为真实值。两个自定义 Skill 无自动 Spec Kit Hook；主动调用，按需执行。完成本地收尾后，按项目规范执行 Push、PR、CI/CD 和发布。

## 7. 升级、卸载与日常速查

### 7.1 升级

```powershell
# 更新本仓库已安装的全局 Skill
npx skills update -g --source xxuchen/dylanc-coding-skills
# 更新单个全局 Skill
npx skills update speckit-ext-test -g
# 更新本仓库已安装的项目 Skill
npx skills update -p --source xxuchen/dylanc-coding-skills
# 检查并安装仓库新增加的 Skill
npx skills add xxuchen/dylanc-coding-skills --skill '*' -g -a codex antigravity
```

根据实际安装范围执行对应命令；升级后核对 SKILL.md 版本，必要时刷新客户端。

### 7.2 卸载单个 Skill

```powershell
npx skills remove speckit-ext-test -g
npx skills remove speckit-ext-test
```

第一条卸载全局版本，第二条在目标项目根目录卸载项目版本。卸载后核对实际安装目录。

### 7.3 日常命令速查

| 操作 | Codex 命令 |
| --- | --- |
| 首次初始化 | $speckit-ext-test init |
| 环境诊断 | $speckit-ext-test doctor |
| 功能验收 | $speckit-ext-test 需求名称 |
| Bug 验收 | $speckit-ext-test bug=xxx |
| 全量回归 | $speckit-ext-test 全量回归 |
| 开发收尾 | $speckit-ext-git-finish |
| 指定合并目标 | $speckit-ext-git-finish 合并回 develop |

## 8. 验证状态与官方参考

测试 Skill v0.2.0 的 GitHub Actions 六个任务均通过；v0.4.0 的新增测试方案门禁、浏览器门禁、工具清单及开发环境复用机制需以最新 CI 和实际客户端验证结果为准。历史验证覆盖：Windows/Linux × Python 3.10/3.12 自测，以及 Windows/Linux 的真实 Chromium + HTTP + SQLite 示例工程和故障注入验证。真实 Coding Agent 的独立协作、复杂企业级项目、依赖自动初始化及各客户端完整安装仍需试点。Git 收尾 Skill 的实际客户端及复杂分支场景也需进一步验证。当前均为工程试点版本。

- [仓库源码](https://github.com/xxuchen/dylanc-coding-skills)
- [云端验证记录](https://github.com/xxuchen/dylanc-coding-skills/actions/runs/48620063158)
- [Vercel Skills CLI](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)
- [Codex Skills](https://developers.openai.com/codex/skills)
- [Antigravity Skills](https://antigravity.google/docs/skills/)
- [Grok Build Agents Window Skills](https://docs.grok.com/build/agents-window/skills)
- [Grok Build Terminal UI Skills](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/08-skills.md)
- [Spec Kit](https://github.com/github/spec-kit)

## 9. speckit-ext-manual（开发预览）

待验收及合并后，从主分支安装：

~~~powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-manual -g -a codex antigravity
~~~

功能开发完成后，在 Agent 对话框执行：

~~~text
$speckit-ext-test spec=023-order-export
$speckit-ext-manual init
$speckit-ext-manual spec=023-order-export
$speckit-ext-git-finish 将当前分支合并回 develop
~~~

仅当实际测试 PASS、手册校验及交付审核满足项目要求后进入 Git 收尾。init 只需在每个项目首次执行或配置变化时执行。反重力/Grok Build 按实际客户端命令注册方式使用斜杠或明确自然语言调用。

可选命令：generate、update、rebuild、check、export、import、status、diff、help。手册维护源默认 docs/manuals，内部证据 .specify/manual，客户交付 docs/manuals/dist。安装及使用详见 [Skill README](skills/speckit-ext-manual/README.md)，自动触发见 [Spec Kit Extension](extensions/manual/README.md)。170 项需求完整验收前不得作为正式版本发布。


## 10. speckit-ext-show 使用教程

### 10.1 功能与命令

speckit-ext-show 提供 Agent Skill 和 Windows PowerShell 7 CLI，两者共用 scripts/Show.Core.ps1 统计逻辑。支持 Codex、Antigravity、Grok Build。

| 命令 | 功能 |
| --- | --- |
| speckit show | 查询全部需求和有实际修复记录的 Bug |
| speckit show spec | 只查询需求 |
| speckit show bug | 只查询有实际修复记录的 Bug |
| speckit show html | 生成完整离线 HTML 并打开浏览器 |

输出字段固定为：类型、ID、描述。需求优先，Bug 随后；同一类型按 ID 排序。

### 10.2 Bug 识别规则

| 文件 | 作用 | 统计规则 |
| --- | --- | --- |
| .specify/bugs/<slug>/assessment.md | 问题分析、根因和方案 | 不单独计入 |
| .specify/bugs/<slug>/fix.md | 实际修复记录 | 存在可识别的实际修复内容才计入 |
| .specify/bugs/<slug>/test.md | 修复验证记录 | 不单独计入 |

fix.md 只有计划、建议、待修复或占位内容时排除。Bug 描述优先从 fix.md 的问题描述章节提取，必要时再读取 assessment.md。Git Commit、分支名称和 AI 推测均不参与统计。

### 10.3 CLI 全局安装

先在 PowerShell 7 中克隆仓库：

~~~powershell
git clone https://github.com/xxuchen/dylanc-coding-skills.git
Set-Location dylanc-coding-skills
~~~

安装全局 CLI：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\install.ps1 -Scope Global
~~~

全局 CLI 安装位置为：

~~~text
%LOCALAPPDATA%\DylanC\speckit-ext-show\
~~~

安装器会在当前用户 PowerShell 7 的 AllHosts Profile 注册 speckit 命令分发器。安装后重新打开 PowerShell 7，或执行：

~~~powershell
. $PROFILE.CurrentUserAllHosts
speckit show
~~~

### 10.4 CLI 项目级安装

在目标项目根目录执行：

~~~powershell
pwsh -NoProfile -File <仓库路径>\skills\speckit-ext-show\scripts\install.ps1 -Scope Project -ProjectPath .
~~~

项目级 CLI 安装在：

~~~text
<项目根目录>\.specify\tools\speckit-ext-show\
~~~

分发器从当前目录向上查找项目级 CLI；项目级版本优先于全局版本。可同时安装全局和项目级版本。

### 10.5 使用与报告配置

在项目根目录或任意子目录执行：

~~~powershell
speckit show
speckit show spec
speckit show bug
speckit show html
~~~

HTML 默认保存到：

~~~text
.specify/reports/speckit-ext-show/index.html
~~~

默认生成后打开浏览器；不自动打开：

~~~powershell
speckit show html --no-open
~~~

指定报告目录：

~~~powershell
speckit show html --output-dir docs/reports/speckit-ext-show
~~~

也可在项目 .specify/speckit-ext-show.json 中配置：

~~~json
{
  "reportDirectory": "docs/reports/speckit-ext-show"
}
~~~

优先级：命令行参数 > 项目配置 > 默认目录。相对路径以项目根目录为基准。HTML 使用内嵌 CSS，不依赖外部网络资源。

### 10.6 升级与卸载

全局升级：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\install.ps1 -Scope Global -Force
~~~

项目级升级：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\install.ps1 -Scope Project -ProjectPath . -Force
~~~

卸载全局 CLI：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\uninstall.ps1 -Scope Global
~~~

卸载项目级 CLI：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\uninstall.ps1 -Scope Project -ProjectPath .
~~~

确认没有其他项目级或全局安装后，可增加 -RemoveDispatcher 移除 Profile 分发器。CLI 卸载不会删除已生成的 HTML 报告或原始 Spec/Bug 文件。

Agent Skill 的升级与卸载通过 Vercel Skills CLI 独立执行：

~~~powershell
npx skills update speckit-ext-show -g
npx skills remove speckit-ext-show -g
~~~

### 10.7 自测与验收边界

在仓库根目录执行：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\tests\Test-SpeckitShow.ps1
~~~

自动化测试覆盖项目根目录识别、Spec 标题提取、Bug 修复识别、分析-only/计划-only 排除、字段和排序、四种命令、HTML 转义、离线资源、报告目录配置及空项目。

GitHub Actions 已在 Windows PowerShell 7.6.10（windows-latest）执行通过，共 39 项断言。CI 通过不等于 Codex、Antigravity、Grok Build 已完成真实客户端验收；三个客户端的 Skill 发现、调用及安装仍需在实际环境逐项验证。
