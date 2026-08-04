#!/usr/bin/env python3
"""Record a minimal, facilitator-controlled research event timeline."""

from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
from pathlib import Path

EVENTS = (
    "session_started",
    "hardware_state_identified",
    "symptom_explained",
    "evidence_reviewed",
    "diagnosis_requested",
    "hypothesis_explained",
    "experiment_started",
    "experiment_completed",
    "checkpoint_created",
    "checkpoint_compared",
    "mode_selected",
    "help_requested",
    "major_error",
    "task_skipped",
    "session_completed",
)
FIELDS = ("participant_code", "event", "timestamp_utc", "value")


def main() -> int:
    parser = argparse.ArgumentParser(description="Append a privacy-safe LastKnownGood research event.")
    parser.add_argument("output", type=Path, help="Local session CSV path")
    parser.add_argument("--participant", required=True, help="Pseudonymous code such as P01; do not use a name or email")
    parser.add_argument("--event", required=True, choices=EVENTS)
    parser.add_argument("--value", default="", help="Short categorical value only; never paste source, logs, names, or free-form notes")
    args = parser.parse_args()
    if len(args.participant) > 20 or len(args.value) > 80:
        parser.error("Participant codes are limited to 20 characters and categorical values to 80 characters.")
    args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_header = not args.output.exists()
    with args.output.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow(
            {
                "participant_code": args.participant,
                "event": args.event,
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "value": args.value,
            }
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
