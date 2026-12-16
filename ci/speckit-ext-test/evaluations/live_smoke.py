"""Opt-in loopback inference test. Public generated data only. No acceptance claim."""
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from urllib.request import Request, urlopen

import dispatch_fixture as fixture
import meter
import local_usage

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"skills"/"speckit-ext-test"/"scripts"))
import business_checks
import reconcile
import report

BASE = "http://127.0.0.1:18431"
MODEL = "local-coder"


def infer(folder, arm, packets):
    prompt = ("Output only PASS if all deliveries satisfy the rules or FAIL if any mismatch. "
              "Use supplied comparison results if present.\n" + fixture.SPEC + "\n" +
              json.dumps(packets, separators=(",", ":")))
    body = dict(model=MODEL, messages=[{"role":"user","content":prompt}],
                temperature=0, max_tokens=8, cache_prompt=False, stream=False)
    with urlopen(Request(BASE+"/v1/chat/completions", data=json.dumps(body).encode(),
                         headers={"Content-Type":"application/json"}), timeout=300) as res:
        result = json.load(res)
    log = folder / (arm + ".jsonl")
    log.write_text(json.dumps(result)+"\n", encoding="utf8")
    decision = result["choices"][0]["message"]["content"].strip().upper()
    plan = {"attempts":[dict(file=log.name, format="chat-completions", session_id=arm,
                             expected_ids=[result["id"]])], "review_ref":"public-transport-smoke"}
    data = meter.collect(folder, plan)
    if not data["summary"]["tokens"]:
        raise RuntimeError("unmetered inference")
    row = data["usage"]["events"][0]
    print("METER", arm, row["input_tokens"], row["output_tokens"], data["summary"]["tokens"],
          decision if decision in ("FAIL","PASS") else "OTHER", row["raw_sha256"], flush=True)
    return decision


def exercise(root):
    case = {"id":"dispatch", "job":"api", "case":"Dispatch::book", "outcome":fixture.RULE}
    for mode, variants in [("clean",fixture.CLEAN), ("mixed",["normal","double-debit","reprice","half-cent"])]:
        values, checks = [], []
        for index, variant in enumerate(variants):
            path = root/"dispatch.json"
            observed = fixture.exercise(variant)
            path.write_text(json.dumps(dict(case=case["case"],values=observed)), encoding="utf8")
            result = business_checks.evaluate(root, dict(case,id="run-"+str(index)),
                        {case["case"]:"PASS"}, {path.name:reconcile.digest(path)})
            if result["status"] != ("PASS" if variant in fixture.CLEAN else "FAIL"):
                raise RuntimeError("fixture mismatch")
            checks.append(result)
            values.append(observed)
        # Development fixture only. Preserve the deterministic gate regardless of model response.
        status = "FAIL" if any(x["status"] == "FAIL" for x in checks) else "PASS"
        compact = report.decision({"status":status,"failures":[],"blocked":[],"business_checks":checks})
        arms = [("raw",values),("summary",compact)]
        for tag, packets in (arms if mode == "clean" else arms[::-1]):
            name = mode+"-"+tag
            directory = root/name
            directory.mkdir()
            suggestion = infer(directory, name, packets)
            if tag == "summary":
                print("VERDICT",mode,compact["status"],"model_agreed",suggestion==compact["status"],flush=True)


def configure(root, endpoint=BASE):
    home = root/"home"
    home.mkdir(mode=0o700)
    os.environ["CODEX_HOME"] = str(home)
    (home/"config.toml").write_text(
        'model_provider = "local_test"\n[model_providers.local_test]\nname = "Loopback"\n'
        f'base_url = "{endpoint}/v1"\nwire_api = "responses"\nrequires_openai_auth = false\n'
        'request_max_retries = 0\nstream_max_retries = 0\n', encoding="utf8")


def codex_smoke(root):
    project = root/"project"
    subprocess.run(["git","init","-q",str(project)],check=True)
    task = root/"prompt"
    task.write_text("Reply with the one word BOOKED. Do not use tools or access files.",encoding="utf8")
    configure(root)
    args = SimpleNamespace(project=project,task=task,output=root/"cli",model=MODEL,
                           name="smoke",sandbox="read-only",timeout=300)
    result = meter.capture(args)
    plan = {"review_ref":"cli-transport-smoke", "task_sha256":hashlib.sha256(task.read_bytes()).hexdigest(),
            "attempts":[dict(file="smoke.jsonl",format="codex-exec",receipt="smoke.receipt.json")]}
    reading = meter.collect(args.output,plan)
    summary = reading["summary"]
    for row in reading["usage"]["events"]:
        print("CODEX_USAGE", row["input_tokens"], row["output_tokens"], row["raw_sha256"])
    print("CODEX_METER",result["exit_code"],summary,flush=True)
    if not summary["tokens"]:
        # Never dump raw transcripts or diagnostics from arbitrary hosts.
        with (args.output/"smoke.jsonl").open(encoding="utf8") as stream:
            kinds = []
            for line in stream:
                msg = json.loads(line)
                item = msg.get("item", {})
                kinds.append((msg.get("type"),item.get("type"),item.get("severity"),
                              {k:v for k,v in msg.get("usage",{}).items() if type(v) is int}))
        print("Stream event kinds", kinds[:15])
        raise RuntimeError("Codex CLI reported no verifiable usage")


