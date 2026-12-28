"""Streamlit demo: upload a GTM export and a tracking plan, get an audit."""
import hashlib
import json
import os
from datetime import date
from pathlib import Path

import streamlit as st

from auditor.container import ContainerError, parse_container
from auditor.explain import attach_passages, explain
from auditor.plan import PlanError, parse_plan
from auditor.report import to_markdown
from auditor.rules import run_audit

EXAMPLES = Path(__file__).parent / "examples"
MAX_AI_PER_SESSION = 3
MAX_AI_PER_DAY = 50  # global cap to protect the API budget
COUNTER_FILE = Path("/tmp/auditor_usage.json")


def daily_count(increment: bool = False) -> int:
    today = str(date.today())
    try:
        data = json.loads(COUNTER_FILE.read_text())
    except (OSError, ValueError):
        data = {}
    if data.get("day") != today:
        data = {"day": today, "count": 0}
    if increment:
        data["count"] += 1
        COUNTER_FILE.write_text(json.dumps(data))
    return data["count"]


def has_api_key() -> bool:
    try:
        if "ANTHROPIC_API_KEY" in st.secrets:
            os.environ["ANTHROPIC_API_KEY"] = st.secrets["ANTHROPIC_API_KEY"]
    except FileNotFoundError:
        pass  # no secrets file when running locally
    return bool(os.getenv("ANTHROPIC_API_KEY"))


st.set_page_config(page_title="GTM Tracking Auditor", page_icon="🔎")
st.title("🔎 GTM Tracking Auditor")
st.write("Compare a Google Tag Manager container with its tracking plan, and find what makes the data wrong.")

source = st.radio("Container to audit", ["Try the example", "Upload my files"], horizontal=True)
container_bytes = plan_bytes = None
if source == "Try the example":
    container_bytes = (EXAMPLES / "container.json").read_bytes()
    plan_bytes = (EXAMPLES / "tracking_plan.csv").read_bytes()
    st.caption("A fictional shop with deliberate mistakes.")
else:
    file = st.file_uploader("GTM export (Admin > Export Container)", type="json")
    plan_file = st.file_uploader("Tracking plan, optional (CSV with an event_name column)", type="csv")
    container_bytes = file.getvalue() if file else None
    plan_bytes = plan_file.getvalue() if plan_file else None
    st.caption("The file is read in memory and this app doesn't save it. If you ask for AI explanations, "
               "the findings (including tag names) are sent to the Claude API, never the full export.")

if container_bytes:
    try:
        container = parse_container(json.loads(container_bytes.decode("utf-8-sig")))
        plan = parse_plan(plan_bytes.decode("utf-8-sig")) if plan_bytes else None
    except (ContainerError, PlanError) as exc:
        st.error(str(exc))
        st.stop()
    except ValueError:
        st.error("This file can't be read. Check that it is a JSON export and a CSV saved in UTF-8.")
        st.stop()

    items = attach_passages(run_audit(container, plan))
    language = st.selectbox("Language of the AI explanations", ["English", "French"])
    key = hashlib.sha256(container_bytes + (plan_bytes or b"") + language.encode()).hexdigest()
    saved = st.session_state.setdefault("explained", {})
    st.session_state.setdefault("ai_runs", 0)

    if items and has_api_key():
        if st.button("Explain with AI", type="primary", disabled=key in saved):
            if st.session_state.ai_runs >= MAX_AI_PER_SESSION or daily_count() >= MAX_AI_PER_DAY:
                st.warning("The demo limit for AI explanations is reached. The audit below is complete without them.")
            else:
                with st.spinner("Claude is reading the findings..."):
                    st.session_state.ai_runs += 1
                    daily_count(increment=True)
                    try:
                        saved[key] = (explain(items, language), items)
                    except Exception as exc:  # never show a traceback to visitors
                        print(f"AI error: {exc!r}")
                        st.error("AI explanations are unavailable right now. The audit below is still complete.")
                if key in saved:
                    st.rerun()  # disables the button, so the same audit isn't paid for twice
    elif items:
        st.info("AI explanations are off (no API key). The audit itself doesn't need them.")

    summary, items = saved.get(key, ("", items))
    report = to_markdown(container, items, summary, has_plan=plan is not None)
    st.download_button("Download the report", report, "gtm-audit.md", "text/markdown")
    st.markdown(report)
