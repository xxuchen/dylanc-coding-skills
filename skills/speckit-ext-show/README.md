# speckit-ext-show

Spec Kit成果物清单查询 Skill + Windows PowerShell 7 CLI

Version: 1.0.0

## 1. 功能

通过一个统一的统计引擎扫描当前项目：

~~~powershell
speckit show
speckit show spec
speckit show bug
speckit show html
~~~

| 命令 | 输出 |
| --- | --- |
| speckit show | 全部有效需求和有实际修复记录的 Bug |
| speckit show spec | 需求 |
| speckit show bug | 已有实际修复记录的 Bug |
| speckit show html | 完整离线 HTML 清单，默认打开浏览器 |

所有结果严格使用三个字段：类型、ID、描述。需求在前，Bug 在后；同类按 ID 排序。

## 2. 数据来源

| 类型 | 扫描路径 | 识别条件 |
| --- | --- | --- |
| 需求 | specs/<id>/spec.md | 文件存在、可读取、非空；优先取第一个一级标题 |
| Bug | .specify/bugs/<slug>/fix.md | 存在可识别的实际修复记录 |

Bug 目录中的 assessment.md 只代表分析，不能单独计入；fix.md 只有待修复方案、占位内容或空文件时会排除。Bug 描述优先取 fix.md 的问题描述章节，必要时回退到 assessment.md。test.md 仅作为测试验证记录。

扫描只使用当前项目 Spec Kit 成果物，不读取 Git Commit、分支、Issue 或源代码来推测记录。

## 3. 环境要求

- Windows 10/11
- PowerShell 7+
- 无第三方 PowerShell 模块依赖
- 查询过程无需联网
- HTML 使用内嵌 CSS，无外部字体、脚本或样式依赖

检查环境：

~~~powershell
$PSVersionTable.PSVersion
~~~

## 4. 安装 Agent Skill

在 PowerShell 7 中执行：

~~~powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-show -g -a codex antigravity
~~~

Grok Build Agents Window 可发现共享的 ~/.agents/skills/ 目录。Grok Build Terminal UI 如需独立安装：

~~~powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-show -g -a grok
~~~

项目级 Agent Skill 安装：

~~~powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-show -p -a codex antigravity
~~~

客户端调用：

- Codex：`$speckit-ext-show`
- Antigravity：`/speckit-ext-show`
- Grok Build：`/speckit-ext-show`

Agent Skill 和 CLI 可独立安装。Agent Skill 直接调用本目录中的同一套 PowerShell 统计脚本。

## 5. 安装 CLI 命令

CLI 安装器会把脚本安装到指定位置，并在当前用户 PowerShell 7 的 AllHosts Profile 中注册 `speckit` 命令分发器。分发器优先使用当前目录向上查找到的项目级 CLI，其次使用全局 CLI。

先克隆仓库：

~~~powershell
git clone https://github.com/xxuchen/dylanc-coding-skills.git
Set-Location dylanc-coding-skills
~~~

### 5.1 全局安装

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\install.ps1 -Scope Global
~~~

全局目录：

~~~text
%LOCALAPPDATA%\DylanC\speckit-ext-show\
~~~

### 5.2 项目级安装

在目标项目根目录执行：

~~~powershell
pwsh -NoProfile -File <仓库路径>\skills\speckit-ext-show\scripts\install.ps1 -Scope Project -ProjectPath .
~~~

项目目录：

~~~text
<项目根目录>\.specify\tools\speckit-ext-show\
~~~

项目级 CLI 优先于全局 CLI。项目安装会创建 .specify/tools 目录，不会修改业务代码和原始 Spec/Bug 文件。

安装后重新打开 PowerShell 7，或执行：

~~~powershell
. $PROFILE.CurrentUserAllHosts
speckit show
~~~

### 5.3 安装范围

