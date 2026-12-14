# Delivery profiles, assets and reviewed operations

## Reviewed import and history recovery

Run import_manual.py --source first. The original and draft stay internal. Local Markdown image references and extracted DOCX media are staged as review candidates; PDF image extraction additionally uses pdfimages when available. Review conversion losses, image content, position and privacy. In the existing --commit-plan JSON include approved_images as a mapping from exact candidate keys to their SHA-256, and image_privacy_reviewed=true. Map extracted PDF images into reviewed_markdown explicitly. Only reviewed supported raster images are added to content-addressed assets/reviewed paths together with chapter writes. Remote, unsupported, ambiguous or missing images block import. Scanned PDF OCR and complex layout reconstruction remain Agent/manual review tasks. Install Pillow for full decoding; the helper checks signatures when Pillow is absent.

maintenance.py compare now lists historical image hashes, current hashes and proposed paths. Restore requires the unchanged comparison, approved=true and reason; when recovering changed/missing images also set restore_assets=true and image_privacy_reviewed=true after reviewing the old images. Historical image bytes are copied to immutable paths and the restored chapter references them. Shared current images are never overwritten. Reviewed UTF-8 TXT/CSV/JSON and PDF attachments can also be recovered with attachment_privacy_reviewed=true. Unsupported asset types and protected human blocks requiring link edits still need separate review. Revalidate restored chapters.

## Customer templates

Configure template_profile and template_profiles in the manual config before testing/binding. Example:

    {
      "template_profile": "customer",
      "template_profiles": {
        "customer": {
          "reviewed": true,
          "title": "Customer operation manual",
          "subtitle": "Release 1.0",
          "author": "Delivery team",
          "lang": "zh-CN",
          "logo": {"path": "docs/templates/logo.png", "sha256": "<actual SHA-256>"},
          "reference_doc": {"path": "docs/templates/customer.docx", "sha256": "<actual SHA-256>"},
          "html_css": {"path": "docs/templates/customer.css", "sha256": "<actual SHA-256>"},
          "html_template": {"path": "docs/templates/customer.html", "sha256": "<actual SHA-256>"},
          "pdf_template": {"path": "docs/templates/customer.tex", "sha256": "<actual SHA-256>"},
          "pdf_mainfont": "Noto Sans CJK SC",
          "pdf_geometry": "margin=20mm"
        }
      }
    }

Only include the fields actually needed. Paths must be reviewed project-local files; hash drift blocks export. Word uses a reference DOCX; HTML/site uses Pandoc HTML template and CSS; PDF uses a reviewed LaTeX template and configured engine/fonts. Configure page headers/footers, watermarks, page numbers, cover placement and fonts in the corresponding format template. HTML and Markdown have no fixed physical pages. Templates are trusted local executable-format inputs, not arbitrary customer downloads; inspect them for external resources, scripts and unsafe LaTeX. CSS remote resource imports/URLs are rejected. Review final documents for CJK rendering, image scale, clipping, page numbering, cover, watermark, links, privacy and customer style. The adapter does not certify visual fidelity. Configure page_style.header, footer, page_numbers, cover_page and watermark; Word appends header/footer and a PAGE field and inserts a cover break, while a matching reference-template watermark is preserved; otherwise a Word VML text watermark is generated. PDF uses escaped fancyhdr and draftwatermark configuration, plus a titlepage class option; custom LaTeX templates must support those settings. image_layout.max_width/max_height (inches) fits raster images without upscaling, with Pillow; reviewed explicit image dimensions remain unchanged. HTML uses its template/CSS and no physical page numbering. Install python-docx for Word page styling and pypdf for PDF structural checks.

export_languages optionally selects configured languages during export; --lang overrides this selection subject to scope rules. Agent generates and reviews translations; scripts do not machine-translate business semantics.

## Quality and privacy

Use sensitive_patterns (rule-ID to reviewed regex) to check Markdown; logs expose rule IDs rather than detected values. Configure mask_selectors and mask_text_patterns for browser screenshots. Credential inputs used by fill_env/fill_account are masked automatically; marked sensitive DOM elements and configured text matches are also masked. Review actual pixels before reuse; canvas, embedded frames, image contents and unrecognized PII require separate inspection. Do not commit unreviewed test screenshots or traces.

Local raster images are signature-checked (decoded when Pillow is installed). External HTTP(S) links require actual reviewed evidence bound to the chapter: external_link_review maps exact URL to {status:"PASS", evidence_path:"<project relative reviewed artifact>", sha256:"<hash>"}. Use approved browser/network tools to check safe public destinations; never automatically fetch arbitrary URLs from source. Rendered HTML/site output is checked for missing and duplicate anchors. Generated Word bookmark hyperlinks and image relationships and PDF link destinations are checked structurally; visual rendering, all expected destinations and customer styling still require review. Use manual.py audit-assets to list exact normalized duplicate candidates, missing associations and unregistered chapters; compare actual feature inventory and routes/permissions with Agent before deciding semantic duplication or retirement.

## Operation review and evidence gate

require_operation_review defaults to true. Each chapter retains the existing runtime_evidence and snapshot checks. Add operation_review:

    {
      "approved": true,
      "reviewer": "<actual reviewer identifier>",
      "checks": {
        "coverage": "PASS", "business_rules": "PASS", "roles": "PASS",
        "language": "PASS", "privacy": "PASS", "screenshot_alignment": "PASS"
      },
      "review_path": "<project relative actual review artifact>",
      "review_sha256": "<actual hash>",
      "operations": [
        {
          "id": "save-order",
          "manual_step": "Click Save and confirm the result",
          "kind": "capture",
          "capture": ".specify/manual/runs/<run-id>/capture.json",
          "action_steps": ["save"],
          "assertion_steps": ["result"],
          "screenshot_steps": ["shot"]
        }
      ]
    }

