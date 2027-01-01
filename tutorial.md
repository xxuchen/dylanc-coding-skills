# DylanC Coding Skills 安装与使用教程

版本：speckit-ext-test v0.5.0-dev+conservative.2（main） / speckit-ext-git-finish v0.1.5 / speckit-ext-manual v0.2.0-dev / speckit-ext-rules v0.2.0 / emap v0.1.0
更新日期：2027-01-01

仓库：https://github.com/xxuchen/dylanc-coding-skills

## 1. 功能介绍与环境准备

| Skill | 用途 |
| --- | --- |
| emap | 开发前用具体实例澄清业务规则、验收场景和待确认事项 |
| speckit-ext-rules | 从当前实现提取业务规则，供 Codex 普通开发及其中的 Spec Kit 按需查阅 |
| speckit-ext-test | 基于已确认 Spec 的真实功能测试、回归测试和质量验收 |
| speckit-ext-git-finish | 本地 Git 提交、合并前后验证、合并及临时分支清理 |
| speckit-ext-manual | 根据当前已实现功能生成或更新客户操作手册 |

五个 Skill 独立维护、按需安装，不修改 Spec Kit 官方命令。测试与 Git 收尾用于开发验收；操作手册按需单独调用，不依赖测试 PASS，也不会自动触发。

安装命令在 PowerShell 7 或 Bash 中执行；Skill 调用命令在 Coding Agent 对话框中输入。安装器为 Vercel Skills CLI，要求 Node.js 22.20 或更高版本；测试 Skill 的证据脚本要求 Git 和 Python 3.10+。规则库使用 Python 3.10+ 标准库，分析 Git 仓库时需可用的 Git 命令。应用本身还需相应运行环境及测试组件。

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

本页的安装命令使用仓库默认分支 `main`。需要可复现的试点或新旧对照时，按[固定版本安装、升级与回滚指南](docs/speckit-ext-test/v0.5.0/25_候选版本安装升级与开发交付.md)固定 SHA 并隔离安装，避免与旧版冲突。

规则库按 Codex 使用方式接入。测试、手册和 Git 收尾均停止支持 Claude Code。手册和 Git 收尾在入口指令中停止，测试 Skill 还在命令行检查宿主标记。其他宿主的模型选择不受影响。

以下命令安装至 Codex 和 Antigravity，Grok Build Agents Window 可发现共享目录。Grok Build Terminal UI 建议按第 3 节单独确认安装位置。安装时审查提示及目标路径。

### 2.1 全局安装所有 Skill

适合个人电脑的所有项目；通配符表示仓库中所有可发现的 Skill。

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill '*' -g -a codex antigravity
```

### 2.2 全局安装单个 Skill

根据需求任选一条：

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill emap -g -a codex
```

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-test -g -a codex antigravity
```

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-git-finish -g -a codex antigravity
```

```powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-rules -g -a codex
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
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-rules -p -a codex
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
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/emap
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/speckit-ext-test
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/speckit-ext-git-finish
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/speckit-ext-manual
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/speckit-ext-rules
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

初始化完成后按需渐进记录核心功能、Spec/源码定位及原生测试（可先记录少量常用功能）。新项目默认只使用可选的轻量 feature-index.json，不强制建立复杂 catalog；显式 maintain 与普通验收共用流程。按实际变更局部复用、结合依赖方向分析回归。仍需真实浏览器/API/数据库、独立审核和当前质量门禁。既有 managed catalog 和严格环境策略保留原规则。详见[核心流程](skills/speckit-ext-test/references/core-workflow.md)。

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
| 知识维护 | $speckit-ext-test maintain |
| 指定功能维护 | $speckit-ext-test maintain F001 |
| 全量知识维护 | $speckit-ext-test maintain all |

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

## 5. speckit-ext-git-finish 使用教程（v0.1.5）

### 5.1 两个命令，按需使用

**用途：** 开发完成后，自动提交当前临时开发分支的代码，合并回创建该分支时所在的原始父分支，最后安全删除本地临时分支。

在当前项目的 Coding Agent 对话框中输入命令。选择一种模式即可，无需重复调用。

| 客户端 | 快速合并（默认） | 验证后合并 |
| --- | --- | --- |
| Codex | `$speckit-ext-git-finish` | `$speckit-ext-git-finish verify` |
| Antigravity | `/speckit-ext-git-finish` | `/speckit-ext-git-finish verify` |
| Grok Build | `/speckit-ext-git-finish` | `/speckit-ext-git-finish verify` |

斜杠调用以实际客户端的 Skill 注册方式为准。仅支持无参数与 `verify` 两种形式，不支持 `fast`、`full` 或指定合并目标分支的参数。

**升级注意：** 从 v0.1.4 起，无参数调用默认跳过业务及代码验证。希望继续使用旧版完整验证流程时，务必追加 `verify`。v0.1.5 在两种模式中增加本地文件防覆盖保护。

**使用前提：** 已安装 Skill（见第 2、3 节），当前处于临时开发分支，Git 可用，原始父分支能够可靠识别。默认模式无需先运行测试 Skill、执行 init 或安装 Python。仅当 verify 模式使用相应测试工具或证据复用脚本时，才需要对应运行环境；证据复用脚本要求 Python 3.10+。Git 版本还需支持实际操作所需的保护参数及合并预览命令。

### 5.2 模式一：快速合并（默认）

```text
$speckit-ext-git-finish
```

**适用场景：** 自己已经确认开发成果，或只希望尽快完成 Git 收尾；当前分支包含多个需求、Bug 或其他修改，且希望一并提交合并。

执行过程：

1. 检查 Git 状态、当前临时分支和原始父分支。
2. 在仓库根目录暂存全部跟踪文件的修改、删除，以及非忽略的未跟踪文件（包括之前已暂存的变更），自动生成 Commit 描述并提交。已提交且工作区干净时跳过 Commit。
3. 检查本地未跟踪/忽略文件的覆盖风险，切换至原始父分支并合并当前开发分支。默认保留合并提交。
4. 确认合并成功、源提交可达、工作区安全，使用普通 Git 分支删除命令安全删除临时分支。
5. 输出提交、合并、分支删除结果，明确标记业务及代码验证未执行。

**明确跳过：** Spec 检查、需求完成情况检查、代码及历史提交的需求范围审核、构建、Lint、单元测试、UI/API/数据库测试、测试证据复用、Tree SHA 验证比较和合并后回归。历史测试 FAIL/BLOCKED 或没有测试报告，本身不阻断快速合并。

**提交范围：** 快速模式使用 `git add -A`。其他需求的修改会一并提交；未被跟踪的忽略文件不会被主动加入，但已经被 Git 跟踪的文件即使后来加入 .gitignore，其修改仍会提交。使用前应确保所有待提交变更均可进入 Git，敏感配置和测试原始证据得到妥善保护；已知禁止提交的路径或凭据会阻断操作。Git Hook 与仓库强制规则仍然生效，Hook 自身可能执行构建或测试，Skill 不会绕过这些约束。

### 5.3 模式二：验证后合并

```text
$speckit-ext-git-finish verify
```

**适用场景：** 重要功能、关键 Bug、多人协作或需要质量保障的开发成果；希望验证当前代码及关联功能通过后再完成收尾。

执行过程：

1. 检查 Git 状态及原始父分支，核对 Spec、验收条件和完整分支提交历史，审核变更范围。
2. 精确提交当前需求相关变更，避免无关代码混入。
3. 合并前执行适用的构建及测试；如有可靠且覆盖当前门禁的验证证据，可以复用，避免重复检查。
4. 验证通过后，检查文件覆盖风险并合并回原始父分支。
5. 比较合并前后 Git Tree SHA。代码树和相关验证输入一致时复用结果；发生变化时执行受影响及其他必需的构建和回归测试。影响范围不明确时执行全部适用检查。
6. 所有必需验证及 Git 安全检查通过后，删除临时分支并输出验证结果。

可与测试 Skill 配合使用（两条命令分别执行）：

```text
$speckit-ext-test spec=023-order-export
$speckit-ext-git-finish verify
```

先确认测试 Skill 的实际验收结果为 PASS，再执行第二条命令。Spec ID 应替换为真实值。兼容的 speckit-ext-test v0.5.0-dev 及后续支持版本提供只读 `reuse-check`，通过原始门禁、证据完整性和独立于 HEAD 的内容指纹核验，辅助复用有效测试结果。仍需确认测试范围、构建覆盖、环境、依赖与项目规则；测试 PASS 不一定包含生产构建。旧证据、失效证据、缺失的必需检查或输入变化均需要重新验证。FAIL/BLOCKED 不可作为 verify 通过依据。

独立调用 verify 也可以执行 Git 收尾；并不强制事先调用 speckit-ext-test。如果必需验证无法执行或证据不足，停止而不继续合并。

### 5.4 两种模式功能对比

| 功能 | 默认快速合并 | verify 验证后合并 |
| --- | --- | --- |
| 自动识别父分支、Git 基础安全检查 | 执行 | 执行 |
| Spec、需求完成情况、历史提交范围审核 | 跳过 | 执行 |
| 自动生成 Commit 描述 | 执行 | 执行 |
| 提交范围 | 全部跟踪变更及非忽略新增文件 | 本次需求相关变更 |
| 构建、功能测试、关联回归 | 跳过 | 按需执行或复用 |
| 历史测试证据核验 | 跳过 | 按需执行 |
| 合并前本地文件防覆盖检查 | 执行 | 执行 |
| 本地 Merge | 执行 | 验证通过后执行 |
| 合并后业务验证 | 跳过 | 按需执行或复用 |
| 删除本地临时分支 | Git 安全检查通过后执行 | 验证及 Git 安全检查通过后执行 |
| Push、Pull、Fetch、创建 PR | 不执行 | 不执行 |

### 5.5 实际使用示例

假设在 develop 分支使用 Spec Kit 创建了临时开发分支 023-order-export。

- **快速收尾：** 完成开发后直接输入 `$speckit-ext-git-finish`。当前分支还有其他需求的修改时也会一并提交，无需先运行功能测试。
- **验证收尾：** 完成开发后输入 `$speckit-ext-git-finish verify`。如已先运行测试 Skill 且通过，符合复用条件的证据可直接使用。

两种模式成功后的 Git 状态一致：回到 develop，开发成果保留在 Git 历史中，本地 023-order-export 临时分支已删除；远程仓库尚未更新。此处 develop 仅用于举例，实际目标由 Skill 根据真实分支来源自动识别，无需在命令中指定。

### 5.6 Git 安全保护与异常处理

v0.1.5 增加了切换、合并前的本地文件防覆盖检查。即使普通 git status 显示干净，忽略文件也可能存在覆盖风险。Skill 检查未跟踪/忽略文件与即将写入路径的冲突，包括同名路径、文件与目录互换、大小写或名称等价冲突，以及分歧合并或目录重命名产生的新路径，并使用 `--no-overwrite-ignore` 作为第二层保护。需要时执行 Git 合并预览；仅检查 Git 路径安全，不进行业务验证或构建测试。无冲突的普通忽略文件可以保留。

| 遇到的情况 | Skill 的处理 |
| --- | --- |
| 父分支无法可靠识别 | 停止，不猜测 main/develop，不修改 Git；核实实际分支来源后重试 |
| 当前处于长期分支、游离 HEAD 或未完成的 Git 操作 | 停止，先处理 Git 状态 |
| 本地忽略文件可能被覆盖 | 停止于冲突操作之前，保留原文件及源分支；用户安全处理冲突后重试 |
| 合并冲突或 Git Hook 失败 | 停止并报告实际状态，不自动解决冲突或绕过 Hook |
| verify 合并前验证失败 | 不合并，保留源分支，修复并重新验证 |
| verify 合并后验证失败 | 保留源分支，报告已有本地合并及恢复信息，不自动回滚 |
| Worktree 仍有本地文件或归属不明确 | 延后相关清理，不强制删除 |

两种模式均尊重项目强制审查、PR/CI 及分支保护要求，禁止强制删除分支、重写历史、自动丢弃本地文件。异常停止时此前成功创建的 Commit 或 Merge 可能仍然存在，应以实际报告为准。

### 5.7 如何确认收尾完成

查看 Agent 最终报告中的执行模式、源分支、父分支、Commit SHA、合并状态、分支删除状态、是否 Push。快速模式应明确显示业务及代码验证未执行；verify 模式应说明每项验证实际执行、复用或阻断的情况及依据。

需要手动检查 Git 状态时，可在 PowerShell 7 执行以下只读命令：

```powershell
git branch --show-current
git status
git branch
git log -5 --oneline
```

确认当前位于实际父分支、工作区符合预期、临时分支已删除、提交历史仍然保留。按照项目规范另行执行 Push 或发布流程。

[Git Finish 完整执行规则（SKILL.md）](skills/speckit-ext-git-finish/SKILL.md)。本节描述 v0.1.5 的源码约定；实际 Coding Agent 端到端及 Windows 文件系统场景仍需项目试点验证。

## 6. 与 Spec Kit 配合使用

每个命令单独在 Agent 对话框执行，检查阶段结果后再继续。以下 /speckit-* 为项目已注册的官方命令示例，以实际 Spec Kit 版本和扩展为准；Codex 也可按已安装的 Skill 调用方式使用 $ 前缀。

### 6.1 新功能开发

```text
/speckit-specify 新增订单导出功能
/speckit-plan
/speckit-tasks
/speckit-implement
$speckit-ext-test 订单导出功能
$speckit-ext-git-finish verify
```

### 6.2 Bug 修复

```text
/speckit-bug-assess 修复订单导出中文乱码
/speckit-bug-fix slug=excel-export-garbled
/speckit-bug-test slug=excel-export-garbled
$speckit-ext-test bug=excel-export-garbled
$speckit-ext-git-finish verify
```

以上示例使用 verify 验证收尾；先根据项目需要执行 init，验收 FAIL 或 BLOCKED 时先处理问题。如仅需要 Git 快速收尾，可单独执行无参数命令（不执行业务/代码验证，仍遵守项目强制规则）。官方 Bug 扩展需要已安装，示例 slug 必须替换为真实值。两个自定义 Skill 无自动 Spec Kit Hook；主动调用，按需执行。完成本地收尾后，按项目规范执行 Push、PR、CI/CD 和发布。

## 7. 升级、卸载与日常速查

### 7.1 升级

升级到 `main` 最新版时，按第 2 节选择原有的安装范围和 Skill 名称，重新运行对应的安装命令。保留旧项目配置、既有测试和原始验收证据。升级后检查安装目录内的 `SKILL.md` 版本，必要时刷新客户端。

### 7.2 卸载单个 Skill

```powershell
npx skills remove speckit-ext-test -g
npx skills remove speckit-ext-test
```

第一条卸载全局版本，第二条在目标项目根目录卸载项目版本。卸载后核对实际安装目录。

### 7.3 日常命令速查

| 操作 | Codex 命令 |
| --- | --- |
| 开发前澄清需求 | $emap 订单防重复提交 |
| 提取或更新规则库 | $speckit-ext-rules |
| 首次初始化 | $speckit-ext-test init |
| 环境诊断 | $speckit-ext-test doctor |
| 功能验收 | $speckit-ext-test 需求名称 |
| Bug 验收 | $speckit-ext-test bug=xxx |
| 全量回归 | $speckit-ext-test 全量回归 |
| 开发收尾 | $speckit-ext-git-finish |
| 指定合并目标 | $speckit-ext-git-finish 合并回 develop |

## 8. 验证状态与官方参考

本分支使用 speckit-ext-test v0.5.0-dev+conservative.2。下方的历史 CI 记录对应提交 `8420007e`。当前版本的构建及测试结果请查看 [main 工作流](https://github.com/xxuchen/dylanc-coding-skills/actions?query=branch%3Amain)。实际客户端调用和项目试点需单独验证。

- [仓库源码](https://github.com/xxuchen/dylanc-coding-skills)
- [历史云端验证记录](https://github.com/xxuchen/dylanc-coding-skills/actions/runs/48620063158)
- [Vercel Skills CLI](https://github.com/vercel-labs/skills/blob/main/docs/commands.md)
- [Codex Skills](https://developers.openai.com/codex/skills)
- [Antigravity Skills](https://antigravity.google/docs/skills/)
- [Grok Build Agents Window Skills](https://docs.grok.com/build/agents-window/skills)
- [Grok Build Terminal UI Skills](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/08-skills.md)
- [Spec Kit](https://github.com/github/spec-kit)

## 9. speckit-ext-manual（精简开发预览）

从主分支安装精简开发预览版：

~~~powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-manual -g -a codex antigravity
~~~

只保留一个主要入口，无需初始化：

~~~text
$speckit-ext-manual
$speckit-ext-manual all
$speckit-ext-manual module=订单管理
$speckit-ext-manual feature=订单导出
$speckit-ext-manual spec=023-order-export
~~~

默认扫描当前项目：没有操作手册时生成系统手册；已有手册时对照当前实际功能增量更新。Spec 只用于限定范围和辅助理解业务，客户手册只描述当前已实现且可使用的功能。默认输出 Markdown 到 docs/manuals，并生成内部功能现状盘点。

不需要先执行 speckit-ext-test，也不需要 init、test binding、Spec Kit Extension 或 Hook。测试 Skill 不会自动调用手册 Skill；需要手册时由用户单独明确调用。需要 Word/PDF 时可通过 format=docx 或 format=pdf 指定，转换依赖缺失时保留 Markdown 并报告。

精简版需求为 20 项，验收状态见 [功能需求](skills/speckit-ext-manual/references/requirements.md) 和 [验收矩阵](skills/speckit-ext-manual/references/acceptance-matrix.md)。真实业务项目和 Agent 客户端验收完成前，保持开发预览状态。

## 10. speckit-ext-rules

在项目根目录打开 Codex，执行一次

```text
$speckit-ext-rules
```

首次运行从当前代码、SQL 和实际生效的配置提取业务行为。之后用同一命令同步变化和受影响的关联规则。0.1.0 的旧库首次升级时会全量复核一次，保留编号和人工决定。静态分析无法确认的线上开关和外部行为会列为待核实事项。

默认索引位于 docs/业务规则/RULES.generated.md，基线位于同目录的 .speckit-ext-rules/state.json。两者应成对保存。已有项目可复用规则目录。保存成功时会在项目根 AGENTS.md 的独立区块中加入查阅指引。若存在非空 AGENTS.override.md，优先写入该文件。不会改动全局指引或 Spec Kit 模板。若指定只生成规则库，工具会跳过接入。

### 日常开发

新开 Codex 会话后，直接描述需求或运行 Spec Kit 命令即可。例如任选一条

```text
将非自提订单的免邮门槛改为券后满 150 元，自提保持现状。
$speckit-specify 将非自提订单的免邮门槛改为券后满 150 元，自提保持现状。
```

Codex 按功能、规则编号和源码路径检索相关条目，回查源码，在回复或相应规格中引用命中编号并说明影响及回归场景。假设旧原则写 100 元，旧库记 120 元，当前代码为 130 元，本次要求 150 元。开发时应记录现状 130 元、目标 150 元，重点覆盖 130 元至不足 150 元的订单。旧资料仅作参考。未匹配到规则时直接查代码，不能据此推断该业务没有约束。

日常开发只读查阅。需要更新库时再次运行建库命令。项目指引属于默认工作约定，生效依赖 Codex 加载该项目文件，可能受子目录指令、大小上限和启动位置影响。入口接入失败时会保留已生成的规则库并指出原因。其他宿主需自行接入。

### 维护命令

| Codex 输入 | 用途 |
| --- | --- |
| $speckit-ext-rules | 自动选择全量或增量 |
| $speckit-ext-rules full | 强制全量复核 |
| $speckit-ext-rules incremental | 按基线更新，无基线时全量 |
| $speckit-ext-rules review BR-FEE-001 | 只读复核指定规则 |
| $speckit-ext-rules approve BR-FEE-001 券后满 150 元免邮 | 记录明确的业务决定，单独比对当前实现 |
| $speckit-ext-rules withdraw BR-FEE-001 口径待复核 | 撤回确认并保留历史 |

示例编号请替换为项目实际编号。更多细节见[操作协议](skills/speckit-ext-rules/references/protocol.md)。

## 11. emap

用 [emap](skills/emap/SKILL.md) 把一句需求拆成可验收的业务实例。只有一个 SKILL.md，使用时无需脚本、规则库或 Spec Kit。

### 独立使用

在 Codex 对话中输入

```text
$emap 客户重复提交同一份发货草稿时只能下一票，但两份内容相同的草稿允许各下一票。每票 120 美元。
```

先确认影响验收的决定，例如「拿到提单就扣款，还是预约提货成功才扣款？」

默认在对话中给出规则、具体操作和预期结果。没有确认的结论单独标为待定。

| 起点 | 操作 | 已知结果 |
| --- | --- | --- |
| 草稿 D1 已成功下单 | 再次提交 D1 | 新增订单 0 个 |
| 两份内容相同的草稿 D1、D2 尚未下单 | 分别提交，均成功 | 共 2 票 |

### 配合 Spec Kit

新需求可把确认后的实例交给 $speckit-specify。已有规格需要更新时，直接指定文件。例如

```text
$emap 把已确认的防重复下单场景合并到 specs/012-shipping/spec.md。保留已有编号，未决定的扣款时点先列在对话里。
```

将路径替换为项目实际位置。目标不明确时先给候选片段。项目已接入 $speckit-ext-rules 时，emap 会按需只读查阅相关编号和当前实现，区分现有行为与新要求。它不会执行测试、修改代码或发起真实订单。
