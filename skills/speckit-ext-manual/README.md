# speckit-ext-manual (0.1.0-dev)

Development preview. Acceptance baseline: [170 functional requirements](references/requirements.md). The Agent performs semantic work and live verification; bundled Python helper handles deterministic source operations. No claim of full acceptance until tested on actual projects and clients.

## Install and use

After this branch is reviewed and merged, use:
~~~powershell
npx skills add xxuchen/dylanc-coding-skills --skill speckit-ext-manual -g -a codex antigravity
~~~
For project installation use -p instead of -g; for Grok terminal use -a grok if needed. Codex: $speckit-ext-manual init; Antigravity/Grok: /speckit-ext-manual init where registered. Use $speckit-ext-manual spec=023-order-export after testing. Upgrade with npx skills update speckit-ext-manual -g; uninstall with npx skills remove speckit-ext-manual -g (omit -g for project removal). Verify installation path and version. For current branch testing, copy the entire skill directory from a checked-out branch into the actual agent skill directory. Never install unreviewed remote scripts.

## Helpers

Python 3.10+, Git recommended. From the target project:
~~~text
python <installed-skill>/scripts/manual.py init
python <installed-skill>/scripts/manual.py status
python <installed-skill>/scripts/manual.py diff
python <installed-skill>/scripts/manual.py apply --plan reviewed-plan.json
python <installed-skill>/scripts/manual.py check
python <installed-skill>/scripts/manual.py export --format md --id order-create-zh
~~~
The helper never interprets business requirements or executes browser steps. The Agent follows workflow.md for those tasks. Import, generation, rebuild and update are Agent commands; apply accepts explicitly reviewed JSON changes. See assets/change-plan.example.json and assets/evidence.example.json. A structural check cannot independently verify live evidence; export requires per-chapter evidence and an explicit review decision, and the Agent must inspect evidence authenticity. Do not commit private runtime artifacts.

Spec Kit extension adapter is optional, separately installed and disabled by default; consult its README. Runtime installation and multi-client validation pending.
