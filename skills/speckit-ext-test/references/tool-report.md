# Tool-first reporting (init and doctor)

## Required order

1. Read the project rules and run read-only inventory. Use assets/tool-catalog.json as the canonical candidate list; setup.py inventory returns the full catalog with PATH hints and detected stack applicability hints. Review actual manifests, wrappers, package resolution, local installation paths and versions. For other stacks add their native tools; do not guess.
2. Immediately send the user a concise tool table BEFORE writing config, installing dependencies, starting services or running project smoke tests. If Python/Git or discovery fails, show at least the catalog and mark unverified items unknown; do not hide the checklist. Do not delay this output until the end. Where the client supports only a final reply, put the table at the very beginning.
3. Continue existing init/doctor workflow, respecting project permissions. Never install optional or alternative tools merely because listed.
4. Begin the final response with the refreshed tool table, then project status. Include all rows, even if blocked. Never collapse missing tools into a generic "10 probes passed".

## Row selection

Always include all base and cross-cutting catalog rows; include every candidate row for detected stack(s), including optional tools and unselected alternatives. For Maven vs Gradle include both when JVM is detected, clearly indicating the unused alternative. For unknown stacks show base/cross rows and relevant discovered tools; mark unresolved applicability. Add project-specific tools, browsers, clients and alternatives discovered outside the catalog. Group only true equivalents if each named candidate's status is still explicit. For multi-module projects identify module or scope where different. Do not print unrelated language ecosystems unless their applicability is unresolved and relevant.

## Table format (Chinese by default)

| 工具/组件 | 要求 | 安装状态 | 版本/依据 | 本次操作 |
| --- | --- | --- | --- | --- |
| Git | 必须 | 已安装 | actual version | 复用 |
| Python | 必须 | 未确认 | PATH hit only | 待验证 |
| Playwright | 按项目必需/候选 | 未安装 | inspected module resolution | 待安装 |
| k6 | 按需 | 未确认 | PATH miss only | 暂不安装 |
| JMeter | 可替代 | 已安装 | actual version | 备用 |

Example values above are illustrative only. Requirements: 必须 / 按项目必需 / 按需 / 可替代 / 不适用 / 待确认. Installation: 已安装 / 未安装 / 未确认 / 不适用. A real installed but incompatible tool is 已安装（不可用） with reason. For tools installed during this init, show final 已安装 and 本次新装; pre-existing tools use 复用 or 已存在. State if an install attempt failed or was blocked. For inapplicable tools installation may still be known; show actual status if checked, otherwise 不适用（未检查）. An alternative not selected is not a missing mandatory requirement. Use exact version when verified; otherwise mark unknown, never guess.

A PATH hit is discovery only, not proof of runnable compatible version. A PATH miss is not proof of absence (wrappers, user dirs, project-local packages, browser caches, etc.). A declared dependency alone is not proof of resolution. Use trusted read-only checks: executable version, existing wrapper, resolved local dependencies, installed browser executable or launch as permitted. Avoid commands that download or alter project during discovery. If evidence cannot establish presence/absence, use 未确认. Do not use smoke success for unrelated tools. Keep secret values out of output.

## After the table

- 工具就绪: READY/BLOCKED, list missing mandatory tools or unverified required tooling.
- 项目情况: stack, configuration changes, actual smoke checks, development profile and actual component/service availability (real UI/API/DB independently), blockers and next actions. Overall init readiness READY only with all existing mandatory conditions; otherwise BLOCKED. Never claim feature acceptance from init/doctor.
- Keep mutation/coverage smoke metrics separate from feature acceptance gates. Do not relax gates. Do not block because development and testing share a database/configuration or because there is no isolation approval. Report actual failed/unverified connectivity or unsafe operation specifically. Use existing development configuration by default. Keep tool readiness independent of service readiness; feature acceptance remains separate.

No mandatory new package or test framework is introduced by this catalog; it enumerates alternatives and cross-cutting candidates already used in the verification workflow. The catalog is a checklist, not an installer or compatibility certification.
