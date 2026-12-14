# Real-project and client acceptance protocol

This protocol preserves FR-001–FR-170 unchanged. A fixture, a written instruction, a passing helper test, or an installation directory alone cannot establish full acceptance. Record actual execution on the exact reviewed revision. Never copy the example review data as a PASS.

## Required environments

- A disposable or approved non-production Web project with at least two modules, two roles with different permissions, a multi-step business flow, a safe resettable database, and a feature change with new/modified/removed user-visible behavior.
- A non-Web project with a real project-owned command, independent assertions and a native JUnit report.
- Windows, Linux and macOS helper/document environments, plus actual Codex, Antigravity and Grok Build sessions on supported operating systems. Record actual client, version, installation directory, invocation syntax and logs; do not assume that each client supports every OS.
- A reviewed customer Word template, fonts, PDF engine and target renderer. Use synthetic demonstration data, never production customer data or secrets.

## Scenario matrix

| Scenario | Requirements | Actual exercise and acceptance evidence |
|---|---|---|
| AT-01 environment | FR-001–007 | Initialize twice; inspect actual tool inventory, pre-existing manual discovery, imports of MD/DOCX/PDF, template/hash and source preservation; missing dependencies must block applicable operations. |
| AT-02 impact analysis | FR-008–017 | Compare actual approved Spec and base/head; identify affected UI, flows, roles, chapters; legacy project without Spec; no-impact and ambiguous cases; compare impact list against independent feature inventory. |
| AT-03 generation | FR-018–034 | Generate single function, module, cross-module, full system and role-specific manuals in Chinese and English; independent reviewer checks each business rule, menu, step, fields, outcomes, errors and numbering against real project. |
| AT-04 incremental | FR-035–050 | Develop a feature change; add, edit, remove and rename chapters; update cross-module references, roles and screenshots; retain unrelated file hashes and protected human blocks; no-impact refactor must preserve bytes; ambiguous changes must remain pending. |
| AT-05 runtime | FR-051–068 | Start approved services, use two separate real roles, prepare and clean only run-owned records; perform real business operations and assertions; capture full/region/list/dialog/form/detail images; check masks, resolution, labels, mapping and reused screenshots visually; quarantine only unreferenced assets. |
| AT-06 quality | FR-069–087 | Independent review against Spec, actual UI, permissions and business rules; inject broken link, stale screenshot, secret, missing chapter, failed assertion, malformed evidence and tampered output; validate PASS/FAIL/PARTIAL/BLOCKED; never accept a pre-action assertion as proof of a later action. |
| AT-07 assets | FR-088–102 | Verify registry uniqueness, module/role/spec/route/image mapping, revision and commit references; query/compare/restore historical text and images/attachments without overwriting shared assets; review duplicate and retired chapter candidates. |
| AT-08 delivery | FR-103–120 | Export all five formats, selected module(s), full system, role and language; inspect final Word/PDF/HTML in actual target renderers; compare requested link destinations, text, fonts, cover, image sizing, footer, watermark, page numbers, revision and ZIP contents; internal evidence excluded; recheck final review immediately before handoff. |
| AT-09 integration | FR-121–134 | Actual Spec Kit extension install and Hook registration; exercise disabled/enabled and excluded Spec; missing/failed/superseded test gate blocks; explicitly run speckit-ext-test and bind current PASS; exercise post-test manual workflow and Git finish on disposable feature branch; verify pre/post-merge project gates and exact staged scope. FR-124 uses opt-in post-test continuation with companion PR #2; actually exercise the same-turn automatic continuation, disabled scopes, FAIL/BLOCKED, duplicate claim and interruption in each client. No automatic Git finish. |
| AT-10 commands | FR-135–145 | In each actual client invoke init, default, generate, update, rebuild, check, export, import, status, diff and help; compare actual command result, exit status, project files, stdout and evidence. |
| AT-11 recovery/config | FR-146–160 | Test global/project precedence, scope, language, formats, custom path/template and role configuration; inject failure in application/export and resume same reviewed plan; verify output manifests, logs, cleanup, unchanged original, completed item hashes and pending summary; changed effective config or input blocks resume. |
| AT-12 distribution | FR-161–170 | In isolated projects and client profiles, install this exact branch revision, discover/execute Skill, upgrade and uninstall project/global copies, verify no other Skill is removed; test find-skills and supported installer with actual version; record GitHub distribution and OS matrix. Do not use default main installation to test this unmerged branch. |

## Client and Git integration

Do not modify users' existing installed skills during acceptance. Use isolated worktrees/profiles where possible. Record the exact supported installer options and actual discovery location rather than relying on README examples alone. Check that each client really loads SKILL.md and bundled scripts. Record explicit Skill invocation and actual generated artifacts.

Before initial test acceptance, review project ignore rules for local-only evidence/logs/imports/delivery. Keep customer-approved manual source and safe assets under version control. Never stage private runtime artifacts. Git ignore rules do not affect previously tracked files; inspect Git status and tracked paths. If evidence is not excluded and the branch cannot be made clean safely, stop rather than deleting or staging private records.

Manual test binding and final review must be valid at the pre-handoff snapshot. Git finish is explicit, performs its own required pre/post-merge project verification, and must respect repository PR policy. A changed HEAD or source may require a fresh explicit test acceptance under project policy; Git finish may not implicitly invoke speckit-ext-test. No automatic merge while a required gate is missing.

## Evidence records

For every FR record: requirement ID, scenario ID, exact source revision, platform/client version, input identity/hash, actual command(s), output artifact path/hash, expected and actual outcomes, reviewer, date, status and remaining blocker. A scenario may cover several FRs only if individual evidence is mapped for each. Separate mechanical CI, static review, synthetic business fixture, real application and real client results. PASS requires the relevant real evidence and applicable negative-path checks; use BLOCKED or PARTIAL for missing scope. Release requires all 170 individually accepted on the release candidate, no unresolved critical defects, complete required CI and actual client/project evidence.

No actual external client or customer environment was executed while writing this protocol.
