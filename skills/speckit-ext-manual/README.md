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
Additional maintenance operations:
~~~text
python <installed-skill>/scripts/manual.py history
python <installed-skill>/scripts/manual.py orphan-assets
python <installed-skill>/scripts/manual.py prune-assets --plan reviewed-assets.json
python <installed-skill>/scripts/manual.py export --format md --format html
~~~
Initialization probes tool versions and Chromium launch, classifying required/optional tools as INSTALLED, MISSING or UNUSABLE. Check writes internal Markdown and JSON quality reports under .specify/manual/reports. Export uses configured formats when omitted. An unchanged update is a no-op. Asset pruning requires a reviewed JSON object with approved=true and assets mapping each relative asset path to its expected SHA-256; only unreferenced assets are quarantined under .specify/manual/quarantine for recovery.

The helper never interprets business requirements or executes browser steps. The Agent follows workflow.md for those tasks. Import, generation, rebuild and update are Agent commands; apply accepts explicitly reviewed JSON changes. See assets/change-plan.example.json and assets/evidence.example.json. A structural check cannot independently verify live evidence; export requires per-chapter evidence and an explicit review decision, and the Agent must inspect evidence authenticity. Do not commit private runtime artifacts.

Spec Kit extension adapter is optional, separately installed and disabled by default; consult its README. Runtime installation and multi-client validation pending.

## Real browser capture

Install Python Playwright and Chromium only if this project does not already have a compatible browser runner:
~~~powershell
python -m pip install playwright
python -m playwright install chromium
~~~
Review the project's actual non-production endpoints, scope and mask selectors; fill assets/walkthrough.example.json with actual locators and executable assertions. Execute:
~~~powershell
python <installed-skill>/scripts/capture.py --plan <reviewed-walkthrough.json>
~~~
The helper captures real screenshots under .specify/manual/runs/<run-id> and records actual step results. It does not start the app, provision data, clean up business records, or certify screenshot privacy. Review the output visually and copy only sanitized screenshots to assets. Existing project Playwright may be used instead. Secrets belong in environment variables, not JSON. Optional project config fields:
~~~json
{
  "runtime": {
    "base_url": "http://127.0.0.1:8080",
    "accounts": {
      "customer": {
        "username_env": "MANUAL_CUSTOMER_USER",
        "password_env": "MANUAL_CUSTOMER_PASSWORD"
      }
    }
  },
  "mask_selectors": ["#customer-phone", "[data-private]"]
}
~~~
A walkthrough may omit base_url and use the project value. The fill_account action accepts field=username or password and reads the selected role's environment variable. The browser masks password and credential inputs, marked sensitive elements, configured matching selectors and text patterns, and explicit per-step selectors. This baseline does not replace visual privacy review. For dev targets other than loopback, mark the actual remote development endpoint reviewed; no separate test environment is required.

For evidence: run manual.py snapshot, hash the real runtime artifacts, record per-chapter evidence in .specify/manual/evidence/<id>.json. The helper checks metadata, hashes and snapshot but cannot prove semantic accuracy or independent review; the Agent must audit the artifacts before marking them PASS.

## Import, annotation and delivery archive

- Import preparation: python <installed-skill>/scripts/import_manual.py --source <existing-document>. Supported sources: Markdown, DOCX/HTML via Pandoc, PDF text via pdftotext. Review draft and original under .specify/manual/imports; PDF layout and image fidelity remain manual.
- Screenshot annotation: install Pillow if needed, run python <installed-skill>/scripts/annotate.py --source <reviewed.png> --target <new.png> --marks <rectangles.json>. Marks are x,y,width,height; original is preserved. Review annotated result visually.
- Export ZIP: add --package to manual.py export. Exported files remain pending render review. Evidence JSON must bind all referenced asset hashes; changed screenshots invalidate the gate.
- Do not commit .specify/manual/evidence, runs, imports, temporary plans or generated dist unless explicitly reviewed and intended for distribution. Keep credentials in environment variables.

## Reviewed import and delivery checks

