"""Check the completeness of a hand-authored offline demo receipt."""
import argparse
import json
import re
import sys
from pathlib import Path

MAX_BYTES = 1_000_000
SCHEMA = "offline-demo-receipt/v1"
REQUIRED_STEPS = ("load", "generate", "render")
ID = re.compile(r"[a-zA-Z0-9][-a-zA-Z0-9_.:/]{0,79}", re.ASCII)


def unique_object(pairs):
    obj = {}
    for key, val in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = val
    return obj


def no_constant(_):
    raise ValueError("non-finite JSON number")


def fields(value, wanted, where):
    if not isinstance(value, dict) or set(value) != set(wanted):
        raise ValueError(f"{where}: expected exact fields {', '.join(wanted)}")
    return value


def allowed(value, options, where):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"{where}: expected one of {', '.join(options)}")
    return value


def ident(value, where, optional=False):
    if optional and value is None:
        return value
    if not isinstance(value, str) or ID.fullmatch(value) is None:
        raise ValueError(f"{where}: expected an ASCII identifier")
    return value


def receipt(value, index):
    scope = f"runs[{index}]"
    run = fields(value, ("id", "selected_model", "session", "cached_model_before_demo", "steps", "response"), scope)
    name = ident(run["id"], f"{scope}.id")
    model = ident(run["selected_model"], f"{scope}.selected_model")
    cached = ident(run["cached_model_before_demo"], f"{scope}.cached_model_before_demo", optional=True)
    mode = allowed(run["session"], ("offline", "online", "unreported"), f"{scope}.session")
    output = allowed(run["response"], ("usable", "empty", "error", "unreported"), f"{scope}.response")
    steps = run["steps"]
    if not isinstance(steps, list) or len(steps) > 100:
        raise ValueError(f"{scope}.steps: expected an array of at most 100 steps")
    by_step = {}
    for j, step in enumerate(steps):
        here = f"{scope}.steps[{j}]"
        fields(step, ("stage", "location", "model"), here)
        stage = ident(step["stage"], f"{here}.stage")
        location = allowed(step["location"], ("local", "requires_connection", "unreported"), f"{here}.location")
        used = ident(step["model"], f"{here}.model", optional=True)
        if stage in by_step:
            raise ValueError(f"{scope}.steps: duplicate stage")
        by_step[stage] = (location, used)
    remote = sorted(label for label, (loc, used) in by_step.items() if loc == "requires_connection")
    if remote:
        return {"id": name, "result": "REQUIRES_CONNECTION", "reasons": [f"connection_step:{s}" for s in remote]}
    issues = []
    if mode != "offline":
        issues.append(f"session:{mode}")
    if cached is None:
        issues.append("cached_model_unreported")
    elif cached != model:
        issues.append("cached_model_mismatch")
    for label in REQUIRED_STEPS:
        if label not in by_step:
            issues.append(f"missing_step:{label}")
    declared_required = tuple(label for label in by_step if label in REQUIRED_STEPS)
    expected_required = tuple(label for label in REQUIRED_STEPS if label in by_step)
    if declared_required != expected_required:
        issues.append("required_steps_out_of_order")
    for label, (loc, used) in sorted(by_step.items()):
        if loc == "unreported":
            issues.append(f"location_unreported:{label}")
        if label in ("load", "generate"):
            if used is None:
                issues.append(f"step_model_unreported:{label}")
            elif used != model:
                issues.append(f"step_model_mismatch:{label}")
    if output != "usable":
        issues.append(f"response:{output}")
    return {"id": name, "result": "NEEDS_REVIEW" if issues else "EVIDENCED", "reasons": issues}


def audit(data):
    fields(data, ("schema", "runs"), "input")
    if data["schema"] != SCHEMA:
        raise ValueError("unsupported schema")
    runs = data["runs"]
    if not isinstance(runs, list) or not 1 <= len(runs) <= 500:
        raise ValueError("runs: expected an array of 1–500 runs")
    results = [receipt(run, i) for i, run in enumerate(runs)]
    if len({r["id"] for r in results}) != len(results):
        raise ValueError("runs: duplicate run ID")
    counts = {k: 0 for k in ("EVIDENCED", "NEEDS_REVIEW", "REQUIRES_CONNECTION")}
    for r in results:
        counts[r["result"]] += 1
    return {"schema": "offline-demo-result/v1", "counts": counts, "runs": results}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, help="UTF-8 JSON file; no external systems contacted")
    args = parser.parse_args(argv)
    try:
        with args.receipt.open("rb") as source:
            raw = source.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("receipt exceeds the 1,000,000-byte limit")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=no_constant)
        out = audit(data)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Invalid receipt: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2, ensure_ascii=True))
    return 0 if out["counts"]["EVIDENCED"] == len(out["runs"]) else 1


if __name__ == "__main__":
    sys.exit(main())
