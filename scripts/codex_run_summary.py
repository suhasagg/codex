#!/usr/bin/env python3
"""Experimental CI helper: turn codex exec --json output into a small run artifact.

Use a local JSONL log and the actual process exit code. The artifact omits
prompt text, raw tool outputs and errors. It reports usage as provided by
Codex, without asserting that the counts are per-turn rather than cumulative.
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

_USAGE_FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
)


def summarize(lines: Iterable[str], exit_code: int) -> dict[str, Any]:
    thread_id = None
    terminal = None
    usage = None
    malformed = 0
    event_count = 0
    for line in lines:
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            malformed += 1
            continue
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            malformed += 1
            continue
        event_count += 1
        kind = event["type"]
        if kind == "thread.started" and isinstance(event.get("thread_id"), str):
            thread_id = event["thread_id"]
        elif kind == "turn.started":
            terminal = None
            usage = None
        elif kind == "turn.completed":
            terminal = "completed"
            raw = event.get("usage")
            usage = {
                key: raw[key]
                for key in _USAGE_FIELDS
                if isinstance(raw, dict) and type(raw.get(key)) is int and raw[key] >= 0
            } or None
        elif kind == "turn.failed":
            terminal = "failed"
            usage = None
    if exit_code != 0:
        outcome = "interrupted" if exit_code in (130, -2, 143, -15) else "failed"
    else:
        outcome = terminal or "incomplete"
    return {
        "schema_version": 1,
        "outcome": outcome,
        "exit_code": exit_code,
        "thread_id": thread_id,
        "terminal_event": terminal,
        "reported_usage": usage,
        "usage_incomplete": usage is None or len(usage) != len(_USAGE_FIELDS),
        "event_count": event_count,
        "malformed_lines": malformed,
        "trace_incomplete": terminal is None or malformed > 0,
    }


def write_summary(summary: dict[str, Any], path: Path) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(summary, stream, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=Path, required=True)
    parser.add_argument("--exit-code", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.events.resolve() == args.output.resolve():
        parser.error("Output must differ from the input event log")
    with args.events.open(encoding="utf-8") as stream:
        summary = summarize(stream, args.exit_code)
    write_summary(summary, args.output)


if __name__ == "__main__":
    main()
