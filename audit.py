"""Command line: python audit.py container.json [--plan plan.csv] [--ai] [--out report.md]"""
import argparse
import sys

from auditor.container import ContainerError, load_container
from auditor.explain import attach_passages, explain
from auditor.plan import PlanError, load_plan
from auditor.report import to_markdown
from auditor.rules import SEVERITIES, run_audit


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Audit a GTM container against a GA4 tracking plan.")
    parser.add_argument("container", help="GTM export (Admin > Export Container)")
    parser.add_argument("--plan", help="tracking plan as CSV, with an event_name column")
    parser.add_argument("--ai", action="store_true", help="add explanations by Claude (needs ANTHROPIC_API_KEY)")
    parser.add_argument("--language", default="English", help="language of the AI explanations")
    parser.add_argument("--out", help="write the report to this file instead of the screen")
    parser.add_argument("--fail-on", choices=SEVERITIES, help="exit with 1 if a problem this serious is found")
    args = parser.parse_args(argv)

    try:
        container = load_container(args.container)
        plan = load_plan(args.plan) if args.plan else None
    except (ContainerError, PlanError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    items = attach_passages(run_audit(container, plan))
    summary = ""
    if args.ai:
        try:
            summary = explain(items, args.language)
        except Exception as exc:  # the audit itself doesn't depend on the AI
            print(f"AI explanations skipped: {exc}", file=sys.stderr)

    report = to_markdown(container, items, summary, has_plan=plan is not None)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(report)
        print(f"{len(items)} findings, report saved to {args.out}")
    else:
        print(report)

    if args.fail_on:
        limit = SEVERITIES.index(args.fail_on)
        return int(any(SEVERITIES.index(e.finding.severity) <= limit for e in items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
