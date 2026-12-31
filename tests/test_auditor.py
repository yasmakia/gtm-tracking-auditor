import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "examples"))

import build_example as ex  # noqa: E402
from auditor.container import ContainerError, parse_container  # noqa: E402
from auditor.explain import MAX_EXPLAINED, attach_passages, explain  # noqa: E402
from auditor.plan import PlanError, load_plan, parse_plan  # noqa: E402
from auditor.report import to_markdown  # noqa: E402
from auditor.rules import looks_like_pii, run_audit  # noqa: E402


def container(tags=(), triggers=(), variables=(), built_in=("Event",)):
    return parse_container({"containerVersion": {
        "container": {"name": "test", "usageContext": ["WEB"]},
        "tag": list(tags), "trigger": list(triggers), "variable": list(variables),
        "builtInVariable": [{"name": n} for n in built_in]}})


def google_tag(firing=("10",), consent=None, **config):
    config = {"cookie_expires": "34128000", **config}
    return ex.tag(1, "Google tag", "googtag", [ex.text("tagId", "G-TEST1"), ex.table("configSettingsTable", config)],
                  list(firing), consent=consent)


def event_tag(i, name, event, firing, params=None, extra=(), **kw):
    return ex.tag(i, name, "gaawe", [ex.text("eventName", event), ex.table("eventSettingsTable", params or {}), *extra],
                  list(firing), **kw)


def rules(c, plan=None):
    return {f.rule: f for f in run_audit(c, parse_plan(plan) if plan else None)}


CONSENT = ex.custom_event(10, "CE - consent", "EQUALS", "consent_update")


def test_clean_container_has_no_findings():
    c = container(
        [google_tag(consent=["analytics_storage"]), event_tag(2, "Generic", "{{Event}}", ["11"], {"plan": "x"})],
        [CONSENT, ex.custom_event(11, "CE - all", "MATCH_REGEX", "^(sign_up|login)$")])
    assert rules(c, "event_name,parameters\nsign_up,plan\nlogin,\npage_view,\n") == {}


def test_example_finds_every_planted_mistake():
    c = parse_container(ex.container)
    found = {f.rule for f in run_audit(c, load_plan(ROOT / "examples/tracking_plan.csv"))}
    assert found == {
        "plan-name-mismatch", "plan-event-missing", "plan-event-automatic", "plan-parameter-missing",
        "event-not-in-plan", "stale-parameters", "purchase-incomplete", "possible-pii", "duplicate-event",
        "vendor-without-consent", "consent-not-reviewed", "returning-visitors-at-risk",
        "tag-without-trigger", "broken-reference", "legacy-universal-analytics",
        "cookie-default-lifetime", "internal-traffic-unverified", "unused-item", "paused-tag"}


def test_example_file_is_up_to_date():
    assert json.loads((ROOT / "examples/container.json").read_text(encoding="utf-8")) == ex.container


def test_api_format_gives_the_same_result_as_an_export():
    """The GTM API writes 'customEvent' where an export writes 'CUSTOM_EVENT'."""
    def camel(node):
        if isinstance(node, list):
            return [camel(x) for x in node]
        if isinstance(node, dict):
            out = {}
            for k, v in node.items():
                if k in ("type", "consentStatus") and isinstance(v, str) and v.isupper():
                    first, *rest = v.lower().split("_")
                    v = first + "".join(w.title() for w in rest)
                out[k] = camel(v)
            return out
        return node
    api = parse_container(camel(copy.deepcopy(ex.container)))
    export = parse_container(ex.container)
    assert [(f.rule, f.items) for f in run_audit(api)] == [(f.rule, f.items) for f in run_audit(export)]


def test_tags_with_different_settings_tables_are_not_duplicates():
    triggers = [CONSENT, ex.custom_event(11, "CE - a", "EQUALS", "a_click")]
    tags = [event_tag(2, "A", "a_click", ["11"], {"plan": "x"}), event_tag(3, "B", "b_click", ["11"], {"plan": "x"})]
    assert "duplicate-tag" not in rules(container([google_tag(), *tags], triggers))
    tags[1] = event_tag(3, "B", "a_click", ["11"], {"plan": "x"})
    assert rules(container([google_tag(), *tags], triggers))["duplicate-tag"].items == ["A", "B"]