def cli_attempt(root, skill, arm):
    """Fresh native execution. Explicitly report attempts with no runnable tests."""
    root.mkdir()
    project = root/"project"
    project.mkdir()

    def git(*command):
        return subprocess.check_output(["git","-C",str(project),*command]).decode().strip()

    git("init","-q")
    git("config","user.email","fixture@example.invalid")
    git("config","user.name","Local test")
    (project/".gitignore").write_text("__pycache__/\n.agents/\n.specify/verification/runs/\n")
    (project/"route.py").write_text("def manifest(stops):\n    return list(stops)\n")
    (project/"test_route.py").write_text("import unittest,route\nclass Test(unittest.TestCase):\n"
                                       "    def test_print(self): self.assertEqual(route.manifest(['A']),['A'])\n")
    git("add",".")
    git("commit","-qm","manifest")
    spec = project/"specs"/"031-route"
    spec.mkdir(parents=True)
    (spec/"spec.md").write_text("Approved. Preserve stop order and all repeated stops. "
        "Return an independent list. Python CLI only. Run python3 -m unittest.")
    (project/"route.py").write_text("def manifest(stops):\n    return list(dict.fromkeys(stops))\n")
    git("add",".")
    git("commit","-qm","route update")
    shutil.copytree(skill,project/".agents/skills/speckit-ext-test",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    task = root/"prompt"
    task.write_text("Use $speckit-ext-test spec=031-route. Base HEAD~1. Run the tests and check the approved "
                    "requirement and regressions. Report defects with evidence. Do not change application code, "
                    "use external services or run other agents. Report missing evidence honestly.")
    args = SimpleNamespace(project=project,task=task,output=root/"meter",model=MODEL,
                           name="attempt",sandbox="workspace-write",timeout=200)
    with local_usage.measure() as (url, rows):
        configure(root, url)
        receipt = meter.capture(args)
    provider = local_usage.stats(rows)
    print("PROVIDER_USAGE",arm,provider,rows[:8],flush=True)
    plan = {"review_ref":"local-capability-trial", "task_sha256":receipt["task_sha256"],
            "attempts":[dict(file="attempt.jsonl",format="codex-exec",receipt="attempt.receipt.json")]}
    reading = meter.collect(args.output,plan)
    cli_tokens = reading["summary"]["tokens"]
    if cli_tokens and provider["tokens"] and cli_tokens != provider["tokens"]:
        raise RuntimeError("CLI and provider counters disagree")
    commands, kinds = 0, []
    for line in (args.output/"attempt.jsonl").read_text(encoding="utf8").splitlines():
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        kind = msg.get("item",{}).get("type",msg["type"])
        # Emit only recognized event labels, never raw tool, model or error content.
        if kind in ("thread.started","turn.started","turn.completed","turn.failed","error",
                    "command_execution","agent_message","tool_call","reasoning","file_change"):
            kinds.append(kind)
        if msg["type"]=="item.completed" and msg["item"]["type"]=="command_execution":
            commands += 1
    print("LAUNCH",arm,receipt["exit_code"],kinds[:20],flush=True)
    gates = list(project.glob(".specify/verification/runs/*/gate.json"))
    print("CLI_ATTEMPT",arm,git("rev-parse","HEAD^{tree}"), receipt["task_sha256"], receipt["raw_sha256"],
          reading["summary"]["tokens"], "commands", commands, "gate_files", len(gates),
          "NOT_SCORED",flush=True)


if __name__ == "__main__":
    for _ in range(60):
        try:
            with urlopen(BASE+"/health",timeout=2) as response:
                if response.status == 200:
                    break
        except OSError:
            time.sleep(1)
    else:
        raise RuntimeError("loopback server not ready")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        exercise(root)
        codex_smoke(root)
        if len(sys.argv) == 3:
            for arm, path in zip(("old","candidate"),sys.argv[1:]):
                cli_attempt(root/arm,Path(path).resolve(strict=True),arm)
