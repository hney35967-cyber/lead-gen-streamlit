import re

# Approved business knowledge. REPLACE the SAMPLE entries with your real FAQ/policies.
KNOWLEDGE_BASE = [
    {"id": "services", "title": "Services offered",
     "keywords": ["service", "services", "offer", "scope", "website", "design", "development", "marketing"],
     "text": "SAMPLE: We offer website design, web app development, and monthly marketing retainers. We do not offer hardware or mobile game development."},
    {"id": "pricing", "title": "Pricing",
     "keywords": ["price", "pricing", "cost", "rate", "rates", "budget", "quote", "charge", "fee"],
     "text": "SAMPLE: Projects typically start at PKR 150,000. Final pricing is scoped on a discovery call; we do not quote exact prices in chat."},
    {"id": "timeline", "title": "Delivery timelines",
     "keywords": ["timeline", "time", "long", "deadline", "delivery", "weeks", "days", "duration"],
     "text": "SAMPLE: Typical projects take 3-8 weeks depending on scope. Rush delivery is evaluated case by case on the call."},
    {"id": "process", "title": "How it works / booking",
     "keywords": ["process", "how", "work", "works", "start", "call", "meeting", "book", "consultation"],
     "text": "SAMPLE: Step 1: a free 30-minute discovery call. Step 2: written proposal within 3 business days. Step 3: kickoff after 50% deposit."},
    {"id": "refunds", "title": "Refund / cancellation policy",
     "keywords": ["refund", "cancel", "cancellation", "policy", "guarantee", "deposit"],
     "text": "SAMPLE: The deposit is non-refundable once work has started. Unused retainer months can be cancelled with 14 days notice."},
]


def _tok(s):
    return {t for t in re.split(r"[^a-z0-9\u0600-\u06ff]+", s.lower()) if len(t) > 1}


def search_kb(query, limit=3):
    q = _tok(query)
    scored = []
    for e in KNOWLEDGE_BASE:
        score = 2 * len(q & set(e["keywords"])) + 0.25 * len(q & _tok(e["title"] + " " + e["text"]))
        if score > 0:
            scored.append((score, e))
    scored.sort(key=lambda x: -x[0])
    return [{"id": e["id"], "title": e["title"], "text": e["text"]} for _, e in scored[:limit]]