def test_open_ended_trigger_is_reported_as_unverified_not_missing():
    c = container([google_tag(), event_tag(2, "Generic", "{{Event}}", ["11"])],
                  [CONSENT, ex.custom_event(11, "CE", "MATCH_REGEX", "{{CONST - events}}")])
    found = rules(c, "event_name\nsign_up\n")
    assert "plan-event-unverified" in found and "plan-event-missing" not in found


@pytest.mark.parametrize("pattern, expected", [
    ("^(a|b)$", ["a", "b"]), ("^a|^b", ["a", "b"]), ("^a$|^b$", ["a", "b"]), ("a", ["a"]),
    ("^ga4.*", None), ("(a|b)_done", None)])
def test_event_names_listed_in_a_regex(pattern, expected):
    c = container(triggers=[ex.custom_event(11, "CE", "MATCH_REGEX", pattern)])
    assert c.triggers[0].listed_events() == expected


def test_personal_data_in_user_properties():
    tag = event_tag(2, "T", "sign_up", ["10"], extra=[{"type": "LIST", "key": "userProperties", "list": [
        {"type": "MAP", "map": [ex.text("name", "phone"), ex.text("value", "{{X}}")]}]}])
    assert rules(container([google_tag(), tag], [CONSENT]))["possible-pii"].items == ["T: phone = {{X}}"]


def test_paused_tag_does_not_cover_the_plan():
    c = container([google_tag(), event_tag(2, "Sign up", "sign_up", ["11"], paused=True)],
                  [CONSENT, ex.custom_event(11, "CE", "EQUALS", "sign_up")])
    assert rules(c, "event_name\nsign_up\n")["plan-event-missing"].items == ["sign_up"]


def test_parameters_from_a_shared_settings_variable_count():
    shared = ex.variable(1, "Shared", "gtes", [ex.table("eventSettingsTable", {"plan": "x"})])
    tag = event_tag(2, "Sign up", "sign_up", ["11"], extra=[ex.text("eventSettingsVariable", "{{Shared}}")])
    c = container([google_tag(), tag], [CONSENT, ex.custom_event(11, "CE", "EQUALS", "sign_up")], [shared])
    assert rules(c, "event_name,parameters\nsign_up,plan\n") == {}


@pytest.mark.parametrize("event, regex, value, expected", [
    ("{{Event}}", "^(a|b)$", "{{DLV}}", True),
    ("{{Event}}", "^(a)$", "{{DLV}}", False),       # one event only
    ("{{Event}}", "^(a|b)$", "fixed", False),       # not read from the data layer
    ("a", "^(a|b)$", "{{DLV}}", False)])            # not a generic tag
def test_stale_parameters(event, regex, value, expected):
    c = container([google_tag(), event_tag(2, "T", event, ["11"], {"p": value})],
                  [CONSENT, ex.custom_event(11, "CE", "MATCH_REGEX", regex)],
                  [ex.variable(1, "DLV", "v", [ex.text("name", "p")])])
    assert ("stale-parameters" in rules(c)) is expected


def test_purchase_with_ecommerce_data_is_complete():
    tag = event_tag(2, "Purchase", "purchase", ["11"],
                    extra=[{"type": "BOOLEAN", "key": "sendEcommerceData", "value": "true"}])
    c = container([google_tag(), tag], [CONSENT, ex.custom_event(11, "CE", "EQUALS", "purchase")])
    assert rules(c, "event_name,parameters\npurchase,transaction_id;value;currency;items\n") == {}


def test_returning_visitor_trap_depends_on_the_trigger():
    trapped = container([google_tag([ex.INITIALIZATION], consent=["analytics_storage"])])
    fixed = container([google_tag(["10"], consent=["analytics_storage"])], [CONSENT])
    assert "returning-visitors-at-risk" in rules(trapped)
    assert "returning-visitors-at-risk" not in rules(fixed)


