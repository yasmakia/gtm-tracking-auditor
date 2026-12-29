"""Deterministic audit rules. No AI here: same container, same findings, every time."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass

from .container import (ALL_PAGES, BUILT_IN_TRIGGERS, CONSENT_INIT, EVENT_VARIABLES,
                        INITIALIZATION, Container, Tag, table_to_dict)
from .plan import PlannedEvent

SEVERITIES = ("high", "medium", "low")

GOOGLE_TAG_TYPES = {"googtag", "gaawc"}
# Google tags adapt to Consent Mode by themselves (built-in consent checks)
BUILT_IN_CONSENT_TYPES = GOOGLE_TAG_TYPES | {"gaawe", "awct", "awcc", "sp", "flc", "fls", "gclidw", "ua"}
VENDORS = {
    "Meta Pixel": r"fbq\(|connect\.facebook\.net",
    "TikTok Pixel": r"\bttq\b|analytics\.tiktok\.com",
    "LinkedIn Insight": r"_linkedin_partner_id|snap\.licdn\.com",
    "Hotjar": r"\bhjid\b|static\.hotjar\.com",
    "Microsoft Clarity": r"clarity\.ms",
    "Pinterest": r"pintrk\(|s\.pinimg\.com",
    "Snap Pixel": r"snaptr\(|sc-static\.net",
}
# Collected by the Google tag itself or by enhanced measurement
AUTOMATIC_EVENTS = {
    "page_view", "first_visit", "session_start", "user_engagement", "scroll", "click",
    "file_download", "view_search_results", "video_start", "video_progress", "video_complete",
    "form_start", "form_submit",
}
RESERVED_PREFIXES = ("ga_", "google_", "firebase_")
# page_view is left out on purpose: single-page apps often send it by hand
RESERVED_EVENTS = AUTOMATIC_EVENTS - {"page_view", "video_complete"} | {"error", "in_app_purchase"}
PII_WORDS = {"email", "mail", "phone", "telephone", "mobile", "firstname", "lastname", "fullname",
             "surname", "address", "birthdate", "birthday", "iban", "ssn"}
PII_PAIRS = ("first_name", "last_name", "full_name", "birth_date", "date_of_birth", "e_mail")
PURCHASE_REQUIRED = ("transaction_id", "value", "currency", "items")
MAX_COOKIE_SECONDS = 397 * 24 * 3600  # longest possible 13 months
REF = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")

# What to look up in the knowledge base for each rule
QUERIES = {
    "plan-event-missing": "create GA4 event tag for each custom event trigger generic event tag",
    "plan-event-unverified": "read the collect hits in the Network tab event name en",
    "plan-event-automatic": "enhanced measurement events toggled in data stream settings",
    "event-not-in-plan": "tracking plan undocumented events single source of truth",
    "event-name-invalid": "event naming rules letters numbers underscores 40 characters",
    "event-name-reserved": "reserved event names",
    "purchase-incomplete": "purchase event parameters transaction_id currency",
    "possible-pii": "personally identifiable information email phone",
    "multiple-measurement-ids": "measurement ID matches data stream",
    "google-tag-missing": "Google tag and GA4 event tags set up",
    "legacy-universal-analytics": "Universal Analytics stopped processing",
    "vendor-without-consent": "additional consent checks require consent for tag to fire",
    "consent-not-reviewed": "additional consent checks not set no additional consent required",
    "returning-visitors-at-risk": "returning visitors stored consent restored after Initialization trigger",
    "cookie-too-long": "_ga cookie lifetime 13 months CNIL",
    "cookie-default-lifetime": "_ga cookie lifetime 13 months CNIL",
    "internal-traffic-unverified": "internal traffic traffic_type tt parameter",
    "tag-without-trigger": "a trigger defines when a tag fires",
    "broken-reference": "variable holds a value used by tags and triggers",
    "stale-parameters": "data layer keeps old values stale parameters generic tag reset undefined",
    "unused-item": "container clean up unused items",
    "paused-tag": "container clean up unused items",
    "plan-name-mismatch": "event names are case sensitive naming rules",
    "plan-parameter-missing": "data layer variable reads event parameter",
    "duplicate-tag": "duplicate tags double counting",
    "duplicate-event": "duplicate events double counting",
}


@dataclass
class Finding:
    rule: str
    severity: str
    title: str
    detail: str
    fix: str
    items: list[str]

    @property
    def query(self) -> str:
        return QUERIES[self.rule]


def _snake(name: str) -> str:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def looks_like_pii(name: str) -> bool:
    snake = _snake(name)
    return bool(PII_WORDS & set(snake.split("_"))) or any(p in snake for p in PII_PAIRS)


def active_tags(c: Container, types) -> list[Tag]:
    return [t for t in c.tags if t.type in types and c.is_active(t)]


# ---------- What the container really sends ----------

class Sent:
    """Which GA4 events the active tags can send, and with which parameters."""

    def __init__(self, c: Container):
        self.c = c
        self.static: dict[str, list[Tag]] = defaultdict(list)
        self.dynamic: list[Tag] = []      # event name = {{Event}}, one tag for many events
        self.unresolved: list[Tag] = []   # event name comes from another variable
        for tag in active_tags(c, {"gaawe"}):
            name = c.resolve(tag.params.get("eventName", ""))
            if name in EVENT_VARIABLES:
                self.dynamic.append(tag)
            elif "{{" in name:
                self.unresolved.append(tag)
            elif name:
                self.static[name].append(tag)

    def tags_for(self, event: str) -> list[Tag]:
        found = list(self.static.get(event, []))
        for tag in self.dynamic:
            triggers = [self.c.trigger(i) for i in tag.firing]
            if any(t and t.matches(event) for t in triggers):
                found.append(tag)
        return found

    def uncertain(self) -> list[Tag]:
        """Tags that might send any event: we can't prove an event is missing."""
        open_ended = [t for t in self.dynamic
                      if any((tr := self.c.trigger(i)) and tr.type == "customevent"
                             and tr.matches("audit_probe_event") is None for i in t.firing)]
        return self.unresolved + open_ended

    def listed(self) -> dict[str, list[Tag]]:
        out = {k: list(v) for k, v in self.static.items()}
        for tag in self.dynamic:
            for i in tag.firing:
                trigger = self.c.trigger(i)
                for name in (trigger.listed_events() if trigger else None) or []:
                    if tag not in out.setdefault(name, []):
                        out[name].append(tag)
        return out


