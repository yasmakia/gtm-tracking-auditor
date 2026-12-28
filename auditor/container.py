"""Parse a Google Tag Manager container export into simple objects.

GTM exports from the interface use upper-case types ("TEMPLATE", "CUSTOM_EVENT"),
the GTM API uses camelCase ("template", "customEvent"). Both are supported.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

ALL_PAGES = "2147479553"
CONSENT_INIT = "2147479572"
INITIALIZATION = "2147479573"
BUILT_IN_TRIGGERS = {ALL_PAGES, CONSENT_INIT, INITIALIZATION}

EVENT_VARIABLES = {"{{_event}}", "{{Event}}"}  # both hold the data layer event name

# Fields added by "Send Ecommerce data" on a GA4 event tag
ECOMMERCE_PARAMS = {"items", "value", "currency", "transaction_id", "tax", "shipping", "coupon"}


class ContainerError(ValueError):
    """The file is not a usable GTM web container export."""


def norm(value) -> str:
    """'CUSTOM_EVENT' and 'customEvent' both become 'customevent'."""
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def read_params(params) -> dict:
    """Turn GTM's list of {type, key, value} into a plain dict, recursively."""
    out = {}
    for p in params or []:
        if "key" in p:
            out[p["key"]] = _read_value(p)
    return out


def _read_value(p):
    kind = norm(p.get("type"))
    if kind == "list":
        return [_read_value(x) for x in p.get("list", [])]
    if kind == "map":
        return read_params(p.get("map"))
    return str(p.get("value", "")).strip()


def table_to_dict(rows) -> dict:
    """GA4 settings tables: new format {parameter, parameterValue}, old format {name, value}."""
    out = {}
    for row in rows or []:
        if isinstance(row, dict):
            name = row.get("parameter") or row.get("name")
            if name:
                out[name] = row.get("parameterValue", row.get("value", ""))
    return out


@dataclass
class Tag:
    name: str
    type: str
    params: dict
    firing: list[str]
    blocking: list[str]
    paused: bool
    consent_status: str  # "needed", "notneeded" or "notset"
    consent_types: list[str]
    sequenced: list[str]  # tags this one calls before or after itself
    raw: dict = field(repr=False)


@dataclass
class Trigger:
    id: str
    name: str
    type: str
    event_conditions: list[tuple[str, str, bool]]  # (operator, value, negated)
    has_extra_filter: bool
    raw: dict = field(repr=False)

    def matches(self, event: str) -> bool | None:
        """Does this Custom Event trigger accept this event name? None = can't tell."""
        if self.type != "customevent" or not self.event_conditions:
            return None
        for op, value, negated in self.event_conditions:
            if "{{" in value:
                return None
            if op == "equals":
                ok = event == value
            elif op == "contains":
                ok = value in event
            elif op == "startswith":
                ok = event.startswith(value)
            elif op == "endswith":
                ok = event.endswith(value)
            elif op == "matchregex":
                try:
                    ok = re.search(value, event) is not None
                except re.error:
                    return None
            else:
                return None
            if ok == negated:
                return False
        return True

    def listed_events(self) -> list[str] | None:
        """Event names this trigger spells out: 'purchase' or '^(login|sign_up)$'. None = open-ended."""
        if self.type != "customevent" or len(self.event_conditions) != 1:
            return None
        op, value, negated = self.event_conditions[0]
        if negated:
            return None
        if op == "equals" and "{{" not in value:
            return [value]
        if op == "matchregex":
            m = re.fullmatch(r"\^?\((?:\?:)?([\w|]+)\)\$?", value)  # ^(a|b)$
            parts = m.group(1).split("|") if m else value.split("|")  # ^a$|^b$ or a|b
            names = [re.fullmatch(r"\^?(\w+)\$?", p) for p in parts if p]
            if names and all(names):
                return [n.group(1) for n in names]
        return None


@dataclass
class Variable:
    name: str
    type: str
    params: dict
    raw: dict = field(repr=False)


