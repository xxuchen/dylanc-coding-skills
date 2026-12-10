# dylanc-coding-skills

Reusable engineering skills for AI coding agents, including Git workflows, SDD, automated verification and DDD.

面向 AI Coding Agent 的可复用软件工程 Skills。每项能力独立维护、按需安装，不依赖特定 SDD 框架版本。

## Skills

| Skill | Purpose / 用途 | Status |
| --- | --- | --- |
| [finishing-a-development-branch](skills/finishing-a-development-branch/SKILL.md) | Verified local commit, merge and branch cleanup / 开发收尾：提交、合并、回归验证、删除临时分支 | v0.1.0 — initial, runtime validation pending |

## Install in Codex / 安装

In a Codex session with the skill installer available, request:

```text
$skill-installer install https://github.com/xxuchen/dylanc-coding-skills/tree/main/skills/finishing-a-development-branch
```

Restart or refresh Codex if needed. If the upstream skill with the same name is already installed, review and remove or rename the existing installation before installing this variant; do not overwrite it blindly.

For other Agent Skills-compatible clients, follow the client's documented installation procedure and copy the complete skill directory, including LICENSE. Windows PowerShell 7 and Bash are intended execution environments; actual compatibility depends on the agent and repository and has not yet been runtime-tested.

## Usage / 使用

After feature development or bug fixing, explicitly invoke:

```text
$finishing-a-development-branch
```

When the parent branch is not already reliably known, give it explicitly:

```text
$finishing-a-development-branch 将当前开发分支收尾，合并回 develop
```

Optional: after creating a feature branch, record its known parent locally (replace the examples with actual branch names):

```bash
git config --local branch.feature-example.dylanc-parent develop
```

Git does not reliably remember a feature's originating branch forever; the skill stops and asks when evidence is missing. The setting is optional and is not automatically populated by Spec Kit.

## Workflow / 工作流程

1. Inspect Git state, confirm parent and change scope / 检查仓库状态、父分支与变更范围。
2. Review acceptance criteria and commit scoped changes, if needed / 核对验收条件，按范围提交剩余变更。
3. Verify the committed feature tree / 对已提交代码执行测试验证。
4. Merge locally into the confirmed parent / 本地合并回确认后的父分支。
5. Verify the merged tree / 执行合并后回归验证。
6. Safely delete the temporary local branch and clean up eligible worktrees / 安全删除临时分支，按权限清理 Worktree。

Default: no Pull, Push, remote branch deletion, forced cleanup, or history rewriting. Existing commits are preserved. A failed post-merge test may leave the merge on the local base; the skill stops and reports recovery information. Existing repository rules and required PR/CI reviews take precedence.

## Spec Kit integration / 与 Spec Kit 配合

Keep the official Git extension for branch creation and optional stage commits. After implementing and verifying a feature or bug fix, invoke this skill explicitly. It commits remaining scoped changes if any; existing automatic commits do not need to be repeated. No Spec Kit extension or hook is required. The skill does not modify Spec Kit configuration or delete specifications.

## Validation status / 验证状态

Initial release: instruction-level review only. Windows/Codex execution, project-specific test commands, conflict recovery, linked worktrees and branch cleanup require sandbox or disposable-repository testing before production use. The skill guides an agent; it is not a transactional enforcement engine.

## Attribution / 版权来源

The first skill is adapted from [obra/superpowers — finishing-a-development-branch](https://github.com/obra/superpowers/tree/main/skills/finishing-a-development-branch), Copyright (c) 2025 Jesse Vincent, MIT. Upstream SKILL.md blob: `fa8aecaf8813f1b19d19996f7957d1b0121f2d9c`.

Changes include automatic scoped commits, local-only default, stricter base identification and cleanup gates, PowerShell-compatible Git commands, and optional SDD acceptance checks.

MIT license; see [LICENSE](LICENSE). The license is also included in the individual skill directory for standalone distribution.
