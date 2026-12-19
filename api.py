from flask import Flask, jsonify, request
import json
import os
import hmac
import hashlib
import time
from urllib.parse import parse_qsl
from threading import Lock

app = Flask(__name__)
FILE = "stats.json"
lock = Lock()
BOT_TOKEN = os.environ["BOT_TOKEN"]

def verify_telegram_data(init_data):
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = pairs.pop("hash", None)

        if not received_hash:
            return None

        auth_date = int(pairs.get("auth_date", "0"))
        if time.time() - auth_date > 86400:
            return None

        data_check = "\n".join(
            f"{key}={value}" for key, value in sorted(pairs.items())
        )

        secret = hmac.new(
            b"WebAppData",
            BOT_TOKEN.encode(),
            hashlib.sha256
        ).digest()

        calculated = hmac.new(
            secret,
            data_check.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated, received_hash):
            return None

        user = json.loads(pairs.get("user", "{}"))
        return str(user.get("id")) if user.get("id") else None

    except (ValueError, TypeError, json.JSONDecodeError):
        return None
def load_stats():
    if not os.path.exists(FILE):
        return {}
    with open(FILE, "r") as f:
        return json.load(f)

def save_stats(data):
    with open(FILE, "w") as f:
        json.dump(data, f, ensure_ascii=False)

@app.route("/top", methods=["GET"])
def top():
    with lock:
        stats = load_stats()

    return jsonify({
        "visits": sorted(
            stats.items(),
            key=lambda x: x[1].get("visits", 0),
            reverse=True
        )[:10],
        "copies": sorted(
            stats.items(),
            key=lambda x: x[1].get("copies", 0),
            reverse=True
        )[:10],
        "activity": sorted(
            stats.items(),
            key=lambda x: x[1].get("visits", 0) + x[1].get("copies", 0),
            reverse=True
        )[:10]
    })

@app.route("/event", methods=["POST"])
def event():
    data = request.get_json(silent=True) or {}
    init_data = data.get("init_data", "")
    user_id = verify_telegram_data(init_data)
    event_type = data.get("type")
    if not user_id:
        return jsonify({"error": "Invalid Telegram data"}), 401
    if event_type not in ("visit", "copy"):
        return jsonify({"error": "Invalid event"}), 400

    with lock:
        stats = load_stats()
        user = stats.setdefault(user_id, {
            "visits": 0,
            "copies": 0
        })

        user["visits" if event_type == "visit" else "copies"] += 1
        save_stats(stats)

    return jsonify({"ok": True})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
