"""Streamlit streaming UI — Vodafone-branded.

Talks to the gateway over HTTP only. Consumes the NDJSON stream and drives native
Streamlit widgets (status, tabs, metrics, progress, toast — all React components)
so the pipeline animates live. Models are served locally by Ollama (open-source).

Note: every st.markdown HTML snippet is a SINGLE LINE — indented multi-line HTML is
parsed by Markdown as a code block (which is the bug that showed raw <div> text).
"""
from __future__ import annotations

import base64
import json
import os

import requests
import streamlit as st

GATEWAY = os.getenv("GATEWAY_URL", "http://localhost:8000")
RED = "#E60000"

STAGES = [
    ("orchestrator", "🧭", "Orchestrator", "Decomposes the problem"),
    ("research", "🔎", "Research", "Web + vector DB"),
    ("multimodal", "🖼️", "Multimodal", "Reads the visual"),
    ("critic", "🛡️", "Critic", "Validates & scores"),
    ("summariser", "📝", "Summariser", "Final answer"),
]

st.set_page_config(page_title="Multi Agentic Chatbot · Agentic Research", page_icon="🔴", layout="wide")

# CSS must be left-aligned (no indentation) or Markdown renders it as code.
st.markdown(
"""
<style>
:root{--vf-red:#E60000;--vf-red2:#ff2b2b;--panel:#121317;--line:#262a30;--muted:#9aa0a6}
.block-container{padding-top:1.2rem;max-width:1140px}
/* kill Streamlit's default (teal) accents -> Vodafone red */
a,a:visited{color:var(--vf-red2)!important}
[data-testid="stHeader"]{background:transparent}
.vf-hero{display:flex;align-items:center;gap:18px;background:linear-gradient(120deg,#E60000 0%,#b00000 55%,#6a0000 100%);padding:22px 28px;border-radius:18px;box-shadow:0 14px 38px rgba(230,0,0,.30)}
.vf-hero .ttl{font-size:33px;font-weight:800;color:#fff;letter-spacing:.2px;line-height:1.08}
.vf-hero .sub{font-size:15px;color:#ffe4e4;margin-top:6px}
.vf-tag{color:var(--muted);font-size:12.5px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;margin:12px 0 4px 2px}
hr{border-color:var(--line)}
/* labels */
.stTextArea label p,.stSelectbox label p,.stFileUploader label p{font-size:16px!important;font-weight:700!important;color:#eceef0!important}
.stTextArea textarea{font-size:16px!important;border-radius:12px!important}
.stTextArea textarea:focus{border-color:var(--vf-red)!important;box-shadow:0 0 0 1px var(--vf-red)!important}
/* primary button: solid red, strong override */
.stButton>button,button[kind="primary"],button[kind="primaryFormSubmit"],[data-testid="stBaseButton-primary"]{
  background:var(--vf-red)!important;color:#fff!important;border:0!important;font-weight:800!important;
  font-size:17px!important;border-radius:12px!important;padding:12px 0!important;box-shadow:0 6px 18px rgba(230,0,0,.35)!important}
.stButton>button:hover,[data-testid="stBaseButton-primary"]:hover{background:var(--vf-red2)!important}
/* upload + secondary buttons */
[data-testid="stFileUploader"] button,[data-testid="stBaseButton-secondary"]{
  border:1px solid #3a3f46!important;color:#e6e7e9!important;border-radius:10px!important}
[data-testid="stFileUploaderDropzone"]{background:#101216;border:1px dashed #34393f;border-radius:12px}
/* sidebar */
section[data-testid="stSidebar"]{background:#0e0f12;border-right:1px solid var(--line)}
section[data-testid="stSidebar"] h3{font-size:17px}
/* chips + dots */
.pill{display:inline-block;background:#241013;color:#ff8a8a;border:1px solid #5a1f23;border-radius:999px;padding:4px 12px;font-size:13px;margin:3px}
.adot{height:10px;width:10px;border-radius:50%;display:inline-block;margin-right:9px;box-shadow:0 0 8px rgba(0,0,0,.4)}
/* metrics */
div[data-testid="stMetric"]{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:12px 16px}
div[data-testid="stMetricValue"]{font-size:26px;color:#fff}
div[data-testid="stMetricLabel"] p{font-size:13px;color:var(--muted)}
/* result card + headings */
h3{font-size:23px;font-weight:800}
.stTabs [data-baseweb="tab"]{font-size:15px;font-weight:600}
.stTabs [aria-selected="true"]{color:var(--vf-red2)!important}
[data-testid="stProgress"] div[role="progressbar"]>div{background:var(--vf-red)!important}
.vf-foot{color:#6b7077;font-size:12px;text-align:center;margin-top:30px}
.vf-log{background:#0a0b0d;border:1px solid #23262b;border-radius:12px;padding:12px 14px;max-height:300px;overflow-y:auto;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
.vf-logrow{font-size:13px;color:#c9cdd2;line-height:1.7;white-space:pre-wrap;border-bottom:1px solid #15171a;padding:1px 0}
.vf-logrow:last-child{color:#ff8a8a}
</style>
""",
    unsafe_allow_html=True,
)

