---
name: speckit-ext-git-finish
description: Finish a verified development branch by reviewing and committing scoped changes, merging locally into its confirmed parent, running regression tests, and safely deleting the temporary branch. Use when the user explicitly asks to finish a feature, optimization, or bug fix, including Spec Kit work.
---

# Finishing a Development Branch

Version: 0.1.3

Adapted from [Superpowers](https://github.com/obra/superpowers/tree/main/skills/finishing-a-development-branch) by Jesse Vincent (MIT). Upstream SKILL.md blob: fa8aecaf8813f1b19d19996f7957d1b0121f2d9c. See LICENSE in this directory.

## Contract

An explicit request to finish authorizes the normal **local-only** flow: scoped commit, merge into the confirmed parent, regression tests, and safe deletion of the temporary local branch. No routine menu or additional confirmation is needed when all gates pass. Stop for ambiguity, unsafe state, policy restrictions, or failed commands.

Preserve feature commits, specifications, tests, and other in-scope deliverables. Respect repository AGENTS.md, contribution rules, branch protection and required review/CI. If a PR is required, stop and explain the required workflow. This skill does not push, pull, fetch, create PRs, delete remote branches, rewrite history, or change Spec Kit internals. Never bypass hooks, force-delete, force-push, reset --hard, clean untracked files, or stash unrelated work automatically.

Use native shell syntax; Git commands below work in PowerShell 7 and Bash. Execute each command separately and check its exit status immediately (PowerShell: $LASTEXITCODE; Bash: $?). Do not execute placeholders literally. A nonzero exit is a stop unless the command's documented nonzero result is explicitly handled. Recheck state after each mutation. Never run Git mutations concurrently.

## 1. Inspect repository and resolve the parent

Run these read-only checks:

    git rev-parse --show-toplevel
    git rev-parse --absolute-git-dir
    git rev-parse --path-format=absolute --git-common-dir
    git branch --show-current
    git -c core.fsmonitor=false status --porcelain=v1 --untracked-files=all
    git ls-files -v -z
    git ls-files --stage -z
    git worktree list --porcelain
    git log -5 --oneline

Capture absolute paths, current branch and HEAD SHA. Use NUL-delimited index output (parse as records, not whitespace-separated paths). Stop on any lowercase ls-files -v tag (assume-unchanged), S/s (skip-worktree), unmerged index stages, sparse checkout, or unsupported index state. Check `git config --bool core.sparseCheckout` (unset is normal). For submodules verify actual recursive worktree state and inputs; if unable, stop. Never silently clear index flags or expand sparse checkout. Repeat index and fsmonitor-disabled status checks on source and target before verification, merge and cleanup, and after hooks. Ordinary status alone is insufficient. Inspect git status for merge, rebase, cherry-pick, revert, bisect or other unfinished operations. Stop for detached HEAD, unresolved conflicts, or an ongoing operation. If not on a confirmed temporary feature branch, stop; never delete a long-lived or protected branch.

Determine the actual branch from which the feature was created. Accept the explicit target supplied by the user, reliable recorded branch-creation metadata, or unambiguous evidence from the current development session. Optionally read a locally recorded parent with:

    git config --local --get "branch.<feature>.dylanc-parent"

A missing key is expected and is not an error. A conflicting key, contradictory evidence or uncertain target requires user confirmation. Upstream tracking, merge-base, reflogs, branch names, and the default branch can help investigate but do not alone prove the parent. Never guess main or develop. Verify the target exists as a local branch and differs from the source:

    git show-ref --verify refs/heads/<base>
    git log --oneline <base>..<feature>
    git diff --stat <base>...<feature>

Check branch-creation evidence, intended scope, and whether feature deletion would disrupt known dependent branches or worktrees. If the base is checked out in another worktree, use that worktree only if its ownership, path, clean status and suitability are clear. Never change an unrelated dirty workspace. If ownership or safety is unclear, stop before merging.

## 2. Establish scope and acceptance gates

Read relevant repository instructions, requirements, acceptance criteria, and the current diff. For Spec Kit, locate the actual feature or bug artifacts from project context; check required tasks and acceptance criteria. Preserve them. Do not treat a checkbox or implementation status as proof of verification. If required work is incomplete, stop.

Audit the complete committed branch scope even if the working tree is clean or Spec Kit already committed. Pin confirmed base/source SHAs and inspect:

    git log --format=oneline <base>..<feature>
    git diff --name-status <base>...<feature> --
    git diff --no-ext-diff <base>...<feature> --
    git log --format=fuller --name-status <base>..<feature>

Review actual patches of introduced commits (including each parent of merge commits using git show -m --no-ext-diff <commit>), not just their summaries or the net diff. Include reverted or deleted files in history review, since merging preserves history. Stop for unrelated, unapproved or sensitive history; do not rewrite it or print secrets. If already merged on re-entry, inspect the recorded original feature range/base instead of assuming an empty range is approved; stop if provenance is insufficient. Repeat the committed-scope review after new commits/hooks and whenever base/source refs change before merge; if the target advances, reassess scope and acceptance gates.

Inspect both unstaged and staged changes and all relevant untracked files:

    git diff --stat
    git diff
    git diff --cached --stat
    git diff --cached
    git status --porcelain=v1 --untracked-files=all

Include only changes demonstrably belonging to this task. Inspect untracked file contents before staging. Reject secrets, credentials, local environment files, generated clutter and unrelated changes. Stop if scope is ambiguous or any unrelated tracked/untracked change would make switching unsafe. Do not use git add . or git add -A over the repository. Do not unstage or modify unrelated files. If sensitive material is already committed on the feature branch, stop and report privately without reproducing secrets.

Identify the project-defined build, lint, unit, integration, end-to-end and acceptance commands relevant to the change and any mandatory full suite. For an application change requiring real frontend/backend or database validation, use the project's supported test environment, never live production data or external side effects without authorization. If mandatory verification is unavailable, fails or cannot be evidenced, stop. Do not invent passing results or replace actual checks with a review of code. For documentation-only changes use project-defined documentation checks or an appropriate explicit validation; report their actual scope. Capture commands, results and relevant acceptance criteria.

## 3. Commit the scoped changes

If the work is already committed and the workspace is clean, skip creating another commit; still inspect the feature's commit range and satisfy all applicable verification gates using the evidence rules below.

Otherwise, stage exact in-scope paths only (including intended removals). For a rename, include both old and new paths as appropriate. Use a separate command per path if needed:

    git add -- <reviewed-path>
    git diff --cached --check
    git diff --cached --stat
    git diff --cached

Confirm staged changes contain the intended scope and no unrelated or sensitive changes. Generate a concise Conventional Commit message grounded in the actual diff, such as fix: 修复导出文件编码. Follow repository language conventions; default to Chinese description if unspecified.

    git commit -m "<reviewed-message>"
    git status --porcelain=v1 --untracked-files=all
    git rev-parse HEAD

If there is no staged change, skip the empty commit. Never amend automatically. Check actual commit content and ensure the workspace is clean. Hooks may modify files or reject the commit; stop on failure or unexpected changes.

### 3.1 Verify the committed feature tree once

Capture the actual feature commit and its Git tree (quote revision expressions in PowerShell and Bash):

    git rev-parse HEAD
    git rev-parse "HEAD^{tree}"
    git status --porcelain=v1 --untracked-files=all

For each applicable acceptance gate from step 2, record the commit SHA, tree SHA, exact command, exit code, result, coverage/scope and evidence location; also record relevant execution context without exposing secrets (toolchain, dependency resolution, configuration, test environment, worktree and branch/commit-dependent inputs where applicable).

Default: execute required checks once on the committed feature tree before merge. Reuse a prior successful check only when actual evidence establishes that it tested the same tracked tree and equivalent relevant inputs and covers the current mandatory gate. A different commit SHA alone does not invalidate tree-based evidence. A pre-commit result is eligible only if reliable evidence proves the tested source snapshot exactly matches the committed tree, including the effects of staging and commit hooks. If that identity cannot be established, run the check on the committed tree.

### 3.2 Optional bridge to speckit-ext-test

If compatible speckit-ext-test (v0.4.2-dev or later supporting reuse-check) is already installed, identify its trusted installed verify.py and the exact original acceptance run ID and target from the current task. Inspect newer matching results; never cherry-pick a stale PASS over an unresolved FAIL/BLOCKED. After the scoped commit and clean/index checks, invoke its read-only command:

    python "<installed-test-skill>/scripts/verify.py" reuse-check --root "<project-root>" --run-id "<exact-run-id>"

Use the actual Python 3.10+ launcher and paths in the current shell. No auto-install, no changes to the test skill's strict gate, no new gate.json and no execution of commands from the evidence. A zero exit with REUSE_CANDIDATE establishes content and evidence eligibility only. Confirm the returned current commit/tree still match HEAD, exact target, plan/actual job coverage and command scope satisfy each current gate, and relevant toolchain, ignored inputs, dependencies, runtime/service state, branch-dependent inputs and freshness/policy are equivalent. Record original run ID, gate digest, content fingerprint, current commit/tree and per-gate rationale. Reuse only proven covered gates; run any missing build/test (a test PASS need not include a production build). If the script is unavailable, legacy, errors, returns nonzero, or identity/scope/environment is uncertain, execute the necessary fresh checks. A known unresolved failure or blocked mandatory gate must be resolved before merge; do not reinterpret it as a pass. Never edit historical evidence or label reused evidence as a new test run.

For any other pre-existing validation evidence use the strict equivalence conditions above; when they cannot be proven, run the checks. Honor required fresh runs.

Ensure HEAD and the worktree remain unchanged and clean after the checks. Git tree identity only covers tracked content, not ignored files, generated artifacts, dependency caches, external services, actual submodule working states, or environment inputs. Verify these where relevant; do not reuse results when they differ or cannot be established as equivalent. If a test produces uncommitted artifacts, stop and report them. A failed mandatory test leaves the source branch intact; do not merge.

## 4. Merge locally

Recheck source and target refs and worktree status before mutation. Record the base SHA immediately before merge. Ensure no concurrent changes invalidated the inspected state.

- Normal repository: switch to the confirmed base in the current clean worktree.
- Linked worktree: use an existing suitable, clean base worktree if present; otherwise switch to base in the source worktree only if doing so is compatible with its management policy. Externally managed worktrees are never removed by this skill. Stop if a safe workspace cannot be established.

    git switch <base>
    git status --porcelain=v1 --untracked-files=all
    git branch --show-current

Verify the checked-out branch matches the confirmed base. Verify the source ref still matches the tested SHA. If the source is already an ancestor of the base, skip the merge but still apply the post-merge verification decision below.

Otherwise merge without rewriting feature history; use a merge commit to retain the feature boundary unless repository policy requires another non-rewriting method:

    git merge --no-ff --no-edit <feature>

If merge fails or conflicts, stop. Report current branch, conflicting paths, and pre-merge base SHA; leave the feature ref intact. Do not auto-resolve, abort, reset, or discard changes. If the user chooses to abandon the in-progress merge, git merge --abort may be appropriate after inspecting the state.

Verify there is no unfinished merge and the recorded feature SHA is reachable from the resulting base:

    git merge-base --is-ancestor <tested-feature-sha> HEAD
    git status --porcelain=v1 --untracked-files=all

### 4.1 Decide post-merge verification by tree identity

Capture the merged commit and tree:

    git rev-parse HEAD
    git rev-parse "HEAD^{tree}"
    git status --porcelain=v1 --untracked-files=all

Compare the merged tree SHA with the verified feature tree SHA from step 3.1. Use the actual Git object IDs, not branch names or commit messages.

- **Same tree:** Reuse successful pre-merge build and test evidence for the corresponding gates when relevant inputs remain equivalent and project policy permits reuse. Do not repeat builds, tests, or browser acceptance solely because the merge created a new commit. Continue to run mandatory Git safety checks. Re-execute any gate whose relevant inputs changed (including branch/commit-dependent build metadata, environment, dependencies or external state), whose evidence is insufficient, or whose policy requires a fresh post-merge run. If input equivalence is uncertain, rerun the affected checks.
- **Different tree:** Inspect the actual difference between the verified feature and merged result:

      git diff --name-status <verified-feature-sha> <merged-sha> --
      git diff --stat <verified-feature-sha> <merged-sha> --

  Identify affected components, shared dependencies, build/configuration changes, acceptance criteria and regressions. Re-execute all affected or otherwise mandatory builds and tests. Reuse an unaffected gate only when its input scope and continued validity are demonstrable. Run the full applicable verification set if the impact boundary is uncertain, shared changes are broad, or project policy requires it. Do not skip verification just because Git reported no conflicts.

Record the merged commit SHA, merged tree SHA, comparison result and each gate's disposition (EXECUTED / REUSED, with original evidence and rationale, or N/A with reason if genuinely inapplicable), actual outcomes and required coverage. Recheck that the base HEAD, tree and worktree remain unchanged and clean after verification. On failure or unresolved mandatory gate, stop and leave the source ref and worktrees in place. The base may already contain a local merge; report this clearly, including the pre-merge SHA. Never claim rollback or automatically rewrite the base. Require a clean merged tree with all applicable verification gates satisfied before cleanup.

## 5. Clean up safely

Only after verification passes, confirm that the source ref still equals the tested feature SHA, the base still equals the tested merge SHA, the feature SHA is reachable from the confirmed base, and deletion will not remove a branch checked out elsewhere or break a known dependent workflow.

For a normal repository there is no worktree cleanup. For a linked worktree, remove it only if its ownership by this workflow is established independently of its directory name, it is clean, it is not the current working directory, and the user authorized that cleanup. Recheck its status immediately before removal. Never force removal or prune unrelated worktrees. Preserve external or uncertain worktrees. If the source remains checked out in one, defer branch deletion and report why.

From the confirmed clean base worktree:

    git branch -d -- <feature>

Check exit status. Never use -D to work around a refusal. Verify the branch no longer exists, HEAD is still on the intended base, the tested feature SHA is reachable, and git status is clean. Do not delete specs or remote refs. If any gate fails, report partial completion and preserve the remaining work.

## 6. Report

Use concise language matching the user. Report source and target branches, feature and resulting base commit/tree SHAs, tree equality, committed-scope and index review, branch deletion and worktree status, and whether anything was pushed (normally no). For each pre/post-merge gate, show check/command, disposition EXECUTED / REUSED / N/A / BLOCKED / FAILED, actual outcome, evidence/run ID and why it ran or was reused (including missing evidence or changed inputs); distinguish an original PASS from a fresh execution. Do not classify an uncovered check as reused. Distinguish completed, blocked, failed and deferred actions. Never report a successful test, merge or cleanup without evidence.

## Recovery and repeat invocation

On re-entry inspect actual Git state before proceeding. If a merge is in progress, stop. If the feature is already committed, skip duplicate commits. If the feature is still present and already merged, establish valid feature evidence and apply the same tree/input comparison and post-merge gates before safe cleanup with a confirmed source. If prior evidence cannot be recovered reliably, execute the required checks rather than assuming they passed. If the feature no longer exists, report the verified state rather than treating the current base as a feature. Do not infer previous success merely from missing refs.

## Non-goals

This is an Agent Skill (Markdown instructions), not a deterministic Git transaction or CI system. It cannot prove total functional correctness, automatically recover every failure, or override host approval and repository permissions. It does not require Spec Kit, a particular Spec Kit version, Bash-only scripts, or extra dependencies beyond Git and the project's own verification tools.