| 安装范围 | Skill 文件 | CLI 文件 | 命令入口 |
| --- | --- | --- | --- |
| Agent 全局 | Agent 全局 Skill 目录 | LocalAppData | Profile 分发器 |
| Agent 项目级 | 项目 Agent Skill 目录 | 项目 .specify/tools | Profile 分发器 |
| CLI 全局 | 不要求 | LocalAppData | Profile 分发器 |
| CLI 项目级 | 不要求 | 项目 .specify/tools | Profile 分发器 |

## 6. 使用

在 Spec Kit 项目根目录或任意子目录执行。

~~~powershell
speckit show
speckit show spec
speckit show bug
speckit show html
~~~

HTML 命令默认打开浏览器。只生成、不打开：

~~~powershell
speckit show html --no-open
~~~

指定输出目录：

~~~powershell
speckit show html --output-dir docs/reports/speckit-ext-show
~~~

默认输出：

~~~text
.specify/reports/speckit-ext-show/index.html
~~~

也可以在项目中创建配置文件 .specify/speckit-ext-show.json：

~~~json
{
  "reportDirectory": "docs/reports/speckit-ext-show"
}
~~~

优先级：命令行 --output-dir > 项目配置 > 默认目录。相对目录以项目根目录为基准。

## 7. 升级

从仓库最新版本重新执行安装脚本，并增加 -Force：

~~~powershell
# 全局升级
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\install.ps1 -Scope Global -Force

# 项目级升级
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\install.ps1 -Scope Project -ProjectPath . -Force
~~~

Agent Skill 升级：

~~~powershell
npx skills update speckit-ext-show -g
npx skills update speckit-ext-show -p
~~~

升级后检查 SKILL.md 和 scripts 版本，并重启或刷新 Agent 客户端。

## 8. 卸载

~~~powershell
# 卸载全局 CLI
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\uninstall.ps1 -Scope Global

# 卸载项目级 CLI
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\uninstall.ps1 -Scope Project -ProjectPath .
~~~

仅当不再存在任何项目级或全局 CLI 安装时，才移除 Profile 分发器：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\scripts\uninstall.ps1 -Scope Global -RemoveDispatcher
~~~

卸载 CLI 不会删除 .specify/reports 中已生成的 HTML 报告，也不会删除 Spec、Bug 或业务文件。Agent Skill 通过 Skills CLI 单独卸载：

~~~powershell
npx skills remove speckit-ext-show -g
npx skills remove speckit-ext-show
~~~

## 9. 识别异常提示

- 未识别到 Spec Kit 项目：当前目录及所属 Git 仓库没有 .specify/ 或 specs/。
- 缺少 spec.md：该需求目录不计入，并输出警告。
- spec.md 为空或无法提取描述：该目录不计入，并输出警告。
- Bug 缺少 fix.md：排除该 Bug；assessment.md 不作为修复依据。
- fix.md 无可识别的实际修复记录：排除该 Bug。
- 无记录：明确输出“无记录”，HTML 也显示“无记录”。

实际修复识别基于 fix.md 的修复内容/实际修改/修改记录/修复结果等章节、明确修复状态及实际修改描述。遇到项目自定义格式时，应先扩展识别规则并补充测试，不能放宽为“只要存在 fix.md 就算已修复”。

## 10. 自测

在仓库根目录执行：

~~~powershell
pwsh -NoProfile -File .\skills\speckit-ext-show\tests\Test-SpeckitShow.ps1
~~~

测试覆盖项目根目录识别、Spec 标题提取、Bug 实际修复识别、分析-only/计划-only 排除、三字段排序、四种命令、HTML 转义、离线资源、项目报告目录配置和空项目。

GitHub Actions 在 Windows PowerShell 7 环境运行相同测试。CI 自测不替代 Codex、Antigravity、Grok Build 的真实客户端发现与调用验收。

## 11. 安全边界

- 查询只读 Spec/Bug 原始成果物。
- 不修改业务代码、Spec、Bug 文件、Git 状态和官方 specify 命令。
- HTML 只写入报告目录。
- 不联网、不访问外部服务。
- 不从 Git Commit、AI 推测或目录外文件虚构成果。
- 目录缺失、文件为空或格式不识别时输出警告。
