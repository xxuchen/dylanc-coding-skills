# dylanc-coding-skills

Reusable engineering skills for AI coding agents, including Git workflows, SDD, automated verification and DDD.

面向 AI Coding Agent 的可复用软件工程 Skills。每项能力独立维护、按需安装，不依赖特定 SDD 框架版本。

## Skills

| Skill | Purpose / 用途 | Status |
| --- | --- | --- |
| [speckit-ext-git-finish](skills/speckit-ext-git-finish/SKILL.md) | Verified local commit, merge and branch cleanup / 开发收尾：提交、合并、回归验证、删除临时分支 | v0.1.3 — evidence bridge and scope/index safety, client validation pending |
| [speckit-ext-test](skills/speckit-ext-test/SKILL.md) | Spec-driven manual acceptance, real runtime tests and evidence gates / 手动触发规格驱动测试与验收 | v0.5.0-dev — development candidate on this branch; formal release and real client evaluation pending |
| [speckit-ext-manual](skills/speckit-ext-manual/SKILL.md) | Current-feature customer operation manuals / 基于当前已实现功能生成客户操作手册 | v0.2.0-dev — simplified workflow; project acceptance pending |

## Customer manuals / 客户操作手册

Invoke speckit-ext-manual explicitly whenever an operation manual is needed. It inventories the current implementation, documents only usable customer-facing functions, and creates or updates Markdown manuals under `docs/manuals/`. It does not depend on a test PASS, Spec Kit Hook or Git finish.

~~~powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-manual -g -a codex antigravity
~~~

See [usage](skills/speckit-ext-manual/README.md), [focused requirements](skills/speckit-ext-manual/references/requirements.md) and [workflow](skills/speckit-ext-manual/references/workflow.md).

## Spec-driven verification / 规格驱动测试

Install and use `speckit-ext-test` independently of the finishing skill. **Development candidate:** use the pinned checkout in the [candidate installation and rollback guide](docs/speckit-ext-test/v0.5.0/25_候选版本安装升级与开发交付.md). The default-branch installer below continues to install the published version:

```bash
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-test -g -a codex antigravity
```

Codex: `$speckit-ext-test init` (one-time project setup), `$speckit-ext-test doctor` (diagnose readiness), `$speckit-ext-test 需求名称` (acceptance); Antigravity/Grok Build: `/speckit-ext-test 需求名称` where supported. No automatic Spec Kit hooks. See [installation, workflow and limitations](skills/speckit-ext-test/README.md).

## Supported agents / 支持的开发工具

One standard Agent Skills directory supports Codex, Google Antigravity and Grok Build. Maintain a single SKILL.md.

| Agent | Global directory / 全局安装目录 | Invocation / 调用 |
| --- | --- | --- |
| Codex | `~/.agents/skills/` | `$speckit-ext-git-finish` |
| Antigravity (App, IDE, CLI) | `~/.gemini/config/skills/` | `/speckit-ext-git-finish` |
| Grok Build (local Agents Window and Terminal UI) | `~/.agents/skills/` | `/speckit-ext-git-finish` |

Grok Build Terminal UI also reads `~/.grok/skills/`. Codex and Grok Build can share a single user-level installation. For project-only installation, Codex, Antigravity and Grok Build Agents Window read `.agents/skills/`; Grok Terminal UI also has its own `.grok/skills/` project path.