LOGO = '<svg width="46" height="46" viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg"><circle cx="50" cy="50" r="49" fill="#fff"/><path d="M62 18 C40 20 25 38 25 58 c0 16 12 26 26 26 3 0 6 -0.4 9 -1.2 C50 86 44 74 47 63 C50 52 60 47 70 49 C66 33 64 24 62 18 Z" fill="#E60000"/></svg>'

st.markdown(
    f'<div class="vf-hero">{LOGO}<div><div class="ttl">Agentic Research Platform</div>'
    f'<div class="sub">Multi-agent research over A2A · orchestrator · research · multimodal · critic · summariser</div></div></div>',
    unsafe_allow_html=True,
)
st.markdown('<div class="vf-tag">Multi Agentic &amp; ConversationalAI</div>', unsafe_allow_html=True)


def _get(path: str):
    try:
        return requests.get(f"{GATEWAY}{path}", timeout=10).json()
    except Exception as exc:
        return {"error": str(exc)}


cfg = _get("/config")

# ---------------- Sidebar ----------------
with st.sidebar:
    st.subheader("⚙️ Engine")
    if "error" in cfg:
        st.error(f"Gateway unreachable at {GATEWAY}")
        llm_name, vis_name, emb_name = "llama3.2", "llava", "nomic-embed-text"
    else:
        llm_name = cfg.get("llm", "llama3.2")
        vis_name = cfg.get("vision", "llava")
        emb_name = cfg.get("embeddings", "nomic-embed-text")

    st.markdown(
        '<span class="adot" style="background:#37c172"></span>'
        '<b>Ollama</b> · local &amp; open-source',
        unsafe_allow_html=True,
    )
    st.caption(f"**LLM:** `{llm_name}`  ·  **Vision:** `{vis_name}`")
    st.caption(f"**Embeddings:** `{emb_name}`")

    st.divider()
    st.subheader("🛰️ Agents (A2A)")
    agents = _get("/agents")
    if isinstance(agents, dict) and "error" not in agents:
        for name, ainfo in agents.items():
            ok = "error" not in ainfo
            color = "#37c172" if ok else "#ff4d4d"
            label = ainfo.get("name", name) if ok else f"{name} (down)"
            st.markdown(
                f'<span class="adot" style="background:{color}"></span>{label}',
                unsafe_allow_html=True,
            )
    st.caption("Each agent is an independent A2A microservice.")


# ---------------- Input (card) ----------------
with st.container(border=True):
    query = st.text_area(
        "Research question",
        value="What are the main drivers of telecom customer churn?",
        height=92,
    )
    upload = st.file_uploader(
        "Optional visual input (chart / screenshot / PDF)",
        type=["png", "jpg", "jpeg", "webp", "pdf"],
    )
    run = st.button("🚀 Run research", type="primary", use_container_width=True)


def step_label(states: dict) -> str:
    parts = []
    for key, ic, title, _ in STAGES:
        s = states.get(key)
        mark = "✅" if s == "done" else ("🔄" if s == "active" else "⚪")
        parts.append(f"{mark} {ic} {title}")
    return "  →  ".join(parts)


