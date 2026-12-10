#!/usr/bin/env python3
"""Replay two frozen SciKGQG cases with the deterministic source implementation."""

import json
from pathlib import Path
import sys

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11 or later is required.")

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
sys.dont_write_bytecode = True
sys.path[:0] = [str(SRC), str(SRC / "vendor")]

from agent import decide, review_messages
from common import digest
from engine import parse, question
from scientific_state import build, lexical_issues


def load_case(name):
    return json.loads((ROOT / "examples" / f"{name}.json").read_text(encoding="utf-8"))


def dump(value):
    return json.dumps(value, ensure_ascii=False)


def require(condition, message):
    if not condition:
        raise SystemExit(f"FAIL | {message}")


def replay_table_2():
    case = load_case("sciqa_AQ0366")
    record = case["record"]
    require(record["id"] == "sciqa:AQ0366", "Unexpected Table 2 record")
    state = build(record)
    expected = case["expected_science_state"]
    require(set(state) == set(expected) and len(expected) == 12, "Table 2 field set")
    print(f"[1/2] Table 2 | {record['id']}")
    for key, value in expected.items():
        require(dump(state[key]) == dump(value), f"Table 2 value or type: {key}")
        print(f"  MATCH {key} = {dump(state[key])}")
    print("  PASS | 12/12 fields match frozen Table 2.")


def replay_rejection():
    case = load_case("decide_rejection")
    record = case["record"]
    record["science_state"] = build(record)
    require(record["science_state"] == case["expected_science_state"], "Review input state")
    draft = case["draft"]
    raw = case["review_raw"]
    messages = review_messages(record, draft, scientific=True)
    require(digest(messages) == case["provenance"]["archived_message_sha256"],
            "Reconstructed review messages differ from archived messages")
    retained, review = decide(record, draft, raw, scientific=True)
    candidate = question(raw)
    require(bool(candidate) and candidate != draft, "Archived response has no distinct candidate")
    require(review == case["expected_review"], "Review decision differs from archived decision")
    require(review["accepted"] is False and retained == draft == case["expected_retained_question"],
            "Original draft was not retained")

    before = set(lexical_issues(record, draft))
    after = set(lexical_issues(record, candidate))
    require(before == set(review["lexical_before"]) and after == set(review["lexical_after"]),
            "Lexical warnings differ from adjudicator trace")
    control = review["control"]
    raw_control = parse(raw).get("control_violates")
    print(f"[2/2] Archived initial review | {record['id']}")
    print("  Original: " + draft)
    print("  Proposed: " + candidate)
    for issue in review["issues"]:
        source = issue["source"]
        quote = issue["quote"]
        print(f"  Issue: {issue['rule']} | source={source} | exact quote={quote in record['input'][source]}")
    print(f"  Lexical warnings before: {dump(sorted(before))}")
    print(f"  Lexical warnings after:  {dump(sorted(after))}")
    print(f"  Newly introduced warnings: {dump(sorted(after - before))}")
    print(f"  Controlled negative: {control['question']}")
    print(f"  Control source quote: {control['source_quote']}")
    print(f"  Review control_violates={dump(raw_control)} | control_pass={dump(review['control_pass'])}")
    print(f"  Rejection reason: {review['reason']} (controlled negative failed)")
    print("  Retained: " + retained)
    print("  PASS | accepted=false, original retained.")


def main():
    replay_table_2()
    replay_rejection()
    print("PASS | GPU: 0 | LLM calls: 0")


if __name__ == "__main__":
    main()
