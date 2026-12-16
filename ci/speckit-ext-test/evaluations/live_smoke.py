"""Opt-in loopback inference test. Public generated data only. No acceptance claim."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
from urllib.request import Request, urlopen

import dispatch_fixture as fixture
import meter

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
        compact = {"tested":len(checks), "nonpassing":report.outcome_issues(checks)}
        arms = [("raw",values),("summary",compact)]
        for tag, packets in (arms if mode == "clean" else arms[::-1]):
            name = mode+"-"+tag
            directory = root/name
            directory.mkdir()
            infer(directory, name, packets)


def codex_smoke(root):
    project = root/"project"
    subprocess.run(["git","init","-q",str(project)],check=True)
    task = root/"prompt"
    task.write_text("Reply with the one word BOOKED. Do not use tools or access files.",encoding="utf8")
    home = root/"home"
    home.mkdir(mode=0o700)
    os.environ["CODEX_HOME"] = str(home)
    (home/"config.toml").write_text(
        'model_provider = "local_test"\n[model_providers.local_test]\nname = "Loopback"\n'
        f'base_url = "{BASE}/v1"\nwire_api = "responses"\nrequires_openai_auth = false\n'
        'request_max_retries = 0\nstream_max_retries = 0\n', encoding="utf8")
    args = SimpleNamespace(project=project,task=task,output=root/"cli",model=MODEL,
                           name="smoke",sandbox="read-only",timeout=300)
    result = meter.capture(args)
    plan = {"review_ref":"cli-transport-smoke", "task_sha256":hashlib.sha256(task.read_bytes()).hexdigest(),
            "attempts":[dict(file="smoke.jsonl",format="codex-exec",receipt="smoke.receipt.json")]}
    summary = meter.collect(args.output,plan)["summary"]
    print("CODEX_METER",result["exit_code"],summary,flush=True)
    if not summary["tokens"]:
        # Never dump raw transcripts or diagnostics from arbitrary hosts.
        with (args.output/"smoke.jsonl").open(encoding="utf8") as stream:
            kinds = [json.loads(line).get("type") for line in stream]
        print("Stream event kinds", kinds[:15])
        raise RuntimeError("Codex CLI reported no verifiable usage")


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
