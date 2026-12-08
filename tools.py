import hashlib
import json
import sqlite3
from pydantic import BaseModel, Field, ValidationError

import calendar_mock as cal
import config
from db import execute, get_lead, active_booking, query
from kb import search_kb
from notify import notify_owner

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


# lead_id is deliberately NOT trusted from the model: the real thread's id is always used.
class SearchArgs(BaseModel):
    query: str = Field(min_length=2, max_length=300)


class ScoreArgs(BaseModel):
    service_need: str = Field(min_length=2, max_length=300)
    budget_range: str = Field(min_length=1, max_length=100)
    timeline: str = Field(min_length=1, max_length=100)
    fit_score: int = Field(ge=0, le=100)
    notes: str = Field(default="", max_length=500)


class SlotsArgs(BaseModel):
    timezone: str = config.DEFAULT_TZ
    days_ahead: int = Field(default=7, ge=1, le=14)


class BookArgs(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(pattern=EMAIL_RE, max_length=200)
    slot_iso: str = Field(min_length=10)
    summary: str = Field(min_length=2, max_length=500)


class EscalateArgs(BaseModel):
    reason: str = Field(min_length=2, max_length=200)
    conversation_summary: str = Field(min_length=2, max_length=1000)


def _fn(name, desc, props, required):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": required}}}


TOOL_DEFINITIONS = [
    _fn("search_knowledge_base",
        "Look up verified FAQ, service scope, pricing guidance and policy snippets. Use before answering ANY factual question about the business. If nothing is found, say you don't have that info and offer a human follow-up.",
        {"query": {"type": "string"}}, ["query"]),
    _fn("score_and_save_lead",
        "Persist structured qualification data and compute status (qualified|nurture|unqualified). Call once service_need, budget_range and timeline are known; re-call if details change. fit_score 0-100.",
        {"service_need": {"type": "string"},
         "budget_range": {"type": "string", "description": "e.g. 'PKR 200k-300k' or 'unknown'"},
         "timeline": {"type": "string"},
         "fit_score": {"type": "integer", "minimum": 0, "maximum": 100},
         "notes": {"type": "string"}},
        ["service_need", "budget_range", "timeline", "fit_score"]),
    _fn("get_available_slots",
        "Fetch REAL open meeting slots. Only for qualified leads. Never invent slots. Offer 2-3 of the returned options.",
        {"timezone": {"type": "string", "description": "IANA tz, e.g. Asia/Karachi"},
         "days_ahead": {"type": "integer", "minimum": 1, "maximum": 14}},
        ["timezone", "days_ahead"]),
    _fn("book_calendar_slot",
        "Book a slot returned by get_available_slots. Call ONLY after the user explicitly confirmed exact date, time and timezone, and you have their full name and email.",
        {"name": {"type": "string"}, "email": {"type": "string"},
         "slot_iso": {"type": "string", "description": "Exact slot_iso from get_available_slots"},
         "summary": {"type": "string", "description": "One-line context for the sales rep"}},
        ["name", "email", "slot_iso", "summary"]),
    _fn("escalate_to_human",
        "Hand the thread to a human and pause automated replies. Use for out-of-scope or custom requests, negotiation, frustration/complaints, complex cases, or any tool failure.",
        {"reason": {"type": "string"}, "conversation_summary": {"type": "string"}},
        ["reason", "conversation_summary"]),
]


def do_escalate(lead_id, reason, summary):
    execute("INSERT INTO escalations (lead_id, reason, summary) VALUES (?,?,?)", (lead_id, reason, summary))
    execute("UPDATE leads SET escalated=1, updated_at=datetime('now') WHERE lead_id=?", (lead_id,))
    notify_owner("handoff", {"lead_id": lead_id, "reason": reason, "summary": summary})
    return {"escalated": True, "message": "A human has been notified and will follow up. Automated replies are now paused."}


def _classify(score):
    return "qualified" if score >= 70 else "nurture" if score >= 40 else "unqualified"


def _run(name, raw, lead_id):
    if name == "search_knowledge_base":
        a = SearchArgs(**raw)
        res = search_kb(a.query)
        return {"found": True, "results": res} if res else {"found": False, "note": "No verified info. Do not guess; offer human follow-up."}

    if name == "score_and_save_lead":
        a = ScoreArgs(**raw)
        q = _classify(a.fit_score)
        execute("""UPDATE leads SET service_need=?, budget_range=?, timeline=?, fit_score=?, qualification=?,
                   notes=?, updated_at=datetime('now') WHERE lead_id=?""",
                (a.service_need, a.budget_range, a.timeline, a.fit_score, q, a.notes, lead_id))
        execute("INSERT INTO qualification_logs (lead_id, fit_score, qualification, payload) VALUES (?,?,?,?)",
                (lead_id, a.fit_score, q, a.model_dump_json()))
        if q == "qualified":
            notify_owner("qualified", {"lead_id": lead_id, **a.model_dump()})
        nxt = {"qualified": "offer_booking", "nurture": "polite_followup_no_booking", "unqualified": "polite_decline_or_redirect"}[q]
        return {"saved": True, "qualification": q, "next_step": nxt}

    if name == "get_available_slots":
        a = SlotsArgs(**raw)
        if get_lead(lead_id)["qualification"] != "qualified":
            return {"error": "lead_not_qualified", "note": "Only qualified leads can book."}
        tz = a.timezone if cal.valid_tz(a.timezone) else config.DEFAULT_TZ
        slots = cal.get_slots(tz, a.days_ahead)[:8]
        return {"timezone": tz, "slots": slots} if slots else {"slots": [], "note": "No open slots; escalate_to_human."}

    if name == "book_calendar_slot":
        a = BookArgs(**raw)
        if get_lead(lead_id)["qualification"] != "qualified":
            return {"error": "lead_not_qualified"}
        ex = active_booking(lead_id)
        if ex:
            return {"already_booked": True, "slot_iso": ex["slot_iso"], "event_id": ex["event_id"],
                    "note": "Lead already has an upcoming booking. Do not create another."}
        try:
            epoch = cal.epoch_ms(a.slot_iso)
        except ValueError:
            return {"error": "invalid_slot_iso"}
        if epoch not in {cal.epoch_ms(s["slot_iso"]) for s in cal.get_slots(config.DEFAULT_TZ, 14)}:
            return {"error": "slot_unavailable", "note": "Slot not open. Call get_available_slots again."}
        key = hashlib.sha256(f"{lead_id}|{epoch}".encode()).hexdigest()[:32]
        dupe = query("SELECT event_id, slot_iso FROM bookings WHERE idempotency_key=?", (key,))
        if dupe:
            return {"booked": True, "idempotent_replay": True, **dupe[0]}
        ev = cal.book(a.slot_iso, a.name, a.email, a.summary, key)
        try:
            execute("""INSERT INTO bookings (lead_id, slot_iso, slot_epoch, name, email, summary, event_id, idempotency_key)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (lead_id, a.slot_iso, epoch, a.name, a.email, a.summary, ev["event_id"], key))
        except sqlite3.IntegrityError:
            return {"booked": True, "idempotent_replay": True, "slot_iso": a.slot_iso}
        execute("UPDATE leads SET name=?, email=?, updated_at=datetime('now') WHERE lead_id=?", (a.name, a.email, lead_id))
        notify_owner("booking", {"lead_id": lead_id, "name": a.name, "email": a.email, "slot_iso": a.slot_iso, "summary": a.summary})
        return {"booked": True, "event_id": ev["event_id"], "slot_iso": a.slot_iso}

    if name == "escalate_to_human":
        a = EscalateArgs(**raw)
        return do_escalate(lead_id, a.reason, a.conversation_summary)

    return {"error": f"unknown_tool:{name}"}


CALENDAR_TOOLS = {"get_available_slots", "book_calendar_slot"}


def execute_tool(name, args_json, lead_id):
    """Never raises: failures become tool results the model can act on."""
    try:
        raw = json.loads(args_json or "{}")
        if not isinstance(raw, dict):
            raise ValueError("arguments must be an object")
    except ValueError as e:
        return json.dumps({"error": "invalid_json_arguments", "details": str(e)})
    try:
        return json.dumps(_run(name, raw, lead_id), default=str)
    except ValidationError as e:
        return json.dumps({"error": "invalid_arguments",
                           "details": [f"{'.'.join(map(str, i['loc']))}: {i['msg']}" for i in e.errors()]})
    except Exception as e:
        print(f"[tool:{name}] failed:", repr(e))
        if name in CALENDAR_TOOLS:  # PRD: tool failure -> apologize, log, escalate
            esc = do_escalate(lead_id, f"calendar_failure:{name}", f"Calendar tool {name} failed: {e}")
            return json.dumps({"error": "calendar_unavailable", **esc,
                               "instruction": "Apologize briefly; tell the lead a human will confirm a time shortly."})
        return json.dumps({"error": "tool_failed"})
