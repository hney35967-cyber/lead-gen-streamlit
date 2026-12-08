import hmac
import uuid
import streamlit as st

import config
from agent import handle_message
from db import init_db, get_lead, query, execute

st.set_page_config(page_title=f"{config.BUSINESS_NAME} Assistant", page_icon="💬")
init_db()

if not config.XAI_API_KEY:
    st.error("XAI_API_KEY missing. Add it in Streamlit Cloud: App settings -> Secrets (or .streamlit/secrets.toml locally).")
    st.stop()

if "lead_id" not in st.session_state:
    st.session_state.lead_id = f"web-{uuid.uuid4().hex[:10]}"
    st.session_state.display = [{"role": "assistant", "content": f"Hi! Welcome to {config.BUSINESS_NAME}. How can I help you today?"}]

with st.sidebar:
    if st.button("🔄 New conversation"):
        for k in ("lead_id", "display"):
            st.session_state.pop(k, None)
        st.rerun()
    with st.expander("Admin"):
        pw = st.text_input("Password", type="password")
        if config.ADMIN_PASSWORD and hmac.compare_digest(pw, str(config.ADMIN_PASSWORD)):
            st.caption("Leads")
            st.dataframe(query("SELECT lead_id,name,email,qualification,fit_score,escalated,service_need,budget_range,timeline FROM leads ORDER BY updated_at DESC"))
            st.caption("Bookings")
            st.dataframe(query("SELECT lead_id,name,email,slot_iso,status FROM bookings ORDER BY id DESC"))
            st.caption("Escalations")
            st.dataframe(query("SELECT lead_id,reason,summary,created_at FROM escalations ORDER BY id DESC"))
            esc = [r["lead_id"] for r in query("SELECT lead_id FROM leads WHERE escalated=1")]
            if esc:
                pick = st.selectbox("Resume agent for", esc)
                if st.button("Resume agent"):
                    execute("UPDATE leads SET escalated=0 WHERE lead_id=?", (pick,))
                    st.rerun()
        elif pw:
            st.error("Wrong password")

st.title(f"💬 {config.BUSINESS_NAME}")
for m in st.session_state.display:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

lead = get_lead(st.session_state.lead_id)
if lead and lead["escalated"]:
    st.info("A team member has been notified and will follow up with you here.")

if text := st.chat_input("Type your message…"):
    st.session_state.display.append({"role": "user", "content": text})
    with st.chat_message("user"):
        st.markdown(text)
    with st.chat_message("assistant"):
        with st.spinner("…"):
            try:
                out = handle_message(st.session_state.lead_id, text[:2000])
                reply = out["reply"]
            except Exception as e:
                print("agent error:", repr(e))
                reply = "Sorry, something went wrong on our side. Please try again in a moment."
        if reply:
            st.markdown(reply)
            st.session_state.display.append({"role": "assistant", "content": reply})
    st.rerun()