# ---------- Tracking plan ----------

def check_plan(c: Container, plan: list[PlannedEvent]) -> list[Finding]:
    sent = Sent(c)
    listed = sent.listed()
    planned = {e.name for e in plan}
    has_google_tag = bool(active_tags(c, GOOGLE_TAG_TYPES))
    findings, renamed = [], set()
    missing, unsure, automatic = [], [], []

    for event in plan:
        if sent.tags_for(event.name):
            continue
        twin = next((n for n in listed if n not in planned and _snake(n) == _snake(event.name)), None)
        if twin:
            renamed.add(twin)
            findings.append(Finding(
                "plan-name-mismatch", "high",
                f"Event name differs from the plan: `{twin}` instead of `{event.name}`",
                "GA4 event names are case sensitive, so these are two different events. "
                "Reports built on the planned name stay empty.",
                f"Rename the event to `{event.name}` in the container (and in the data layer if needed).",
                [t.name for t in listed[twin]],
            ))
        elif event.name in AUTOMATIC_EVENTS and has_google_tag:
            if event.name not in ("page_view", "first_visit", "session_start", "user_engagement"):
                automatic.append(event.name)
        elif sent.uncertain():
            unsure.append(event.name)
        else:
            missing.append(event.name)

    if missing:
        findings.append(Finding(
            "plan-event-missing", "high",
            f"{len(missing)} planned event(s) not sent by any active tag",
            "No active GA4 event tag in this container can send these events. They only reach GA4 "
            "if something outside GTM sends them, such as gtag.js in the page code.",
            "If nothing else sends them, add a GA4 event tag, or add the names to the trigger of your generic event tag.",
            missing,
        ))
    if unsure:
        findings.append(Finding(
            "plan-event-unverified", "low",
            f"{len(unsure)} planned event(s) can't be confirmed from the export",
            "Some tags build the event name from a variable or an open-ended trigger: "
            + ", ".join(f"`{t.name}`" for t in sent.uncertain()) + ".",
            "Trigger each event on the site and check the `en` parameter of the /g/collect hit.",
            unsure,
        ))
    if automatic:
        findings.append(Finding(
            "plan-event-automatic", "low",
            f"{len(automatic)} planned event(s) depend on enhanced measurement",
            "They are not sent by a tag. They exist only if enhanced measurement is on in GA4, "
            "which a GTM export doesn't show.",
            "Check Admin > Data streams > Enhanced measurement in GA4.",
            automatic,
        ))

    extra = [n for n in listed if n not in planned and n not in renamed and n not in AUTOMATIC_EVENTS]
    if extra:
        findings.append(Finding(
            "event-not-in-plan", "medium",
            f"{len(extra)} event(s) sent but not documented in the plan",
            "Nobody can tell from the plan what these events mean or whether they are still needed.",
            "Add them to the tracking plan, or remove them from the container.",
            extra,
        ))

    # Parameters set on the Google tag are shared with every event
    shared = {k for t in active_tags(c, GOOGLE_TAG_TYPES)
              for k in c.settings(t, "eventSettingsTable", "eventSettingsVariable")}
    shared |= {k for t in active_tags(c, GOOGLE_TAG_TYPES) for k in c.google_tag_config(t)}
    for event in plan:
        tags = sent.tags_for(event.name)
        gaps = []
        for tag in tags:
            lacking = [p for p in event.parameters if p not in c.event_params(tag) and p not in shared]
            if event.name == "purchase" and tag in sent.static.get("purchase", []):
                lacking = [p for p in lacking if p not in PURCHASE_REQUIRED]  # see check_purchase
            if lacking:
                gaps.append(f"{tag.name}: {', '.join(lacking)}")
        if gaps:
            findings.append(Finding(
                "plan-parameter-missing", "medium",
                f"`{event.name}` is sent without all its planned parameters",
                "The event will arrive in GA4, but these details will be empty.",
                "Add the parameters to the tag, using Data Layer Variables for the values.",
                gaps,
            ))
    return findings


