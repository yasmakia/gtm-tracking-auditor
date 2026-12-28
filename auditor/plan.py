"""Read a tracking plan: a CSV file with one event per row.

Required column: event_name. Optional column: parameters (separated by ; | or ,).
Any other column is ignored, so an existing plan usually works as it is.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass


class PlanError(ValueError):
    """The tracking plan can't be read."""


@dataclass
class PlannedEvent:
    name: str
    parameters: list[str]


def parse_plan(text: str) -> list[PlannedEvent]:
    text = text.lstrip("\ufeff")
    header = text.splitlines()[0] if text.strip() else ""
    # French Excel exports use ; between columns
    delimiter = max(",;\t", key=header.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    columns = {re.sub(r"[\s_-]+", "_", (c or "").strip().lower()): c for c in reader.fieldnames or []}
    event_col = columns.get("event_name") or columns.get("event")
    if not event_col:
        raise PlanError("The tracking plan needs an 'event_name' column.")
    param_col = columns.get("parameters") or columns.get("params")

    events: dict[str, PlannedEvent] = {}
    for row in reader:
        name = (row.get(event_col) or "").strip()
        if not name:
            continue
        raw = (row.get(param_col) or "") if param_col else ""
        params = [p for p in re.split(r"[;|,\s]+", raw) if p]
        event = events.setdefault(name, PlannedEvent(name, []))
        event.parameters += [p for p in params if p not in event.parameters]
    if not events:
        raise PlanError("The tracking plan has no events.")
    return list(events.values())


def load_plan(path) -> list[PlannedEvent]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return parse_plan(f.read())
