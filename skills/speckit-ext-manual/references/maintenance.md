# Manual maintenance and recovery

## Protected human content

Mark customer-approved notes, project-specific language and manual corrections as explicit protected Markdown ranges:

```markdown
<!-- manual:human customer-note -->
This text is maintained by the customer or manual owner.
<!-- /manual:human customer-note -->
```

Stable block IDs are required; no nesting, duplicates or unmatched markers. Existing blocks must survive updates byte-for-byte. A chapter removal containing protected ranges requires both the original approved_removal and protected_removal_approved flags. If unmarked edits change the source hash, review the actual diff and explicitly set human_edit_reviewed before applying; the helper does not infer which unmarked sentences should be kept. Never automatically replace an unresolved human edit. Preserve markers in source; they are comments, not customer instructions.

## Stable chapter migration

Use maintenance.py migrate --plan <reviewed.json>. Plan fields: approved=true, reason, id, expected_sha256, metadata (module/title/role/lang/specs/routes/version/release/code_ref), optional markdown. The stable ID and filename do not change. A display heading rename must retain previous heading keys (use explicit heading IDs). This preserves existing inbound links. Physical filename/ID renames remain outside this logical migration workflow. Review scope and regenerate all impacted manual evidence before export.

## Git history

```text
python <installed-skill>/scripts/manual.py history
python <installed-skill>/scripts/maintenance.py compare --id order --ref <git-ref>
python <installed-skill>/scripts/maintenance.py restore --plan <reviewed.json>
```

Compare returns the resolved immutable commit, historic/current content hashes and unified diff. Review locally: diffs may contain internal content. For restore, add approved=true and a reason to the compare result, and optionally human_edit_reviewed for reviewed unmarked edits. Restore uses normal apply and protection checks. Restore can also recover explicitly reviewed historical raster images to immutable new paths without replacing shared assets. See [delivery and review](delivery-and-review.md). Changed non-image assets or protected ranges still require separate review. Never reset the entire repository. Previous runtime evidence cannot certify a restored chapter; revalidate and export.

## Resumable chapter updates

Use maintenance.py batch --plan <reviewed.json>. The plan has run_id, reviewed=true and changes using the normal apply schema. The helper records a journal under .specify/manual/batches/<run-id>/journal.json. It retains completed chapters, attempts, time, status, error type and prior chapter state. Run the same exact reviewed plan again after resolving a transient failure; plan, source snapshot, effective configuration and completed chapter contents must still match. If they differ, prepare a new reviewed plan. An interrupted write that already matches the intended content can be recognized without writing it twice. If a crash leaves batch.lock or apply.lock, verify that no process is running and inspect the journal/source/registry before manually clearing the stale lock. Do not automatically replay browser actions or side effects. Journals are internal and must not be included in customer deliverables.

## Scope configuration

include_modules/exclude_modules, include_roles/exclude_roles, include_languages/exclude_languages, include_specs/excluded_specs constrain source writes and selected delivery chapters. Any excluded associated Spec blocks that chapter, including chapters shared with included Specs; review config before migrating one. Explicit out-of-scope chapter selections block rather than silently deliver a subset. Use --spec on check/export in addition to --id, --module, --role and --lang. During Agent discovery use identical project rules; configured language is the default for new content unless the user requests an allowed language. Do not rewrite scope rules after a failed test to bypass gates.

## Status boundary

All commands require independent semantic review and real runtime verification before customer delivery. The chapter resume helper covers application; independent document formats have a separate checkpointed export runner. Browser/session recovery needs explicit safe replay; internal execution logs cover core mutation/check/export/import/capture commands.