# ---------- GA4 configuration ----------

def check_event_names(c: Container) -> list[Finding]:
    listed = Sent(c).listed()
    invalid = [n for n in listed if not re.fullmatch(r"[^\W\d_]\w*", n) or len(n) > 40
               or n.startswith(RESERVED_PREFIXES)]
    reserved = [n for n in listed if n in RESERVED_EVENTS]
    out = []
    if invalid:
        out.append(Finding(
            "event-name-invalid", "high", f"{len(invalid)} invalid GA4 event name(s)",
            "Names must start with a letter, contain only letters, numbers and underscores, "
            "stay within 40 characters and avoid reserved prefixes.",
            "Rename them in snake_case.", invalid,
        ))
    if reserved:
        out.append(Finding(
            "event-name-reserved", "medium", f"{len(reserved)} event(s) use a name GA4 reserves",
            "GA4 collects these events itself. Sending your own version can create an error or mix two sources.",
            "Use your own name, for example `contact_form_submit` instead of `form_submit`.",
            reserved,
        ))
    return out


def check_purchase(c: Container) -> list[Finding]:
    gaps = []
    for tag in Sent(c).static.get("purchase", []):
        lacking = [p for p in PURCHASE_REQUIRED if p not in c.event_params(tag)]
        if lacking:
            gaps.append(f"{tag.name}: {', '.join(lacking)}")
    return [Finding(
        "purchase-incomplete", "high", "`purchase` is missing required ecommerce data",
        "Without `transaction_id`, purchases can be counted twice. Without `currency`, revenue isn't calculated.",
        "Tick \"Send Ecommerce data\" on the tag (source: Data Layer), or map each parameter.",
        gaps,
    )] if gaps else []


