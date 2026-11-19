"""Streamlit Review & Advisor Workbench (Dark Soft UI Evolution + Thinking Orbs).

Run with:
    streamlit run ui/streamlit_app.py

For zero-dependency instant launch without installing streamlit, use:
    python run_ui.py
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from advisor.agent import Advisor
from audit import pipeline, review_cli
from storage import db, graph
from ui import server as ui_server


def main() -> None:
    try:
        import streamlit as st
        import streamlit.components.v1 as components
    except ImportError:
        print("Streamlit is not installed in this environment. Launching stdlib Web UI instead...")
        ui_server.main([])
        return

    st.set_page_config(
        page_title="Miami Real Estate Advisor — Audited RAG Suite",
        page_icon="🏛️",
        layout="wide",
    )

    st.markdown(
        """
        <style>
        .stApp {
            background: radial-gradient(circle at 12% 8%, rgba(139, 92, 246, 0.09), transparent 36%),
                        radial-gradient(circle at 88% 14%, rgba(45, 212, 191, 0.07), transparent 34%),
                        #09080E;
            color: #F4F2FA;
        }
        [data-testid="stMetric"] {
            background: #181526;
            border: 1px solid rgba(180, 155, 248, 0.14);
            border-radius: 14px;
            padding: 14px;
            box-shadow: 0 10px 28px -6px rgba(0, 0, 0, 0.68), inset 0 1px 0 rgba(255, 255, 255, 0.07);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    orb_js = (Path(__file__).resolve().parent / "static" / "thinking-orbs.js").read_text(encoding="utf-8")
    orb_state = st.session_state.get("orb_state", "breathing")

    col_orb, col_title = st.columns([1, 7])
    with col_orb:
        components.html(
            f"""
            <div id="orb" style="display:flex;justify-content:center;align-items:center;height:76px;background:#06050A;border-radius:50%;width:76px;border:1px solid rgba(139,92,246,0.35);"></div>
            <script>{orb_js}
            new window.ThinkingOrb(document.getElementById("orb"), {{ preset: "hero", state: "{orb_state}" }});
            </script>
            """,
            height=86,
        )
    with col_title:
        st.title("Miami Real Estate Advisor — Audited RAG & Review Workbench")
        st.caption("Dark Soft UI Evolution (#09080E Obsidian · #8B5CF6 Amethyst · #2DD4BF Biscayne Teal) + Thinking Orbs")

    ov = ui_server.build_overview()
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Promoted Chunks", f"{ov['total_chunks']:,}", f"{ov['ingested_sources_count']} sources")
    b = ov.get("baseline") or {"recall_at_5": 1.0, "tier1_first": 1.0}
    k2.metric("Recall@5 / Tier-1 First", f"{b['recall_at_5']*100:.0f}% / {b['tier1_first']*100:.0f}%")
    k3.metric("Review Queue", f"{ov['review_queue_count']} pending", f"{ov['quarantine_count']} quarantined")
    k4.metric("Grounded Stats", f"{ov['stats_count']} metrics")

    tab_chat, tab_review, tab_audit, tab_graph = st.tabs([
        "💬 Advisor Studio",
        "⚖️ Human Review Queue",
        "🛡️ 7-Gate Audit & Fixtures",
        "🕸️ Knowledge Graph & History",
    ])

    with tab_chat:
        if "advisor" not in st.session_state:
            st.session_state.advisor = Advisor()
        if "messages" not in st.session_state:
            st.session_state.messages = []

        as_of = st.text_input("Optional Historical As-Of Date (YYYY-MM-DD)", value="")
        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        prompt = st.chat_input("Ask about Florida condo law (Ch. 718), milestone inspections (s. 553.899), or mortgage math...")
        if prompt:
            st.session_state.messages.append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)
            ans = st.session_state.advisor.ask(prompt, as_of=as_of.strip() or None)
            st.session_state.messages.append({"role": "assistant", "content": ans})
            with st.chat_message("assistant"):
                st.markdown(ans)

    with tab_review:
        rev = ui_server.list_review_data()
        pending = rev["pending"]
        if not pending:
            st.success("Review queue is clear.")
        for item in pending:
            c = item["chunk"]
            with st.expander(f"FLAG: {c['chunk_id']} (Tier {c['tier']})", expanded=True):
                for r in item["results"]:
                    rule = r.get("rule", "")
                    evidence = str(r.get("evidence") or "")
                    st.warning(f"**Gate {r.get('gate')} ({r.get('outcome')}) — {rule}**")
                    if evidence:
                        st.code(evidence, language="diff" if "---" in evidence else "text")
                st.write(c.get("text", ""))
                note = st.text_input("Reviewer Note", key=f"note_{item['path']}")
                b1, b2 = st.columns(2)
                if b1.button("✓ Approve & Promote", key=f"app_{item['path']}"):
                    target = Path(config.DATA_DIR) / "review_queue" / item["path"]
                    review_cli.apply(target, "approve", config.DATA_DIR, note=note)
                    st.rerun()
                if b2.button("✕ Reject to Quarantine", key=f"rej_{item['path']}"):
                    target = Path(config.DATA_DIR) / "review_queue" / item["path"]
                    review_cli.apply(target, "reject", config.DATA_DIR, note=note)
                    st.rerun()

    with tab_audit:
        if st.button("▶ Run 17 Poisoned Fixture Cases"):
            rows = pipeline.run_fixtures()
            st.dataframe(rows, use_container_width=True)
        st.subheader("Recent Audit Batch Narratives")
        for rep in ui_server.list_reports()[:10]:
            st.info(rep.get("narrative", ""))

    with tab_graph:
        g_html = graph.export_graph_html()
        components.html(g_html.read_text(encoding="utf-8"), height=520, scrolling=True)
        st.subheader("Promoted Chunks & Version History")
        st.dataframe(db.all_chunk_versions()[:50], use_container_width=True)


if __name__ == "__main__":
    main()