Each capture report must be in runtime_evidence with its actual hash, current project snapshot, source_unchanged=true, passing action/assertion steps, matching role/locale and valid screenshot hashes. Capture reports now include plan hash and source snapshot; old reports without these fields must be recreated. Alternatively kind=test-browser uses case_id and role_locale_reviewed=true from an already validated test binding; the Agent must inspect its actual action/assertion and applicability. For a reviewed non-Web upstream test plan (browser.required=false), kind=test-native is supported with scenario_id, job, case (classname::name) and role_locale_reviewed=true. The receipt, plan mapping, native JUnit hash and unique passing testcase are verified; retain the actual JUnit file in runtime_evidence and review the actual assertions, command and expected behavior. This path cannot replace browser proof in a Web-required plan. Independent non-Web projects can use the explicit native_capture.py runner described below; no upstream test invocation is triggered. Keep the actual review artifact and complete operation inventory. Never claim review independence or PASS on synthetic examples. A reviewer must verify every described operation and actual evidence, not merely fill in a JSON file.

check reports structural evidence separately from semantic_status PASS/FAIL/PARTIAL/BLOCKED. PASS means an approved review with matching evidence; it is not a certification of the customer's rendered deliverable. Keep require_operation_review enabled for real delivery. Disabling it only allows a draft pending review; no semantic PASS may be reported without a valid operation review. A failed or missing test binding cannot be bypassed. Final render review remains mandatory.

## Run management

manual.py export --run-id <stable-id> --format md --format html resumes independent format outputs using frozen chapter/evidence/config/snapshot and output hashes. On partial failure, rerun the same command and input. Changed completed deliveries or inputs block resumption; start a new reviewed run. Internal journals live under .specify/manual/exports and .specify/manual/execution; command logs exclude arbitrary arguments and exception messages. The optional full workflow checkpoint journal uses workflow_run.py; see workflow-resume.md. Browser failures require a fresh reviewed run or safe independently replayable segment, never replay side-effecting steps automatically. Chapter batches continue using maintenance.py batch. Raw logs, test evidence and review records are internal and must not be included in customer exports.

## Standalone native execution and final delivery receipt

For an explicitly reviewed non-Web scope, create a native plan JSON containing run_id, target, role, locale, reviewed=true, non_production_reviewed=true, browser_required=false, side_effects_reviewed=true, credentials_in_argv=false, argv (the actual project-owned test command as an argument array), cases (exact JUnit classname::name identifiers), optional cwd and timeout_seconds. The command must perform real assertions and write fresh JUnit XML to the MANUAL_JUNIT_PATH environment variable. Invoke scripts/native_capture.py --project <project> --plan <plan>. No shell or upstream Skill is invoked implicitly. Inspect the actual command and environment before execution; the runner is not a sandbox. Keep credentials out of command arguments and JUnit reports. Native logs stay internal; stdout/stderr are discarded. Retain native.json and junit.xml hashes in runtime_evidence. In operation_review use kind=native-capture, native_report (project-relative native.json), target, case and assertions_reviewed=true, with the actual manual step and independent review artifact. Failed, skipped, duplicate, missing, stale or tampered cases block approval. Browser-required upstream plans still require browser evidence. This adapter handles JUnit-producing native tools, not arbitrary unverifiable desktop actions.

Final conversion inventories Pandoc-parsed source links and images, decodes local raster inputs, checks emitted HTML internal destinations and embedded images, Word bookmark/relationship integrity and raster media, and PDF destinations. Expected external and attachment targets and minimum link/image counts are compared. Word/PDF exact semantic destination matching and visual image placement remain review tasks (PDF image objects may be reused or flattened). Use canonical reviewed inline external links; converter-discovered unreviewed URLs block conversion. Pillow is required when validating raster documents.

Word text watermarks use a VML header shape when a matching template watermark is absent. This is a format-specific implementation; actual target Word/LibreOffice rendering and customer template fidelity must be reviewed. PDF page furniture remains LaTeX-based. For Markdown/HTML/site, physical page numbering is not applicable unless a specific print layout was requested.

Every export returns a project-relative manifest under .specify/manual/delivery-reviews. Inspect the actual output with the target renderer. Supply scripts/delivery_review.py --project <project> --plan <review-plan.json> with approved=true, reviewer, manifest, manifest_sha256 and checks covering content, links, images, layout, customer_style, privacy and page_furniture. Each check has status, note, evidence_path and sha256; evidence must be an actual internal review artifact. Only page_furniture for md/html/site may be NOT_APPLICABLE with a rationale. The reviewer must check actual expected links, image placement and requested page furniture, including watermark, on final rendered files. The script rechecks the frozen output file hashes, current chapter/snapshot/config/evidence and semantic review. It records REVIEWED_PENDING_HANDOFF; it never publishes or claims customer acceptance. Do not manufacture review artifacts; fixture tests use synthetic review records solely to verify gate mechanics.

Immediately before Git handoff, invoke `python <skill>/scripts/delivery_review.py --project <project> --check <manifest>` for every required format. This rereads the review receipt, current output bytes, configuration, chapters, execution evidence and render review artifacts. Any stale or missing evidence blocks handoff; do not rewrite an earlier receipt to conceal drift. Managed chapter source accepts canonical inline links and images. Normalize reference-style links, raw HTML and autolinks before review, including when exporting Markdown only.