def check_pii(c: Container) -> list[Finding]:
    hits = []
    for tag in active_tags(c, {"gaawe"} | GOOGLE_TAG_TYPES):
        params = c.event_params(tag) if tag.type == "gaawe" else c.google_tag_config(tag)
        params = {**params, **table_to_dict(tag.params.get("userProperties"))}
        for name, value in params.items():
            refs = REF.findall(str(value))
            if looks_like_pii(name) or any(looks_like_pii(r) for r in refs):
                hits.append(f"{tag.name}: {name} = {value}")
    return [Finding(
        "possible-pii", "high", f"{len(hits)} parameter(s) look like personal data",
        "Google forbids sending personally identifiable information to Analytics. "
        "This check reads names only, so confirm with the real values.",
        "Remove the parameter, or replace it with something that doesn't identify a person.",
        hits,
    )] if hits else []


def check_measurement(c: Container) -> list[Finding]:
    out = []
    ids = defaultdict(list)
    for tag in active_tags(c, GOOGLE_TAG_TYPES | {"gaawe"}):
        for key in ("tagId", "measurementId", "measurementIdOverride"):
            value = c.resolve(tag.params.get(key, ""))
            if re.fullmatch(r"G-[A-Z0-9]+", value):
                ids[value].append(tag.name)
    if len(ids) > 1:
        out.append(Finding(
            "multiple-measurement-ids", "medium", f"{len(ids)} different GA4 measurement IDs",
            "If this isn't deliberate, part of your data goes to another property.",
            "Keep one ID in a Constant variable and use it in every tag.",
            [f"{i}: {', '.join(names)}" for i, names in ids.items()],
        ))
    events = active_tags(c, {"gaawe"})
    if events and not active_tags(c, GOOGLE_TAG_TYPES):
        out.append(Finding(
            "google-tag-missing", "medium", "No active Google tag in this container",
            "GA4 event tags expect a Google tag to set up the configuration first. "
            "It may be hard-coded on the site: the export can't tell.",
            "Add a Google tag, or confirm that gtag.js is installed on the page.",
            [t.name for t in events],
        ))
    legacy = [t.name for t in c.tags if t.type == "ua"]
    if legacy:
        out.append(Finding(
            "legacy-universal-analytics", "medium", f"{len(legacy)} Universal Analytics tag(s)",
            "Universal Analytics no longer processes data. These tags only add weight.",
            "Delete them.", legacy,
        ))
    return out


def check_duplicates(c: Container) -> list[Finding]:
    out, exact = [], set()
    groups = defaultdict(list)
    for tag in c.tags:
        if c.is_active(tag):
            settings = {k: sorted(v, key=str) if isinstance(v, list) else v for k, v in tag.params.items()}
            groups[json.dumps([tag.type, settings, sorted(tag.firing)], sort_keys=True)].append(tag.name)
    for names in groups.values():
        if len(names) > 1:
            exact.add(frozenset(names))
            out.append(Finding(
                "duplicate-tag", "high", f"{len(names)} identical tags",
                "Same type, same settings, same triggers: the same data is sent several times.",
                "Keep one and delete the others.", names,
            ))

    # Two different tags that send the same GA4 event at the same moment
    moments = defaultdict(list)
    for event, tags in Sent(c).listed().items():
        for tag in tags:
            for i in tag.firing:
                trigger = c.trigger(i)
                keys = {("trigger", i)}
                if trigger and not trigger.has_extra_filter:
                    names = trigger.listed_events() or []
                    is_dynamic = c.resolve(tag.params.get("eventName", "")) in EVENT_VARIABLES
                    keys |= {("event", n) for n in names if not is_dynamic or n == event}
                for key in keys:
                    if tag.name not in moments[(event, key)]:
                        moments[(event, key)].append(tag.name)
    reported = set()
    for (event, _), names in moments.items():
        group = frozenset(names)
        if len(names) > 1 and group not in exact and (event, group) not in reported:
            reported.add((event, group))
            out.append(Finding(
                "duplicate-event", "high", f"`{event}` is sent by {len(names)} tags at the same time",
                "One user action creates several events, which inflates your numbers.",
                "Keep a single tag for this event.", names,
            ))
    return out


