# CI validation

The workflow runs on Windows/Linux with Python 3.10/3.12 for unit tests and Python 3.12 for the real runtime fixture. It exercises actual HTTP, Chromium and isolated SQLite, not mocks. Six scenarios assert PASS, UI/data defect FAIL, and missing mapping/job/independent review BLOCKED. The synthetic review values only exercise gate mechanics. No real independent coding agent is run. The fixture does not validate Spring Boot/Vue, external integrations, all coverage/security policies, client Skill discovery or automatic dependency selection.

Local reproduction (from repository root):

    python -m unittest discover -s skills/speckit-ext-test/tests -v
    python -m pip install -r ci/speckit-ext-test/requirements.txt
    python -m playwright install chromium
    python ci/speckit-ext-test/run_fixture.py --output ci-evidence

Linux may require Playwright system dependencies (install --with-deps chromium on a disposable runner). Evidence is synthetic and uploaded for 14 days in GitHub Actions. Check actual workflow status and artifacts before claiming validation. No feature acceptance hook is installed in consumer projects.

Version policy: v0.2.0 remains a preview until client and real project pilots pass.

Development mode regression (v0.2.2): the real fixture uses the same running local application/database for readiness and acceptance without an isolation approval field. Unit tests cover legacy v2 config, explicit isolated policy and production rejection. The fixture is disposable; consumer projects must protect existing development data.

Browser-first v0.3.0: real per-case native Playwright traces and screenshots for current, related, smoke and exploratory cases; a seventh negative fixture expects an unobserved HTTP response and must be BLOCKED despite passing JUnit. Browser trace checks are structural, not trusted attestation.

Autonomous test design v0.4.0: synthetic review fixture supplies candidate inventory, case dispositions, explicit obligation mapping and pre-execution plan review. Unit tests reject missing candidates, dropped coverage, unresolved cases, unapproved review, post-freeze changes and ignored source changes. These tests validate mechanical enforcement; actual AI semantic judgment requires a real client/project pilot.