- Import preparation preserves the source and produces a draft. To register reviewed chapters, invoke import_manual.py --commit-plan <plan.json>. The plan uses reviewed=true, draft (relative to .specify/manual), draft_sha256 and chapters (id, entry, first_line, last_line, optional reviewed_markdown). Normalize and review images separately. Existing chapter IDs are never overwritten.
- Markdown export includes numbered chapter headings, clickable contents, customer-facing release and revision tables. Use ATX headings and root-relative chapters/<id>.md#<heading-anchor> links; ASCII explicit heading IDs are recommended for stable links. Converted formats use Pandoc heading attributes. --format site exports a standalone index.html suitable for static hosting after render review; it does not publish externally.
- Optional config: required_sections (heading titles), blocked_hosts (host/domain suffixes), required_review_checks (names that must be PASS in evidence.review_checks), include_modules, exclude_modules, exclude_roles. Scope filters apply to source writes and check/export CLI; Agent must use them in feature discovery and generation. An empty selected scope blocks export. URL and credential checks are heuristic; public external links still require reviewed validation. No automated external URL fetching.
- Customer-facing revision history deliberately excludes internal commit IDs and internal change reasons. Export still requires a separate real runtime evidence review.

## speckit-ext-test v0.4.0 integration

See [test evidence integration](references/test-integration.md). Explicitly run the test Skill, then bind the existing PASS with `manual.py test-bind --run-id <id> --target <exact target>` before writing manuals. Use `test-check` to revalidate. For test-backed delivery, record each chapter's `test_binding` and use `--test-run` / `--test-target` with `check` and `export`. The optional hook never runs the test Skill. Initialize manual config before explicit test acceptance. The adapter requires the dedicated default `docs/manuals` source and a delivery subdirectory; unsupported layouts block test-backed delivery. Standalone manual verification remains available subject to policy.

## Maintenance and recovery

See [maintenance and recovery](references/maintenance.md) for protected human blocks, logical chapter migrations, Git history comparison/restoration and resumable chapter application with internal journals. Scope rules apply to writes and delivery; check/export support `--spec`. Git restore supports reviewed historical raster images and TXT/CSV/JSON/PDF attachments, recovered to immutable paths; unsupported resources require separate review. Browser replay and full-run logging remain outside the batch helper.

## Reviewed delivery profiles and operation evidence

See [delivery and review](references/delivery-and-review.md) for template profiles, reviewed image import/recovery, sensitive_patterns and mask_text_patterns, external-link review, operation-level evidence and format-level resume. Strict operation review is enabled by default. Existing capture reports without snapshot metadata must be recreated. Customer delivery always requires semantic and render review; standalone native JUnit evidence is available for reviewed non-Web scopes; actual customer template rendering and client acceptance remain pending.

## Full workflow checkpoint and document layout

See [workflow-resume.md](references/workflow-resume.md) and [delivery-and-review.md](references/delivery-and-review.md). The reviewed workflow journal and SPECKIT_MANUAL_RUN_ID correlate stage and command records. Pillow is required for raster document validation, python-docx for configured Word page styling, and pypdf for PDF structural checks. PDF conversion requires the configured engine and fonts. Native non-Web operation mappings support reviewed upstream JUnit evidence or explicit standalone `native_capture.py` runs. Historical supported raster images and TXT/CSV/JSON/PDF attachments can be restored without overwriting shared assets. Full customer render and actual client acceptance remain mandatory.

Before handoff, use `delivery_review.py --check <manifest>` for every requested output format. Resumed exports retain a separate manifest and SHA-256 for each format. A later frozen upstream run for the same exact test target or effective manual policy change invalidates an earlier binding. Existing preview bindings/manifests without the new integrity fields must be recreated with current inputs; never rewrite historical evidence to bypass the gate.

## Optional post-test continuation (preview)

See [post-test handoff](references/post-test-handoff.md) and companion [test PR #2](https://github.com/xxuchen/dylanc-coding-skills/pull/2). Both project-local `auto` and `post_test_auto` must be true, with exact `post_test_targets` mapping configured before explicit acceptance. Default off. The implementation hook defers; the compatible test Agent continues only after strict PASS and cleanup. Actual client continuation is pending verification. No automatic test execution, install, Git finish, or publication.
