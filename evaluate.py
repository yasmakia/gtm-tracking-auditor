"""Does the retriever find the right knowledge-base section for each audit rule?

The expected sections were chosen by hand. No API key needed.
"""
import sys

from auditor.retrieval import Retriever
from auditor.rules import QUERIES

EXPECTED = {
    "plan-name-mismatch": "Event naming rules",
    "plan-event-missing": "Google tag and GA4 event tags",
    "plan-event-unverified": "Reading the collect hits",
    "plan-event-automatic": "Enhanced measurement",
    "event-not-in-plan": "Tracking plan as the single source of truth",
    "plan-parameter-missing": "Data layer variables and event parameters",
    "event-name-invalid": "Event naming rules",
    "event-name-reserved": "Reserved event names",
    "purchase-incomplete": "Purchase event and ecommerce parameters",
    "possible-pii": "Personally identifiable information",
    "multiple-measurement-ids": "Google tag and GA4 event tags",
    "google-tag-missing": "Google tag and GA4 event tags",
    "legacy-universal-analytics": "Universal Analytics is over",
    "duplicate-tag": "Duplicate events and double counting",
    "duplicate-event": "Duplicate events and double counting",
    "vendor-without-consent": "Consent checks on GTM tags",
    "consent-not-reviewed": "Consent checks on GTM tags",
    "returning-visitors-at-risk": "Returning visitors and stored consent",
    "cookie-too-long": "Lifetime of the _ga cookie",
    "cookie-default-lifetime": "Lifetime of the _ga cookie",
    "internal-traffic-unverified": "Internal traffic",
    "tag-without-trigger": "Tags, triggers and variables",
    "broken-reference": "Tags, triggers and variables",
    "stale-parameters": "Stale parameters in the data layer",
    "unused-item": "Container clean up",
    "paused-tag": "Container clean up",
}


def main() -> int:
    assert set(EXPECTED) == set(QUERIES), "every rule needs an expected section"
    retriever = Retriever()
    hit1 = hit2 = 0
    for rule, section in EXPECTED.items():
        found = [p.section for p in retriever.search(QUERIES[rule], k=2)]
        hit1 += found[:1] == [section]
        hit2 += section in found
        mark = "OK  " if found[:1] == [section] else "2nd " if section in found else "MISS"
        print(f"{mark} {rule:30} {found}")
    n = len(EXPECTED)
    print(f"\n{n} rules · Hit@1 {hit1}/{n} ({hit1 / n:.0%}) · Hit@2 {hit2}/{n} ({hit2 / n:.0%})")
    return 0 if hit2 == n else 1


if __name__ == "__main__":
    sys.exit(main())
