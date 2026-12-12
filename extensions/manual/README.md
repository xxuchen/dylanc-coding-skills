# Manual delivery adapter (development preview)

Install the standalone speckit-ext-test and speckit-ext-manual skills first. From a project using Spec Kit >=1.5.0, clone this repository's reviewed branch and run:

~~~powershell
specify extension add --dev <absolute-path-to-repo>/extensions/manual
specify extension list
~~~

Initialize the standalone manual skill; default auto=false. To opt in, set auto=true in .specify/manual/config.json and review .specify/extensions.yml. The after_implement hook is optional by default; set optional=false only when you intend mandatory execution. Inspect actual hook order and avoid early Git finish. The command delegates to installed skills, stops on missing test PASS, and does not merge. Client-specific command registration differs. No actual Spec Kit installation test has been completed.
