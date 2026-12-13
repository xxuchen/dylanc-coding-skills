# Manual delivery adapter (development preview)

Install the standalone speckit-ext-test and speckit-ext-manual skills first. Initialize manual configuration before explicitly testing; the hook never invokes the test Skill. From a project using Spec Kit >=1.5.0, clone this repository's reviewed branch and run:

~~~powershell
specify extension add --dev <absolute-path-to-repo>/extensions/manual
specify extension list
~~~

Initialize the standalone manual skill; default auto=false. To opt in, set auto=true in .specify/manual/config.json and review .specify/extensions.yml. The after_implement hook is optional by default; set optional=false only when you intend mandatory execution. Inspect actual hook order and avoid early Git finish. The command consumes an existing same-scope, current PASS from speckit-ext-test v0.4.0, binds it before generating manual files, stops on missing/failed/stale evidence, and does not merge. An optional hook may run immediately after implement, before explicit acceptance exists; in that case it reports BLOCKED. After explicit testing, invoke the manual Skill or delivery command explicitly. Client-specific command registration differs. No actual Spec Kit installation test has been completed.
