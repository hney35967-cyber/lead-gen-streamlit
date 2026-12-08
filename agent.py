import json
from openai import OpenAI

import config
from db import ensure_lead, get_lead, active_booking, execute, query
from prompt import build_system_prompt
from tools import TOOL_DEFINITIONS, execute_tool

_client = None


def client():
    global _client
    if _client is None:
        _client = OpenAI(api_key=config.XAI_API_KEY, base_url=config.XAI_BASE_URL, timeout=60)
    return _client


def _save(lead_id, msg):
    execute("INSERT INTO messages (lead_id, role, content) VALUES (?,?,?)", (lead_id, msg["role"], json.dumps(msg)))


def _history(lead_id):
    rows = query("SELECT content FROM messages WHERE lead_id=? ORDER BY id DESC LIMIT ?", (lead_id, config.HISTORY_LIMIT))
    msgs = [json.loads(r["content"]) for r in reversed(rows)]
    # window must start at a user turn so assistant tool_calls / tool results are never split
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


def handle_message(lead_id, text, name=None):
    ensure_lead(lead_id, name)
    _save(lead_id, {"role": "user", "content": text})

    if get_lead(lead_id)["escalated"]:  # human took over: store message, no auto-reply
        return {"reply": None, "escalated": True, "paused": True}

    messages = _history(lead_id)
    reply = ""
    for _ in range(config.MAX_STEPS):
        lead = get_lead(lead_id)
        resp = client().chat.completions.create(
            model=config.XAI_MODEL,
            temperature=0.2,
            messages=[{"role": "system", "content": build_system_prompt(lead, active_booking(lead_id))}] + messages,
            tools=TOOL_DEFINITIONS,
        )
        m = resp.choices[0].message
        assistant = {"role": "assistant", "content": m.content or ""}
        if m.tool_calls:
            assistant["tool_calls"] = [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments}}
                for tc in m.tool_calls
            ]
        messages.append(assistant)
        _save(lead_id, assistant)

        if not m.tool_calls:
            reply = (m.content or "").strip()
            break
        for tc in m.tool_calls:
            out = execute_tool(tc.function.name, tc.function.arguments, lead_id)
            tool_msg = {"role": "tool", "tool_call_id": tc.id, "content": out}
            messages.append(tool_msg)
            _save(lead_id, tool_msg)

    if not reply:  # loop guard: fail safe to a human, never go silent
        from tools import do_escalate
        do_escalate(lead_id, "agent_loop_limit", "Agent exceeded max steps for one message.")
        reply = "Sorry, I'm having trouble with this one. A team member will follow up with you shortly."
    return {"reply": reply, "escalated": bool(get_lead(lead_id)["escalated"]), "paused": False}
