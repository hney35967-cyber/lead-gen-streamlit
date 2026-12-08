import os


def _get(key, default=None):
    try:
        import streamlit as st
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.environ.get(key, default)


XAI_API_KEY = _get("XAI_API_KEY")
XAI_MODEL = _get("XAI_MODEL", "grok-4.7")
XAI_BASE_URL = "https://api.x.ai/v1"
BUSINESS_NAME = _get("BUSINESS_NAME", "Acme Studio")
REPLY_LANGUAGE = _get("REPLY_LANGUAGE", "English / Roman Urdu / Urdu")
DEFAULT_TZ = _get("DEFAULT_TIMEZONE", "Asia/Karachi")
DB_PATH = _get("DB_PATH", "data/agent.db")
ADMIN_PASSWORD = _get("ADMIN_PASSWORD", "")
OWNER_WEBHOOK_URL = _get("OWNER_WEBHOOK_URL", "")
MAX_STEPS = 6
HISTORY_LIMIT = 40