if run and query.strip():
    image_b64, media_type = None, "image/png"
    if upload is not None:
        image_b64 = base64.b64encode(upload.getvalue()).decode()
        media_type = upload.type or "image/png"
        if media_type.startswith("image/"):
            st.image(upload, caption="Visual input", width=360)

    payload = {"query": query, "image_b64": image_b64, "media_type": media_type}
    states: dict = {}
    passes = 0
    progress = st.progress(0.0, text="Starting pipeline…")
    status = st.status("Running multi-agent pipeline…", expanded=True)
    tasks_ph = status.empty()
    log_ph = status.empty()
    result_area = st.container()

    st.markdown("#### 🔌 Live activity — A2A calls &amp; tool use")
    activity_ph = st.empty()
    activity: list[str] = []

    def render_activity():
        rows = "".join(f'<div class="vf-logrow">{ln}</div>' for ln in activity[-18:])
        activity_ph.markdown(f'<div class="vf-log">{rows}</div>', unsafe_allow_html=True)

    done_count = 0
    try:
        with requests.post(
            f"{GATEWAY}/research/stream", json=payload, stream=True, timeout=900
        ) as r:
            r.raise_for_status()
            for raw in r.iter_lines():
                if not raw:
                    continue
                evt = json.loads(raw.decode("utf-8"))
                node, update = evt.get("node"), evt.get("update", {})

                if node == "log":
                    activity.append(update.get("msg", ""))
                    render_activity()
                    continue
                if node == "error":
                    activity.append("❌ " + update.get("msg", ""))
                    render_activity()
                    continue

                if node in {k for k, *_ in STAGES}:
                    states[node] = "done"
                    done_count += 1
                    progress.progress(min(done_count / 5.0, 1.0), text=step_label(states))

                if node == "orchestrator":
                    tasks = update.get("tasks") or []
                    tasks_ph.markdown(
                        "**Sub-questions**  " + "".join(f'<span class="pill">{t}</span>' for t in tasks),
                        unsafe_allow_html=True,
                    )
                elif node == "research":
                    passes += 1
                    n = len(update.get("findings") or [])
                    extra = " · revision pass" if passes > 1 else ""
                    log_ph.info(f"🔎 Research returned {n} grounded findings{extra}.")
                elif node == "multimodal" and update.get("visual_insights"):
                    log_ph.info("🖼️ Vision agent read the visual input.")
                elif node == "critic":
                    c = update.get("critique", {})
                    msg = (f"🛡️ Critic: {c.get('verdict')} · confidence {c.get('confidence')} · "
                           f"{len(c.get('issues', []))} issue(s)")
                    if update.get("needs_revision"):
                        msg += " · sent back for revision"
                    log_ph.warning(msg)
                elif node == "done":
                    res = update
                    crit = res.get("critique") or {}
                    progress.progress(1.0, text="✅ Complete")
                    status.update(label="Pipeline complete", state="complete", expanded=False)
                    st.toast("Research complete", icon="✅")
                    with result_area:
                        st.markdown("### Result")
                        m1, m2, m3 = st.columns(3)
                        m1.metric("Confidence", crit.get("confidence", "—"))
                        m2.metric("Verdict", crit.get("verdict", "—"))
                        m3.metric("Research passes", passes)
                        tab_a, tab_v, tab_c = st.tabs(["📝 Answer", "🖼️ Visual insights", "🛡️ Critic"])
                        with tab_a:
                            st.markdown(res.get("final_output") or "_(no output)_")
                        with tab_v:
                            st.write(res.get("visual_insights") or "_No visual input for this run._")
                        with tab_c:
                            if crit.get("issues"):
                                for i in crit["issues"]:
                                    st.markdown(f"- {i}")
                                for u in crit.get("unsupported_claims", []):
                                    st.markdown(f"- ⚠️ _unsupported:_ {u}")
                            else:
                                st.write("No issues flagged.")
    except Exception as exc:
        status.update(label="Pipeline failed", state="error")
        st.error(f"Stream failed: {exc}")

st.markdown(
    '<div class="vf-foot">Agentic Research Platform · multi-agent over A2A · '
    'LangGraph orchestration · local &amp; cloud engines</div>',
    unsafe_allow_html=True,
)