@pytest.mark.parametrize("consent, extra, expected", [
    (None, {}, "vendor-without-consent"),
    (["ad_storage"], {}, None),
    (None, {"consentSettings": {"consentStatus": "NOT_NEEDED"}}, "vendor-without-consent"),
])
def test_vendor_pixel_needs_consent(consent, extra, expected):
    pixel = {**ex.tag(2, "Pixel", "html", [ex.text("html", ex.META)], [ex.ALL_PAGES], consent=consent), **extra}
    found = rules(container([google_tag(), pixel], [CONSENT]))
    assert set(found) == ({expected} if expected else set())


@pytest.mark.parametrize("seconds, expected", [("34128000", None), ("63072000", "cookie-too-long")])
def test_cookie_lifetime(seconds, expected):
    found = rules(container([google_tag(cookie_expires=seconds)], [CONSENT]))
    assert set(found) == ({expected} if expected else set())


@pytest.mark.parametrize("name, expected", [
    ("user_email", True), ("DLV - Phone", True), ("firstName", True),
    ("form_name", False), ("item_name", False), ("email_sent_count", True), ("smartphone_model", False)])
def test_pii_names(name, expected):
    assert looks_like_pii(name) is expected


@pytest.mark.parametrize("name, rule", [
    ("sign-up", "event-name-invalid"), ("2nd_step", "event-name-invalid"), ("ga_test", "event-name-invalid"),
    ("a" * 41, "event-name-invalid"), ("form_submit", "event-name-reserved")])
def test_event_names(name, rule):
    c = container([google_tag(), event_tag(2, "T", name, ["11"])],
                  [CONSENT, ex.custom_event(11, "CE", "EQUALS", "x")])
    assert rule in rules(c)


def test_plan_accepts_french_excel_csv():
    events = parse_plan("\ufeffEvent Name;Description;Parameters\nsign_up;Inscription;plan, method\n")
    assert events[0].name == "sign_up" and events[0].parameters == ["plan", "method"]


@pytest.mark.parametrize("text", ["", "name,parameters\nsign_up,\n", "event_name\n"])
def test_unusable_plan(text):
    with pytest.raises(PlanError):
        parse_plan(text)


@pytest.mark.parametrize("data", [[], {}, {"foo": 1},
                                  {"containerVersion": {"tag": [], "container": {"usageContext": ["SERVER"]}}}])
def test_unusable_container(data):
    with pytest.raises(ContainerError):
        parse_container(data)


# ---------- AI step, with a fake client ----------

def fake_client(reply, calls=None):
    def create(**kwargs):
        if calls is not None:
            calls.append(kwargs)
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=reply)])
    return SimpleNamespace(messages=SimpleNamespace(create=create))


def test_ai_cannot_invent_findings_or_sources():
    items = attach_passages(run_audit(parse_container(ex.container)))
    before = [e.finding for e in items]
    reply = json.dumps({"summary": "Fix consent first.", "findings": [
        {"id": 1, "impact": "Bad data.", "sources": [1, 9]}, {"id": 99, "impact": "Invented", "sources": [1]}]})
    assert explain(items, client=fake_client(f"```json\n{reply}\n```")) == "Fix consent first."
    assert [e.finding for e in items] == before
    assert items[0].impact == "Bad data." and items[0].cited == items[0].passages[:1]
    assert "Invented" not in to_markdown(parse_container(ex.container), items)


def test_ai_never_receives_the_raw_container():
    calls = []
    explain(attach_passages(run_audit(parse_container(ex.container))),
            client=fake_client('{"summary": "", "findings": []}', calls))
    prompt = calls[0]["messages"][0]["content"]
    assert "Meta Pixel" in prompt and "fbq(" not in prompt


def test_ai_is_told_the_totals_of_the_whole_audit():
    calls = []
    items = attach_passages(run_audit(parse_container(ex.container)))
    explain(items, client=fake_client('{"summary": "", "findings": []}', calls))
    assert len(items) > MAX_EXPLAINED  # otherwise this test proves nothing
    assert f'"all": {len(items)}' in calls[0]["messages"][0]["content"]


def test_names_from_the_file_cannot_inject_markdown():
    tag = event_tag(2, "x`](http://evil.example) <img>", "sign_up", [])
    c = container([google_tag(), tag], [CONSENT])
    report = to_markdown(c, attach_passages(run_audit(c)))
    assert "- `x'](http://evil.example) <img>`" in report
