---
name: speckit-ext-show
description: Explicitly list the current Spec Kit project's feature specifications and bugs with actual fix records, or generate an offline HTML inventory. Use when the user asks to show, list, inventory, or export Spec Kit specs and fixed bugs.
---

# Spec Kit成果清单查询

Version: 1.0.0

Run only when the user explicitly requests this Skill or asks to list/show/export the project's Spec Kit requirements or fixed bugs. The Skill is read-only with respect to source artifacts and business code. HTML report generation writes only to the configured report directory.

## Command contract

Use the current project working directory. Supported commands:

- `speckit show`: all valid requirements followed by bugs with actual fix records.
- `speckit show spec`: requirements only.
- `speckit show bug`: bugs with actual fix records only.
- `speckit show html`: generate the complete offline HTML inventory and open it in the default browser.

Optional HTML arguments:

- `--no-open`: generate without launching a browser.
- `--output-dir <directory>`: override the report output directory.

All result rows have exactly three fields: 类型、ID、描述. Preserve the actual directory name as ID. Requirements are sorted before bugs; IDs are sorted within each type.

## Execution

1. Confirm the current working directory is the target project. Never switch to another project based on a guessed path.
2. Prefer the installed `speckit` command when available.
3. If the command is not registered, locate this Skill's own installed directory from the loaded Skill source and resolve `scripts/speckit-show.ps1` relative to that directory. Do not guess a global installation path.
4. Execute the same PowerShell 7 script used by the CLI:
   
   ~~~powershell
   pwsh -NoProfile -File "<resolved-skill-directory>/scripts/speckit-show.ps1" show
   pwsh -NoProfile -File "<resolved-skill-directory>/scripts/speckit-show.ps1" show spec
   pwsh -NoProfile -File "<resolved-skill-directory>/scripts/speckit-show.ps1" show bug
   pwsh -NoProfile -File "<resolved-skill-directory>/scripts/speckit-show.ps1" show html
   ~~~

5. Pass through the actual command output and warnings. Do not reconstruct the inventory independently or report unverified counts.
6. If PowerShell 7 or the script is unavailable, report the exact prerequisite and provide the Windows installation command from this Skill's README. Do not claim the query succeeded.

## Data recognition rules

### Requirements

Read only direct child directories under the project's `specs/` directory. A requirement is eligible when its directory contains a readable, non-empty `spec.md`. Extract the first Markdown H1 as the description. If no H1 exists, the CLI may use the first meaningful paragraph and must emit a warning. Missing, empty or unrecognizable files are excluded with a warning.

### Bugs

Read only direct child directories under `.specify/bugs/<slug>/`. A bug is eligible only when `fix.md` contains a recognizable actual repair record. `assessment.md` alone is analysis and must never count. A planned solution or placeholder-only fix record must be excluded. Prefer the problem description in `fix.md`; use `assessment.md` only as a fallback for the description. `test.md` is verification evidence and does not independently create a Bug row.

Never infer a requirement or bug from Git commits, branch names, issue titles, source-code changes, AI guesses or unrelated directories. Never fabricate an ID or description. The CLI owns parsing and filtering; do not override its result based on an agent's opinion.

## Safety and output

- Do not modify application code, original Spec files, Bug artifacts, Spec Kit configuration or Git state.
- The only generated file is the HTML report under the configured report directory.
- Do not access the network. HTML uses inline CSS and contains no external resources.
- Do not include additional result columns, inferred status, commit information or speculative metadata.
- Report missing directories, malformed artifacts and skipped analysis-only bugs exactly as warnings.
- Empty projects must show an explicit no-records result.
- Do not install, upgrade, uninstall, commit, push, merge or delete anything unless the user separately requests that operation.

## Report directory

Default: `.specify/reports/speckit-ext-show/index.html`.

Optional project configuration at `.specify/speckit-ext-show.json`:

~~~json
{
  "reportDirectory": "docs/reports/speckit-ext-show"
}
~~~

A command-line `--output-dir` value takes precedence over project configuration. Relative paths resolve from the project root. The generated HTML contains the same three-column inventory as the terminal query.
