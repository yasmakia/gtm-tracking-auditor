"""Render the audit as Markdown."""
from __future__ import annotations

from collections import Counter

from .container import Container
from .explain import Explained
from .rules import SEVERITIES

ICONS = {"high": "🔴", "medium": "🟠", "low": "🟡"}


def code(text: str) -> str:
    """Names come from the uploaded file: show them as code, never as Markdown."""
    return "`" + str(text).replace("`", "'").replace("\n", " ") + "`"


def counts(items: list[Explained]) -> Counter:
    return Counter(e.finding.severity for e in items)


def to_markdown(c: Container, items: list[Explained], summary: str = "", has_plan: bool = True) -> str:
    n = counts(items)
    title = code(c.name) + (f" ({c.public_id})" if c.public_id else "")
    lines = [
        f"# GTM audit: {title}", "",
        f"{len(c.tags)} tags · {len(c.triggers)} triggers · {len(c.variables)} variables", "",
        " · ".join(f"{ICONS[s]} {n[s]} {s}" for s in SEVERITIES),
    ]
    if not has_plan:
        lines += ["", "*No tracking plan was provided, so events were not compared with a plan.*"]
    if summary:
        lines += ["", "## Summary (written by AI)", "", summary]
    if not items:
        lines += ["", "No problem found by these rules. Still check the live hits before you trust the data."]
    for severity in SEVERITIES:
        group = [e for e in items if e.finding.severity == severity]
        if not group:
            continue
        lines += ["", f"## {ICONS[severity]} {severity.capitalize()}"]
        for e in group:
            f = e.finding
            lines += ["", f"### {f.title}", "", f.detail]
            if e.impact:
                lines += ["", f"**Impact (AI):** {e.impact}"]
            lines += ["", f"**Fix:** {f.fix}", ""]
            lines += [f"- {code(i)}" for i in f.items]
            sources = e.cited or e.passages[:1]
            if sources:
                links = [f"[{p.section}]({p.url})" if p.url else f"{p.section} (`knowledge_base/{p.file}`)"
                         for p in sources]
                lines += ["", f"Source: {' · '.join(links)} — rule `{f.rule}`"]
    return "\n".join(lines) + "\n"
