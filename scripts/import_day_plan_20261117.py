#!/usr/bin/env python3
"""One-off, idempotent import of the plan a Claude chat stored in tutor session #13's
`next_session_plan` as the FocusOS day plan for 2026-11-17, then deletion of the two empty
"planning only" sessions (#12 and #13) that chat created.

Goes through the running API (never the database). Re-running is safe: `PUT /planner/day` replaces
the day's still-planned blocks and keeps anything already started; the deletes are skipped once the
sessions are gone. When session #13 no longer exists the embedded copy of its plan lines is used.

    uv run python scripts/import_day_plan_20261117.py [--dry-run] [--api http://127.0.0.1:8321/api]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any

import httpx

DAY = "2026-11-17"
PLAN_SESSION = 13
EMPTY_SESSIONS = (12, 13)
WORK_WINDOW_START = "09:30"
HARD_STOP = "20:30"
SUMMARY = "ML Day 2 + weak-area reviews; work 09:30–14:30 and 17:30–20:30, hard stop 20:30"

# Verbatim copy of session #13's next_session_plan (fallback once the session is deleted).
PLAN_LINES = [
    "09:30–09:50 ML cold rebuild (blank file, closed book): manual GD regression; asserts BEFORE "
    "the loop, w = torch.zeros(D), w -= lr * w.grad, no_grad(); target ≤15 min. Real test of the "
    "unchecked 23:30 fix (attempt 55).",
    "09:50–11:15 ML Day 2: nn.Linear + nn.MSELoss + optim.SGD, map each line to the manual "
    "version; bug drill: loss ≈ ln(C) at init (re-test of attempt 44, the 2.30 question).",
    "11:15–11:30 break",
    "11:30–12:30 Probability weak areas (all level 2, overdue): Bayes LR with per-flip factors + "
    "direction check vs prior; normal approx with continuity correction + Φ anchors (1, 1.96, 2, "
    "2.5); HT/HTH waiting times. Name the independent check BEFORE computing (targets "
    "SETUP/ALGEBRA).",
    "12:30–13:15 lunch",
    "13:15–14:20 LeetCode: Product of Array Except Self (missed 11-16), then Top K Frequent "
    "bucket-sort version (attempt 23, 5 days overdue). Code both; state time AND space unprompted.",
    "14:20–14:30 log & wrap. 14:30–17:30 unavailable.",
    "17:30–18:20 Reviews: hashing cold recall (Valid Anagram, Contains Duplicate, Two Sum; state "
    "space), balls-into-bins to 2 s.f., one unannounced dice-counting question, 8-min timed "
    "Orderbooks set (due 11-17).",
    "18:20–19:00 dinner",
    "19:00–19:30 ML evening recall: blank-file rebuild of the nn.Module version.",
    "19:30–20:30 WiFi DSP project (~1 hr, if time permits; first thing to cut if ML overruns).",
    "20:30 HARD STOP.",
    "Deferred: dice counting ×3 (cold re-test already set for 11-19), Group Anagrams (correct); "
    "continuous/geometric and covariance get their own learn session later.",
]

# What the lines do not say explicitly: kind/area/mode/links per block, keyed by start time.
# Attempt ids and topic slugs are the ones the brief lists for each block.
ENRICH: dict[str, dict[str, Any]] = {
    "09:30": {
        "kind": "focus",
        "area": "Code",
        "mode": "learn",
        "priority": 1,
        "topic_slugs": ["ml-tensors-autograd", "ml-training-loop"],
        "attempt_ids": [55],
    },
    "09:50": {
        "kind": "focus",
        "area": "Code",
        "mode": "learn",
        "priority": 1,
        "topic_slugs": ["ml-training-loop", "ml-debugging"],
        "attempt_ids": [44],
    },
    "11:30": {
        "kind": "review",
        "area": "Prob",
        "mode": "review",
        "priority": 1,
        "topic_slugs": ["conditional-bayes", "distributions-normal-approx", "markov-first-step"],
    },
    "13:15": {
        "kind": "focus",
        "area": "Code",
        "mode": "drill_code",
        "topic_slugs": ["hashing", "heap"],
        "attempt_ids": [23],
    },
    # "log & wrap": logging the morning's attempts; charged to the ML track it wraps up.
    "14:20": {"kind": "admin", "track_key": "ml_pipelines", "priority": 3},
    "17:30": {
        "kind": "review",
        "mode": "review",
        "track_key": "leetcode",  # mixed areas (3 LeetCode, 1 Prob, 1 Fin); majority track
        "topic_slugs": [
            "hashing",
            "expectation-indicators",
            "counting-symmetry",
            "optiver-oa-orderbooks",
        ],
        "attempt_ids": [20, 19, 21, 6, 28],
    },
    "19:00": {
        "kind": "focus",
        "area": "Code",
        "mode": "learn",
        "topic_slugs": ["ml-training-loop"],
    },
    "19:30": {"kind": "project", "track_key": "wifi_scanner", "optional": True, "priority": 3},
}

RANGE = re.compile(r"(\d{2}:\d{2})[–-](\d{2}:\d{2})\s*")
STOP = re.compile(r"^(\d{2}:\d{2})\s+HARD STOP\.?$", re.IGNORECASE)


def parse_lines(lines: list[str]) -> tuple[list[dict[str, Any]], str | None, str | None]:
    """`HH:MM–HH:MM title: notes` lines → block payloads; also the hard stop and the deferred
    notes. A line may carry several ranges ("14:20–14:30 log & wrap. 14:30–17:30 unavailable.")."""
    blocks: list[dict[str, Any]] = []
    hard_stop: str | None = None
    deferred: str | None = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line.lower().startswith("deferred:"):
            deferred = line.partition(":")[2].strip()
            continue
        stop = STOP.match(line)
        if stop:
            hard_stop = stop.group(1)
            continue
        matches = list(RANGE.finditer(line))
        if not matches:
            print(f"  ! skipped unparsed line: {line!r}", file=sys.stderr)
            continue
        for i, m in enumerate(matches):
            end_of_text = matches[i + 1].start() if i + 1 < len(matches) else len(line)
            text = line[m.end() : end_of_text].strip().rstrip(".").strip()
            blocks.append(make_block(m.group(1), m.group(2), text))
    return blocks, hard_stop, deferred


def make_block(start: str, end: str, text: str) -> dict[str, Any]:
    title, sep, notes = text.partition(": ")
    if not sep and " (" in text and text.endswith(")"):
        # "WiFi DSP project (~1 hr, if time permits; …)" → title + the parenthetical as notes
        title, _, notes = text[:-1].partition(" (")
        sep = ": "
    title = title.strip() if sep else text
    notes_out = notes.strip() if sep and notes.strip() else None
    lower = title.lower()
    block: dict[str, Any] = {
        "start_time": start,
        "end_time": end,
        "action": title[:300],
        "notes": notes_out,
        "kind": "focus",
        "optional": False,
        "priority": 2,
        "topic_slugs": [],
        "attempt_ids": [],
    }
    if lower == "break":
        block["kind"] = "break"
    elif lower in ("lunch", "dinner"):
        block["kind"] = "meal"
    elif lower.startswith("unavailable"):
        block["kind"] = "unavailable"
    elif lower.startswith("wifi dsp"):
        block["kind"] = "project"
        block["optional"] = True
    block.update(ENRICH.get(start, {}))
    return block


def fetch_plan_lines(client: httpx.Client) -> list[str]:
    resp = client.get(f"/tutor/sessions/{PLAN_SESSION}")
    if resp.status_code == 404:
        print(f"session #{PLAN_SESSION} already deleted; using the embedded copy of its plan")
        return PLAN_LINES
    resp.raise_for_status()
    lines = list(resp.json().get("next_session_plan") or [])
    if not lines:
        print(f"session #{PLAN_SESSION} has no plan lines; using the embedded copy")
        return PLAN_LINES
    return lines


def delete_empty_sessions(client: httpx.Client) -> None:
    for sid in EMPTY_SESSIONS:
        resp = client.delete(f"/tutor/sessions/{sid}")
        if resp.status_code == 204:
            print(f"deleted empty session #{sid}")
        elif resp.status_code == 404:
            print(f"session #{sid} already gone")
        else:
            print(f"NOT deleting session #{sid}: {resp.status_code} {resp.text}", file=sys.stderr)


def print_plan(view: dict[str, Any]) -> None:
    print(
        f"\nPlan for {view['day_key']} (revision {view.get('revision')}, "
        f"source {view.get('source')}, window {view['window']['start'][:5]}–"
        f"{view['window']['end'][:5]}, hard stop {view.get('hard_stop') or '—'})"
    )
    if view.get("summary"):
        print(f"  {view['summary']}")
    for b in view["blocks"]:
        flags = []
        if b.get("optional"):
            flags.append("optional")
        if b.get("priority") == 1:
            flags.append("must")
        if b.get("after_hard_stop"):
            flags.append("after hard stop")
        links = []
        if b.get("topics"):
            links.append("topics: " + ", ".join(f"{t['slug']} L{t['level']}" for t in b["topics"]))
        if b.get("items"):
            links.append("items: " + ", ".join(str(i["attempt_id"]) for i in b["items"]))
        print(
            f"  {b['start_time'][:5]}–{b['end_time'][:5]} [{b['kind']:<11}] {b['action']}"
            f"{'  (' + ', '.join(flags) + ')' if flags else ''}"
            f"{'  · ' + b['track_key'] if b.get('track_key') else ''}"
        )
        for extra in links:
            print(f"      {extra}")
    cov = view["coverage"]
    print(
        f"  coverage: due {cov['due_items_total']} · scheduled {cov['scheduled']} · "
        f"unscheduled {len(cov['unscheduled'])}"
    )
    if view.get("deferred_notes"):
        print(f"  deferred: {view['deferred_notes']}")
    if view.get("warnings"):
        print("  warnings: " + " | ".join(view["warnings"]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="parse and print; write nothing")
    ap.add_argument(
        "--api",
        default=os.environ.get("FOCUSOS_API_URL", "http://127.0.0.1:8321/api"),
        help="FocusOS API base URL",
    )
    args = ap.parse_args()
    with httpx.Client(base_url=args.api.rstrip("/") + "/", timeout=20) as client:
        try:
            client.get("/health").raise_for_status()
        except httpx.HTTPError as exc:
            print(f"FocusOS is not reachable at {args.api}: {exc}", file=sys.stderr)
            return 2
        lines = fetch_plan_lines(client)
        blocks, hard_stop, deferred = parse_lines(lines)
        body = {
            "day_key": DAY,
            "blocks": blocks,
            "summary": SUMMARY,
            "work_window_start": WORK_WINDOW_START,
            "hard_stop": hard_stop or HARD_STOP,
            "deferred_notes": deferred,
            "source": "chat",
        }
        if args.dry_run:
            print(json.dumps(body, indent=2, ensure_ascii=False))
            return 0
        resp = client.put("/planner/day", json=body)
        if resp.status_code >= 400:
            print(f"PUT /planner/day failed: {resp.status_code} {resp.text}", file=sys.stderr)
            return 1
        print_plan(resp.json())
        delete_empty_sessions(client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