Official references: [Codex](https://developers.openai.com/codex/skills), [Antigravity](https://antigravity.google/docs/skills/), [Grok Build Agents Window](https://docs.grok.com/build/agents-window/skills), [Grok Build Terminal UI](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/08-skills.md).

## Install / 安装

### Unified installer / 统一安装（推荐）

With Node.js and npm available, run in PowerShell or Bash using the community [Vercel Skills CLI](https://github.com/vercel-labs/skills):

```bash
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-git-finish -g -a codex antigravity
```

This targets Codex and Antigravity; Grok Build discovers the shared Codex directory automatically. Review installer prompts and verify both global paths above. If the installed CLI version uses different paths, use the manual method. For a standalone Grok Terminal UI installation, use `-a grok` instead of `-a codex antigravity`. Avoid duplicate copies if Grok already detects the shared skill.

### Codex native installer / Codex 原生安装

```text
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/speckit-ext-git-finish
```

### Manual installation / 手动安装

Copy the entire `skills/speckit-ext-git-finish/` folder, including LICENSE, into the global directory for each agent. For all three on Windows PowerShell 7, run from a directory that does not already contain the clone:

```powershell
git clone https://github.com/xxuchen/dylanc-coding-skills.git
if ($LASTEXITCODE -ne 0) { throw 'Clone failed' }
Set-Location dylanc-coding-skills -ErrorAction Stop
$source = Join-Path (Get-Location).Path 'skills/speckit-ext-git-finish'
$roots = @(
    (Join-Path $HOME '.agents/skills')
    (Join-Path $HOME '.gemini/config/skills')
)
foreach ($root in $roots) {
    $target = Join-Path $root 'speckit-ext-git-finish'
    if (Test-Path -LiteralPath $target) {
        Write-Warning "Already exists; review before replacing: $target"
        continue
    }
    New-Item -ItemType Directory -Path $root -Force -ErrorAction Stop | Out-Null
    Copy-Item -LiteralPath $source -Destination $target -Recurse -ErrorAction Stop
    Get-Item -LiteralPath (Join-Path $target 'SKILL.md') -ErrorAction Stop
}
```

When migrating from this repository's old skill name `finishing-a-development-branch`, review and remove or disable that older installation to avoid overlapping workflows. Keep any separately installed upstream skill only if you intentionally need both. Review and remove, relocate or disable any upstream or older copy of the same name before installing/updating. The manual method intentionally does not overwrite existing files. Refresh or restart the agents if needed. Local installation does not automatically sync to cloud agents or remote SSH workers; install in the actual execution environment or use the host's distribution mechanism.

### Verify discovery / 检查安装

- Codex: use the skill selector (`$` or `/skills`, where available).
- Antigravity: check Customizations or the slash menu.
- Grok Build: check Customize → Skills or the slash menu; Terminal UI supports `grok inspect`.

Verify the skill source path. Do not invoke the finishing workflow just to check installation: it can commit, merge and delete a branch. Test in a disposable repository first.

## Usage / 使用

After implementation or bug fixing, explicitly invoke the skill as shown above. A natural-language fallback across clients is:

```text
Use the speckit-ext-git-finish skill to finish the current development branch.
```

If the originating branch is not reliably known, specify it explicitly:

```text
使用 speckit-ext-git-finish skill 将当前开发分支收尾，合并回 develop。
```

Optional: after creating a feature branch, record its known parent locally (replace the examples with actual branch names):

```bash
git config --local branch.feature-example.dylanc-parent develop
```

Git does not reliably remember a feature's originating branch forever; the skill stops and asks when evidence is missing. The setting is optional and is not automatically populated by Spec Kit.

## Workflow / 工作流程

1. Inspect Git state, confirm parent and change scope / 检查仓库状态、父分支与变更范围。
2. Review acceptance criteria and commit scoped changes, if needed / 核对验收条件，按范围提交剩余变更。
3. Verify the committed feature tree once, or reuse proven equivalent evidence / 合并前验证一次；已有同树、同有效输入的可靠证据可复用。
4. Merge locally into the confirmed parent / 本地合并回确认后的父分支。
5. Compare Git Tree SHAs and verification inputs / 合并后比较 Tree SHA：相同且有效输入等价时复用结果，变化时重新执行受影响的必需构建和测试。
6. Safely delete the temporary local branch and clean up eligible worktrees / 安全删除临时分支，按权限清理 Worktree。

Verification reuse never bypasses repository-mandated fresh runs, unresolved failures or missing evidence. Identical tracked trees alone do not establish equivalent test environments, dependencies, ignored files or branch-dependent build inputs. Uncertain impact requires the full applicable checks. Reports distinguish executed checks from reused evidence. The optional test skill remains independent; upgrade both skills to use the read-only reuse-check bridge (test v0.4.2-dev or the reviewed v0.5.0-dev candidate, finish v0.1.3). It checks original strict PASS evidence against current committed working content with a separate HEAD-independent fingerprint. REUSE_CANDIDATE is only evidence eligibility; current coverage, environment and policy still need review. Older or invalid evidence falls back to fresh checks. Finish reviews the complete introduced commit history and rejects hidden index flags/sparse or ambiguous states before merge.

验证复用：同树且相关输入一致才跳过重复构建；环境、分支相关构建参数变化或项目要求重测时仍须执行。树不同则按影响范围重测，无法确定范围时执行全部必需检查。不会修改测试 Skill 的质量门禁。

Default: no Pull, Push, remote branch deletion, forced cleanup, or history rewriting. Existing commits are preserved. A failed post-merge test may leave the merge on the local base; the skill stops and reports recovery information. Existing repository rules and required PR/CI reviews take precedence.

## Spec Kit integration / 与 Spec Kit 配合

Keep the official Git extension for branch creation and optional stage commits. After implementing and verifying a feature or bug fix, invoke this skill explicitly. It commits remaining scoped changes if any; existing automatic commits do not need to be repeated. No Spec Kit extension or hook is required. The skill does not modify Spec Kit configuration or delete specifications.

## Validation status / 验证状态

Skill format, discovery paths and invocation conventions checked against official documentation for Codex, Antigravity and Grok Build. The unified installer command follows Vercel Skills CLI documentation. Actual installation and end-to-end execution across all three clients, shell behavior, project-specific tests, conflict recovery, linked worktrees and cleanup still require sandbox or disposable-repository testing before production use. The skill guides an agent; it is not a transactional enforcement engine.

## Attribution / 版权来源

The first skill is adapted from [obra/superpowers — finishing-a-development-branch](https://github.com/obra/superpowers/tree/main/skills/finishing-a-development-branch), Copyright (c) 2025 Jesse Vincent, MIT. Upstream SKILL.md blob: `fa8aecaf8813f1b19d19996f7957d1b0121f2d9c`.

Changes include automatic scoped commits, local-only default, stricter base identification and cleanup gates, PowerShell-compatible Git commands, and optional SDD acceptance checks.

MIT license; see [LICENSE](LICENSE). The license is also included in the individual skill directory for standalone distribution.