# ---------- Data layer ----------

def check_stale_parameters(c: Container) -> list[Finding]:
    """One tag for several events: a value pushed by one event can leave with the next one."""
    hits = []
    for tag in Sent(c).dynamic:
        triggers = [c.trigger(i) for i in tag.firing]
        listed = {n for t in triggers if t for n in t.listed_events() or []}
        open_ended = any(t and t.listed_events() is None for t in triggers)
        if len(listed) < 2 and not open_ended:
            continue
        kept = [name for name, value in c.event_params(tag).items()
                if (var := c.variable(value)) and var.type == "v"]
        if kept:
            hits.append(f"{tag.name}: {', '.join(kept)}")
    return [Finding(
        "stale-parameters", "medium", "One tag for several events: check for stale parameters",
        "GTM keeps data layer values until something overwrites them. If an event doesn't set all these "
        "parameters, it can leave with values from an earlier event. The export can't show how the page "
        "pushes its events, so this is a point to verify.",
        "In the page code, reset every parameter to `undefined` in each push. Then trigger two different "
        "events in a row and read the second /g/collect hit.",
        hits,
    )] if hits else []


# ---------- Consent ----------

def check_consent(c: Container) -> list[Finding]:
    out, vendors, unknown = [], [], []
    for tag in c.tags:
        if not c.is_active(tag) or tag.type in BUILT_IN_CONSENT_TYPES or tag.consent_status == "needed":
            continue
        if tag.firing == [CONSENT_INIT]:
            continue  # this is where consent banners and default states belong
        text = json.dumps(tag.raw)
        vendor = next((v for v, pattern in VENDORS.items() if re.search(pattern, text)), None)
        if vendor:
            vendors.append(f"{tag.name} ({vendor})")
        elif tag.consent_status != "notneeded":  # "not needed" is an explicit choice: respect it
            unknown.append(tag.name)
    if vendors:
        out.append(Finding(
            "vendor-without-consent", "high", f"{len(vendors)} marketing tag(s) with no consent check in GTM",
            "These tags don't follow Consent Mode by themselves. Unless a trigger or your banner blocks them, "
            "they run before the visitor has agreed.",
            "In Advanced Settings > Consent Settings, require the right consent type (often `ad_storage`).",
            vendors,
        ))
    if unknown:
        out.append(Finding(
            "consent-not-reviewed", "medium", f"{len(unknown)} tag(s) with consent settings never reviewed",
            "Their consent status is still \"Not set\", so nobody has recorded whether they need consent.",
            "Choose \"Require additional consent\" or \"No additional consent required\" for each one.",
            unknown,
        ))

    trapped = [t.name for t in active_tags(c, GOOGLE_TAG_TYPES)
               if t.consent_status == "needed" and t.firing
               and set(t.firing) <= {INITIALIZATION, ALL_PAGES, CONSENT_INIT}]
    if trapped:
        out.append(Finding(
            "returning-visitors-at-risk", "high", "Returning visitors may never be measured",
            "The Google tag requires consent but only fires on page load. If the banner restores a stored choice "
            "after that moment, the tag is blocked and doesn't fire again on the page.",
            "Also fire the tag on an event pushed when consent becomes known, for example `consent_update`. "
            "Then test a return visit.",
            trapped,
        ))
    return out


