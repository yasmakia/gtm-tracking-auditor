"""Generate examples/container.json, a fictional shop with deliberate mistakes.

The structure follows a real GTM export (upper-case types, consentSettings...).
"""
import json
from pathlib import Path

ALL_PAGES, INITIALIZATION = "2147479553", "2147479573"


def text(key, value):
    return {"type": "TEMPLATE", "key": key, "value": value}


def table(key, rows):
    return {"type": "LIST", "key": key, "list": [
        {"type": "MAP", "map": [text("parameter", k), text("parameterValue", v)]} for k, v in rows.items()]}


def tag(i, name, kind, params, firing, consent=None, **extra):
    settings = {"consentStatus": "NOT_SET"}
    if consent:
        settings = {"consentStatus": "NEEDED", "consentType": {
            "type": "LIST", "list": [{"type": "TEMPLATE", "value": c} for c in consent]}}
    out = {"accountId": "1", "containerId": "1", "tagId": str(i), "name": name, "type": kind, "parameter": params}
    if firing:
        out["firingTriggerId"] = firing
    return {**out, "tagFiringOption": "ONCE_PER_EVENT", "consentSettings": settings, **extra}


def custom_event(i, name, op, value):
    return {"accountId": "1", "containerId": "1", "triggerId": str(i), "name": name, "type": "CUSTOM_EVENT",
            "customEventFilter": [{"type": op, "parameter": [text("arg0", "{{_event}}"), text("arg1", value)]}]}


def variable(i, name, kind, params):
    return {"accountId": "1", "containerId": "1", "variableId": str(i), "name": name, "type": kind,
            "parameter": params}


GA4 = text("measurementIdOverride", "{{CONST - GA4 ID}}")
META = "<script>!function(f,b,e,v,n,t,s){/* ... */}(window,document,'script'," \
       "'https://connect.facebook.net/en_US/fbevents.js');fbq('init','000000');fbq('track','PageView');</script>"

container = {"exportFormatVersion": 2, "exportTime": "2026-12-28 10:00:00", "containerVersion": {
    "accountId": "1", "containerId": "1", "containerVersionId": "0",
    "container": {"accountId": "1", "containerId": "1", "name": "demo-shop.example",
                  "publicId": "GTM-DEMO123", "usageContext": ["WEB"]},
    "tag": [
        tag(1, "Google tag", "googtag",
            [text("tagId", "{{CONST - GA4 ID}}"), table("configSettingsTable", {"traffic_type": "internal"})],
            [INITIALIZATION], consent=["analytics_storage"]),
        tag(2, "GA4 - Generic events", "gaawe",
            [text("eventName", "{{Event}}"), GA4,
             table("eventSettingsTable", {"cta_name": "{{DLV - cta_name}}", "form_name": "{{DLV - form_name}}"})],
            ["10"]),
        tag(3, "GA4 - Purchase", "gaawe",
            [text("eventName", "purchase"), GA4, {"type": "BOOLEAN", "key": "sendEcommerceData", "value": "false"},
             table("eventSettingsTable", {"value": "{{DLV - value}}", "currency": "EUR"})], ["11"]),
        tag(4, "GA4 - Newsletter", "gaawe",
            [text("eventName", "Newsletter_Signup"), GA4,
             table("eventSettingsTable", {"user_email": "{{DLV - email}}"})], ["12"]),
        tag(5, "GA4 - Lead", "gaawe",
            [text("eventName", "generate_lead"), GA4,
             table("eventSettingsTable", {"form_name": "{{DLV - form_name}}"})], ["13"]),
        tag(6, "Meta Pixel - PageView", "html", [text("html", META)], [ALL_PAGES]),
        tag(7, "Chat widget", "html", [text("html", "<script src='https://chat.example.com/w.js'></script>")],
            [ALL_PAGES]),
        tag(8, "GA4 - Video", "gaawe", [text("eventName", "demo_video_play"), GA4], []),
        tag(9, "UA - Pageview", "ua", [text("trackingId", "UA-0000000-1")], [ALL_PAGES], paused=True),
    ],
    "trigger": [
        custom_event(10, "CE - Generic events", "MATCH_REGEX", "^(cta_click|generate_lead|quiz_done)$"),
        custom_event(11, "CE - purchase", "EQUALS", "purchase"),
        custom_event(12, "CE - newsletter", "EQUALS", "newsletter"),
        custom_event(13, "CE - lead", "EQUALS", "generate_lead"),
        custom_event(14, "CE - old popup", "EQUALS", "popup_open"),
    ],
    "variable": [
        variable(1, "CONST - GA4 ID", "c", [text("value", "G-DEMO12345")]),
        variable(2, "DLV - cta_name", "v", [text("name", "cta_name")]),
        variable(3, "DLV - value", "v", [text("name", "ecommerce.value")]),
        variable(4, "DLV - email", "v", [text("name", "user.email")]),
    ],
    "builtInVariable": [{"accountId": "1", "containerId": "1", "type": "EVENT", "name": "Event"}],
}}

if __name__ == "__main__":
    path = Path(__file__).parent / "container.json"
    path.write_text(json.dumps(container, indent=2) + "\n", encoding="utf-8")
