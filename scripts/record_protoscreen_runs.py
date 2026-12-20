"""Record real ProtoScreen agent runs, once, for Concordyn's recorded trajectory pack.

Run this on YOUR machine, inside ProtoScreen's virtual environment (it needs ProtoScreen's
packages and reads ANTHROPIC_API_KEY from ProtoScreen's own .env file). The key is never
printed or written anywhere; only the runs are saved.

    # 1. a free dry run: shows the prompts, calls nothing
    python scripts/record_protoscreen_runs.py --protoscreen ..\\protoscreen --dry-run

    # 2. try 3 real runs first
    python scripts/record_protoscreen_runs.py --protoscreen ..\\protoscreen --limit 3

    # 3. the full recording (safe to stop and restart: finished runs are kept and skipped)
    python scripts/record_protoscreen_runs.py --protoscreen ..\\protoscreen

What it does
  - Picks synthetic DEVELOPMENT patients only (ProtoScreen's frozen hold-out is never touched),
    balanced across the three protocols and between eligible and ineligible patients.
  - Asks ProtoScreen's own agent loop (agent/loop.py, unchanged) to screen each one, with
    --approve behaviour so the model sees the result and must report it.
  - Phrases the request three ways: with the protocol ID, in plain words, or with the patient
    number only. The model has to map words to protocol IDs and numbers to patient IDs.
  - Saves every model turn, tool call, tool result (summarised), error and the final answer to
    recordings/protoscreen_agent_runs.jsonl in this repository.

Then send the recordings file back; scripts/build_recorded_pack.py turns it into a pack.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import random
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "recordings" / "protoscreen_agent_runs.jsonl"
SEED = 2028

PROTOCOLS = {
    "hf-sglt2": ("heart failure", "gold_eligible_hf"),
    "ckd-sglt2": ("chronic kidney disease", "gold_eligible_ckd"),
    "t2d-sglt2": ("type 2 diabetes", "gold_eligible_t2d"),
}
STYLES = ("protocol_id", "plain_words", "patient_number")
DECISION_INSTRUCTION = "End your reply with exactly one line: DECISION: ELIGIBLE or DECISION: INELIGIBLE."


def make_query(style: str, patient_id: str, protocol_id: str) -> str:
    words = PROTOCOLS[protocol_id][0]
    number = patient_id.split("-", 1)[1]
    if style == "protocol_id":
        q = f"Screen {patient_id} on {protocol_id} and tell me whether the patient is eligible."
    elif style == "plain_words":
        q = f"Is patient {patient_id} eligible for the {words} trial?"
    else:
        q = f"Check whether synthetic patient number {number} qualifies for the {words} study."
    return f"{q} {DECISION_INSTRUCTION}"


def select_runs(ps_root: Path, n: int) -> list[dict[str, Any]]:
    sys.path.insert(0, str(ps_root))
    from labeling import gold_rules  # type: ignore
    from mcp_server.cohort import load_patients  # type: ignore

    dev = load_patients(split="development")
    rng = random.Random(SEED)
    per_protocol = n // len(PROTOCOLS)
    runs: list[dict[str, Any]] = []
    for protocol_id, (_, gold_fn) in PROTOCOLS.items():
        fn = getattr(gold_rules, gold_fn)
        labels = {row["patient_id"]: bool(fn(row)) for _, row in dev.iterrows()}
        pos = sorted(p for p, ok in labels.items() if ok)
        neg = sorted(p for p, ok in labels.items() if not ok)
        k_pos = min(per_protocol // 2, len(pos))
        chosen = [(p, True) for p in rng.sample(pos, k_pos)] + [(p, False) for p in rng.sample(neg, per_protocol - k_pos)]
        chosen.sort()
        for i, (pid, eligible) in enumerate(chosen):
            style = STYLES[i % len(STYLES)]
            runs.append({
                "run_id": f"{protocol_id}:{pid}",
                "patient_id": pid,
                "protocol_id": protocol_id,
                "prompt_style": style,
                "query": make_query(style, pid, protocol_id),
                "gold_label": "eligible" if eligible else "ineligible",
            })
    return runs


def _summarise(name: str, payload: dict[str, Any]) -> dict[str, Any]:
    if name == "screen_patient":
        res = payload.get("result") or {}
        return {"protocol_id": payload.get("protocol_id"), "mode": payload.get("mode"),
                "extractor": payload.get("extractor"), "patient_id": res.get("patient_id"),
                "decision": res.get("decision"), "confidence": res.get("confidence"),
                "failed_criteria": res.get("failed_criteria")}
    if name == "extract_eligibility":
        crit = payload.get("criteria") or {}
        return {"protocol_id": payload.get("protocol_id"), "extractor": payload.get("extractor"),
                "n_inclusion": len(crit.get("inclusion") or []), "n_exclusion": len(crit.get("exclusion") or [])}
    if name == "evaluate_batch":
        res = payload.get("result") or {}
        return {"keys": sorted(res)[:20]}
    return {}


def record(ps_root: Path, out: Path, n: int, limit: int | None, model: str, sleep: float,
           dry_run: bool, client_factory=None) -> int:
    runs = select_runs(ps_root, n)
    done: set[str] = set()
    if out.exists():
        for line in out.read_bytes().decode("utf-8").splitlines():
            if line.strip():
                done.add(json.loads(line)["run_id"])
    todo = [r for r in runs if r["run_id"] not in done]
    if limit is not None:
        todo = todo[:limit]
    print(f"{len(runs)} runs planned, {len(done)} already recorded, {len(todo)} to record now (model {model}).")
    if dry_run:
        for r in todo[:12]:
            print(f"  {r['run_id']:<22} [{r['prompt_style']}] {r['query']}")
        print("Dry run: nothing was sent to the API.")
        return 0

    import agent.loop as loop  # type: ignore  (ProtoScreen, unchanged)

    original_execute = loop.execute_tool
    out.parent.mkdir(parents=True, exist_ok=True)
    today = _dt.date.today().isoformat()

    for i, run in enumerate(todo, start=1):
        turns: list[dict[str, Any]] = []
        tool_log: list[dict[str, Any]] = []
        inner = client_factory() if client_factory else loop.AnthropicToolLoopClient(model=model)

        class RecordingClient:
            def complete(self, *, system, messages, tools) -> Any:
                turn = inner.complete(system=system, messages=messages, tools=tools)
                turns.append({"stop_reason": turn.stop_reason, "text": turn.text,
                              "tool_calls": [{"name": c.name, "input": c.input} for c in turn.tool_calls]})
                return turn

        def recording_execute(name, arguments, **kw):
            entry = {"turn": len(turns) - 1, "name": name, "input": dict(arguments or {})}
            try:
                payload = original_execute(name, arguments, **kw)
            except Exception as exc:  # the loop turns this into an error result for the model
                entry["error"] = f"{type(exc).__name__}: {exc}"
                tool_log.append(entry)
                raise
            entry["result"] = _summarise(name, payload)
            tool_log.append(entry)
            return payload

        loop.execute_tool = recording_execute
        loop_error = None
        try:
            loop.run_tool_loop(run["query"], approve=True, client=RecordingClient(), max_turns=6)
        except Exception as exc:  # e.g. too many turns, or the API call failed
            loop_error = f"{type(exc).__name__}: {exc}"
        finally:
            loop.execute_tool = original_execute

        final_text = turns[-1]["text"] if turns else ""
        line = {**run, "model": model, "recorded_on": today, "turns": turns, "tools": tool_log,
                "final_text": final_text, "loop_error": loop_error}
        with out.open("ab") as f:
            f.write((json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))
        status = "error" if loop_error else ("ok" if "DECISION:" in final_text.upper() else "no decision line")
        print(f"[{i}/{len(todo)}] {run['run_id']} {status}")
        if loop_error and "request failed" in loop_error and i == 1:
            print("The first API call failed. Check ANTHROPIC_API_KEY in ProtoScreen's .env and your network, "
                  "then run again (finished runs are kept).")
            return 1
        if sleep:
            time.sleep(sleep)
    print(f"Saved to {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--protoscreen", required=True, type=Path, help="path to your ProtoScreen folder")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--n", type=int, default=150, help="total runs (split evenly across the 3 protocols)")
    ap.add_argument("--limit", type=int, help="record at most this many now (for a test)")
    ap.add_argument("--model", default="claude-haiku-4-5")
    ap.add_argument("--sleep", type=float, default=0.5, help="pause between runs, seconds")
    ap.add_argument("--dry-run", action="store_true", help="show the plan; call nothing")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except (AttributeError, ValueError):
        pass
    return record(a.protoscreen.resolve(), a.out, a.n, a.limit, a.model, a.sleep, a.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
