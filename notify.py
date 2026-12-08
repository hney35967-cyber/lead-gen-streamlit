import json
import urllib.request
import config


def notify_owner(kind, payload):
    print(f"[notify:{kind}]", json.dumps(payload, default=str))
    if not config.OWNER_WEBHOOK_URL:
        return
    try:
        body = json.dumps({"text": f"[{kind}] {json.dumps(payload, default=str)}", "kind": kind, **payload}).encode()
        req = urllib.request.Request(config.OWNER_WEBHOOK_URL, data=body, headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:  # alerting must never break the conversation
        print("notify failed:", e)