def check_google_tag(c: Container) -> list[Finding]:
    out, no_limit, too_long, internal = [], [], [], []
    for tag in active_tags(c, GOOGLE_TAG_TYPES):
        config = c.google_tag_config(tag)
        expires = c.resolve(config.get("cookie_expires", ""))
        if not expires:
            no_limit.append(tag.name)
        elif expires.isdigit() and int(expires) > MAX_COOKIE_SECONDS:
            too_long.append(f"{tag.name}: {int(expires) // 86400} days")
        if "traffic_type" in config:
            internal.append(tag.name)
    if too_long:
        out.append(Finding(
            "cookie-too-long", "medium", "Analytics cookie set to more than 13 months",
            "This is longer than the 13 months the CNIL gives for audience measurement cookies.",
            "Set `cookie_expires` to 34128000 (395 days) or less.", too_long,
        ))
    if no_limit:
        out.append(Finding(
            "cookie-default-lifetime", "low", "Analytics cookie lifetime not set in GTM",
            "The `_ga` cookie lasts 2 years by default, unless it was changed in the GA4 interface.",
            "If you follow the CNIL's 13 months, set `cookie_expires` to 34128000 on the Google tag.",
            no_limit,
        ))
    if internal:
        out.append(Finding(
            "internal-traffic-unverified", "low", "`traffic_type` is set in the tag configuration",
            "Being configured in GTM doesn't prove it is sent. If it isn't, your own visits stay in the reports.",
            "Look for `tt=internal` in the /g/collect hits from your own browser.",
            internal,
        ))
    return out


# ---------- Container hygiene ----------

def check_hygiene(c: Container) -> list[Finding]:
    out = []
    dead = [t.name for t in c.tags if not t.paused and not c.is_active(t)]
    if dead:
        out.append(Finding(
            "tag-without-trigger", "high", f"{len(dead)} tag(s) without a trigger",
            "They never fire, so whatever they should measure is missing.",
            "Add a trigger, or delete them.", dead,
        ))

    known = {v.name for v in c.variables} | c.built_in_variables
    broken = []
    for kind, objects in (("tag", c.tags), ("trigger", c.triggers), ("variable", c.variables)):
        for obj in objects:
            for ref in sorted(set(REF.findall(json.dumps(obj.raw, ensure_ascii=False)))):
                if ref not in known and not ref.startswith("_"):
                    broken.append(f"{kind} {obj.name}: {{{{{ref}}}}}")
    trigger_ids = {t.id for t in c.triggers} | BUILT_IN_TRIGGERS
    for tag in c.tags:
        broken += [f"tag {tag.name}: trigger {i}" for i in tag.firing + tag.blocking if i not in trigger_ids]
    if broken:
        out.append(Finding(
            "broken-reference", "high", f"{len(broken)} reference(s) to something that doesn't exist",
            "The variable or trigger was renamed, deleted or never enabled, so the value will be empty.",
            "Fix the name, or enable the built-in variable.", broken,
        ))

    used = {i for t in c.tags for i in t.firing + t.blocking}
    for t in c.triggers:
        if t.type == "triggergroup":
            used |= set(re.findall(r'"value":\s*"(\d+)"', json.dumps(t.raw)))
    unused = [f"trigger {t.name}" for t in c.triggers if t.id not in used]
    for var in c.variables:
        others = [x.raw for x in c.tags + c.triggers] + [v.raw for v in c.variables if v is not var]
        if var.name not in REF.findall(json.dumps(others, ensure_ascii=False)):
            unused.append(f"variable {var.name}")
    if unused:
        out.append(Finding(
            "unused-item", "low", f"{len(unused)} unused trigger(s) or variable(s)",
            "They don't break anything, but they make the container harder to understand.",
            "Delete them after checking that nobody plans to use them.", unused,
        ))
    paused = [t.name for t in c.tags if t.paused]
    if paused:
        out.append(Finding(
            "paused-tag", "low", f"{len(paused)} paused tag(s)", "Paused tags send nothing.",
            "Turn them back on or delete them.", paused,
        ))
    return out


CHECKS = (check_event_names, check_purchase, check_pii, check_measurement, check_duplicates, check_stale_parameters,
          check_consent, check_google_tag, check_hygiene)


def run_audit(c: Container, plan: list[PlannedEvent] | None = None) -> list[Finding]:
    findings = check_plan(c, plan) if plan else []
    for check in CHECKS:
        findings += check(c)
    return sorted(findings, key=lambda f: SEVERITIES.index(f.severity))