@dataclass
class Container:
    name: str
    public_id: str
    tags: list[Tag]
    triggers: list[Trigger]
    variables: list[Variable]
    built_in_variables: set[str]

    def __post_init__(self):
        self._triggers = {t.id: t for t in self.triggers}
        self._variables = {v.name: v for v in self.variables}

    def trigger(self, trigger_id: str) -> Trigger | None:
        return self._triggers.get(trigger_id)

    def variable(self, ref: str) -> Variable | None:
        """Look up '{{My variable}}'."""
        m = re.fullmatch(r"\{\{(.+)\}\}", str(ref).strip())
        return self._variables.get(m.group(1).strip()) if m else None

    def resolve(self, value: str) -> str:
        """Replace a reference to a Constant variable by its value."""
        var = self.variable(value)
        return var.params.get("value", value) if var and var.type == "c" else value

    def is_active(self, tag: Tag) -> bool:
        if tag.paused:
            return False
        called = {name for t in self.tags if not t.paused for name in t.sequenced}
        return bool(tag.firing) or tag.name in called

    def settings(self, tag: Tag, table_key: str, variable_key: str) -> dict:
        """Parameters set on the tag itself or through a shared settings variable."""
        out = {}
        var = self.variable(tag.params.get(variable_key, ""))
        if var:
            for key, rows in var.params.items():
                if isinstance(rows, list):
                    out.update(table_to_dict(rows))
        out.update(table_to_dict(tag.params.get(table_key)))
        return out

    def google_tag_config(self, tag: Tag) -> dict:
        out = self.settings(tag, "configSettingsTable", "configSettingsVariable")
        out.update(table_to_dict(tag.params.get("fieldsToSet")))  # older GA4 Configuration tags
        return out

    def event_params(self, tag: Tag) -> dict:
        out = self.settings(tag, "eventSettingsTable", "eventSettingsVariable")
        out.update(table_to_dict(tag.params.get("eventParameters")))
        if tag.params.get("sendEcommerceData") == "true":
            for name in ECOMMERCE_PARAMS:
                out.setdefault(name, "(ecommerce object)")
        return out


def _condition(f: dict) -> tuple[str, str, bool]:
    p = read_params(f.get("parameter"))
    return norm(f.get("type")), p.get("arg1", ""), p.get("negate") == "true"


def parse_container(data) -> Container:
    if not isinstance(data, dict):
        raise ContainerError("This is not a GTM container export.")
    cv = data.get("containerVersion", data)
    if not isinstance(cv, dict) or not any(k in cv for k in ("tag", "trigger", "variable")):
        raise ContainerError(
            "This is not a GTM container export. In GTM, use Admin > Export Container."
        )
    info = cv.get("container", {})
    context = [norm(c) for c in info.get("usageContext", [])]
    if context and "web" not in context:
        raise ContainerError("Only web containers are supported (this one is not).")

    tags = []
    for t in cv.get("tag", []):
        consent = t.get("consentSettings", {})
        types = _read_value(consent["consentType"]) if "consentType" in consent else []
        tags.append(Tag(
            name=t.get("name", "(no name)"),
            type=t.get("type", ""),
            params=read_params(t.get("parameter")),
            firing=[str(i) for i in t.get("firingTriggerId", [])],
            blocking=[str(i) for i in t.get("blockingTriggerId", [])],
            paused=bool(t.get("paused")),
            consent_status=norm(consent.get("consentStatus")) or "notset",
            consent_types=types if isinstance(types, list) else [types],
            sequenced=[s.get("tagName", "") for k in ("setupTag", "teardownTag") for s in t.get(k, [])],
            raw=t,
        ))
    triggers = [Trigger(
        id=str(t.get("triggerId")),
        name=t.get("name", "(no name)"),
        type=norm(t.get("type")),
        event_conditions=[_condition(f) for f in t.get("customEventFilter", [])],
        has_extra_filter=bool(t.get("filter")),
        raw=t,
    ) for t in cv.get("trigger", [])]
    variables = [Variable(v.get("name", "(no name)"), v.get("type", ""), read_params(v.get("parameter")), v)
                 for v in cv.get("variable", [])]
    return Container(
        name=info.get("name", "Unnamed container"),
        public_id=info.get("publicId", ""),
        tags=tags, triggers=triggers, variables=variables,
        built_in_variables={v.get("name", "") for v in cv.get("builtInVariable", [])},
    )


def load_container(path) -> Container:
    with open(path, encoding="utf-8-sig") as f:
        try:
            data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ContainerError(f"Invalid JSON file: {exc}") from exc
    return parse_container(data)
