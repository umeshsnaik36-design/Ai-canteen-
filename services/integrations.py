"""External provider integrations.

Credentials are optional. A missing credential is honestly reported as
'not_configured' and never falsely marked as delivered.
"""
import hashlib
import hmac
import os
import requests


def integration_status_summary():
    """Return honest configuration status for every optional external integration."""
    return {
        "textbee_sms": bool(os.getenv("TEXTBEE_API_KEY") and os.getenv("TEXTBEE_DEVICE_ID")),
        "whatsapp": bool(os.getenv("WHATSAPP_TOKEN") and os.getenv("WHATSAPP_PHONE_NUMBER_ID")),
        "twilio_voice": bool(
            os.getenv("TWILIO_ACCOUNT_SID")
            and os.getenv("TWILIO_AUTH_TOKEN")
            and os.getenv("TWILIO_PHONE_NUMBER")
        ),
        "gemini_ai": bool(os.getenv("GEMINI_API_KEY")),
        "razorpay": bool(os.getenv("RAZORPAY_KEY_ID") and os.getenv("RAZORPAY_KEY_SECRET")),
        "esp32_hardware": (
            os.getenv("HARDWARE_MODE", "simulation").lower() == "real"
            and bool(os.getenv("ESP32_BASE_URL") and os.getenv("ESP32_API_TOKEN"))
        ),
    }


def send_textbee_sms(phone, message):
    key = os.getenv("TEXTBEE_API_KEY")
    device = os.getenv("TEXTBEE_DEVICE_ID")
    if not key or not device:
        return {"status": "not_configured", "provider": "TextBee SMS"}
    try:
        r = requests.post(
            f"https://api.textbee.dev/api/v1/gateway/devices/{device}/send-sms",
            headers={"x-api-key": key, "Content-Type": "application/json"},
            json={"recipients": [phone], "message": message},
            timeout=12,
        )
        return {
            "status": "sent_to_provider" if r.ok else "provider_error",
            "provider": "TextBee SMS",
            "code": r.status_code,
        }
    except requests.RequestException:
        return {"status": "network_error", "provider": "TextBee SMS"}


def send_whatsapp(phone, message):
    token = os.getenv("WHATSAPP_TOKEN")
    number = os.getenv("WHATSAPP_PHONE_NUMBER_ID")
    if not token or not number:
        return {"status": "not_configured", "provider": "WhatsApp Cloud API"}
    try:
        r = requests.post(
            f"https://graph.facebook.com/v20.0/{number}/messages",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={
                "messaging_product": "whatsapp",
                "to": phone,
                "type": "text",
                "text": {"body": message},
            },
            timeout=12,
        )
        return {
            "status": "sent_to_provider" if r.ok else "provider_error",
            "provider": "WhatsApp Cloud API",
            "code": r.status_code,
        }
    except requests.RequestException:
        return {"status": "network_error", "provider": "WhatsApp Cloud API"}


def send_voice_call(phone, message):
    sid = os.getenv("TWILIO_ACCOUNT_SID")
    token = os.getenv("TWILIO_AUTH_TOKEN")
    caller = os.getenv("TWILIO_PHONE_NUMBER")
    if not sid or not token or not caller:
        return {"status": "not_configured", "provider": "Twilio Voice"}
    try:
        from twilio.rest import Client
        from twilio.twiml.voice_response import VoiceResponse

        twiml = VoiceResponse()
        twiml.say(message, voice="alice")
        call = Client(sid, token).calls.create(to=phone, from_=caller, twiml=str(twiml))
        return {"status": "sent_to_provider", "provider": "Twilio Voice", "call_sid": call.sid}
    except Exception:
        return {"status": "provider_error", "provider": "Twilio Voice"}


def verify_razorpay_signature(razorpay_order_id, razorpay_payment_id, signature):
    """Verify real Razorpay payment signature when merchant secret is configured."""
    secret = os.getenv("RAZORPAY_KEY_SECRET")
    if not secret:
        return False, "not_configured"
    if not (razorpay_order_id and razorpay_payment_id and signature):
        return False, "missing_fields"
    payload = f"{razorpay_order_id}|{razorpay_payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    if hmac.compare_digest(expected, signature):
        return True, "verified"
    return False, "invalid_signature"


def _local_canteen_assistant(question, context):
    """Grounded, transparent local fallback assistant using live SQLite menu/order context."""
    q = (question or "").strip().lower()
    foods = context.get("foods", []) if context else []
    rec = context.get("recommendation") if context else None
    orders = context.get("orders", []) if context else []
    prefix = "Canteen Assistant (Local mode — add GEMINI_API_KEY for Gemini AI): "

    if not q:
        return prefix + "Ask me about menu items, budget suggestions, queue wait times, your order status, or smart locker collection!"

    # Budget search (e.g., "I have 60" or "under ₹50")
    import re
    money_match = re.search(r"(?:₹|rs\.?|inr|under|have|budget|within)\s*(\d+)", q)
    if money_match or "cheap" in q or "budget" in q:
        budget = float(money_match.group(1)) if money_match else 50.0
        affordable = [f for f in foods if f["stock"] > 0 and f["price"] <= budget]
        affordable.sort(key=lambda x: (-float(x.get("rating", 4.5)), x["price"]))
        if affordable:
            picks = ", ".join(f"{f['name']} (₹{f['price']:.0f}, {f['prep_minutes']}m)" for f in affordable[:4])
            return prefix + f"Within ₹{budget:.0f}, you can grab: {picks}. Open the Student Dashboard to add them to your cart!"
        return prefix + f"No in-stock items are currently priced at or below ₹{budget:.0f}."

    # Order status / PIN / locker
    if any(w in q for w in ("order", "status", "pin", "locker", "ready", "track")):
        if orders:
            latest = orders[0]
            locker_text = f", assigned to Locker {latest['locker_id']}" if latest.get("locker_id") else ""
            return (
                prefix
                + f"Your latest order is #{latest['id']} — Status: {latest['status']}, Total: ₹{latest['total']:.2f}, "
                f"Payment: {latest['payment_status']}{locker_text}. Visit Collect Food once it is Ready."
            )
        return prefix + "You don't have any orders yet. Pick items from the Student Dashboard and click Place Order!"

    # Queue / wait / counter recommendation
    if any(w in q for w in ("queue", "wait", "counter", "fast", "quick", "crowd", "recommend")):
        if rec and rec.get("counter_name"):
            return (
                prefix
                + f"Our Utility-Based Agent recommends {rec['counter_name']} right now "
                f"(Utility: {rec['utility']}/100, est. wait: {rec['wait_minutes']} min). "
                "Open AI Queue Finder to compare all counters."
            )
        return prefix + "Open the AI Queue Finder page (/recommend) to view real-time counter wait times and utility scores."

    # Category queries
    for cat in ("breakfast", "lunch", "snacks", "dinner", "drinks", "beverage"):
        if cat in q or (cat == "drinks" and any(w in q for w in ("tea", "coffee", "juice", "lassi", "drink"))):
            target = "Drinks" if cat == "beverage" else cat.capitalize()
            matches = [f for f in foods if f["category"].lower() in (target.lower(), "beverage") and f["stock"] > 0]
            if target != "Drinks":
                matches = [f for f in foods if f["category"].lower() == target.lower() and f["stock"] > 0]
            if matches:
                items = ", ".join(f"{f['name']} (₹{f['price']:.0f})" for f in matches[:5])
                return prefix + f"Available {target} items: {items}."

    # Specials / popular / food recommendation
    if any(w in q for w in ("special", "popular", "best", "menu", "suggest", "eat", "hungry", "food")):
        specials = [f for f in foods if f.get("is_special") and f["stock"] > 0]
        pool = specials if specials else [f for f in foods if f["stock"] > 0]
        if pool:
            picks = ", ".join(f"{f['name']} (₹{f['price']:.0f})" for f in pool[:4])
            label = "Today's specials" if specials else "Popular in-stock items"
            return prefix + f"{label}: {picks}. You can filter by category and add favorites from your Student Dashboard."

    # Coupon / discount
    if any(w in q for w in ("coupon", "discount", "offer", "promo", "code")):
        return prefix + "Try coupon code WELCOME10 (10% off) or CAMPUS15 (15% off) during checkout!"

    # Payment
    if any(w in q for w in ("pay", "upi", "qr", "cash", "razorpay")):
        return prefix + "You can choose Cash at Canteen (cash_due) or UPI/QR (demo_pending — no real gateway settlement unless Razorpay keys are configured)."

    # Navigation help
    if any(w in q for w in ("help", "how", "navigate", "collect", "page")):
        return (
            prefix
            + "Quick guide: Student Dashboard (/dashboard) to order & favorite foods, "
            "AI Queue (/recommend) to compare counters, Collect Food (/collect) to enter your Order ID + 6-digit PIN, "
            "and Profile (/profile) to update details or password."
        )

    return (
        prefix
        + "I can help with menu suggestions (e.g., 'What can I eat under ₹50?'), "
        "today's specials, queue wait times, coupons, payments, or your latest order status."
    )


def gemini_answer(question, context=None):
    """Gemini AI with visible errors and local fallback."""

    key = (os.getenv("GEMINI_API_KEY") or "").strip()

    if not key:
        return {
            "answer": _local_canteen_assistant(question, context),
            "source": "local_fallback",
            "error": "GEMINI_API_KEY is missing."
        }

    model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

    ctx_lines = []

    if context:
        foods = context.get("foods", [])[:15]

        if foods:
            menu = "; ".join(
                f"{f['name']} ({f['category']}, "
                f"Rs.{f['price']}, stock:{f['stock']})"
                for f in foods
            )
            ctx_lines.append("Current menu: " + menu)

        rec = context.get("recommendation")

        if rec and rec.get("counter_name"):
            ctx_lines.append(
                f"Recommended counter: {rec['counter_name']}, "
                f"estimated wait: {rec['wait_minutes']} minutes"
            )

        orders = context.get("orders", [])[:3]

        if orders:
            ctx_lines.append(
                "Recent orders: " + str(orders)
            )

    prompt = (
        "You are Smart Canteen AI, a helpful college canteen assistant. "
        "Answer clearly and briefly. Use only the supplied live data "
        "for menu prices, stock, queues and orders. "
        "Never invent payment confirmations or order details.\n\n"
        + "\n".join(ctx_lines)
        + "\n\nStudent question: "
        + str(question)
    )

    url = (
        f"https://generativelanguage.googleapis.com/"
        f"v1beta/models/{model}:generateContent"
    )

    try:
        response = requests.post(
            url,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": key
            },
            json={
                "contents": [{
                    "parts": [{"text": prompt}]
                }]
            },
            timeout=30
        )

        if not response.ok:
            error_message = response.text[:1000]

            print(
                "GEMINI API ERROR:",
                response.status_code,
                error_message
            )

            return {
                "answer": _local_canteen_assistant(
                    question, context
                ),
                "source": "local_fallback",
                "error": f"Gemini HTTP {response.status_code}: "
                         f"{error_message}"
            }

        data = response.json()

        candidates = data.get("candidates", [])

        if not candidates:
            raise ValueError(
                "Gemini returned no candidates: " + str(data)[:500]
            )

        parts = candidates[0].get("content", {}).get("parts", [])

        answer = " ".join(
            p["text"] for p in parts if p.get("text")
        ).strip()

        if not answer:
            raise ValueError("Gemini returned an empty answer.")

        return {
            "answer": answer,
            "source": "gemini"
        }

    except requests.RequestException as e:
        print("GEMINI CONNECTION ERROR:", str(e))

        return {
            "answer": _local_canteen_assistant(question, context),
            "source": "local_fallback",
            "error": "Gemini connection failed: " + str(e)
        }

    except (ValueError, KeyError, TypeError) as e:
        print("GEMINI RESPONSE ERROR:", str(e))

        return {
            "answer": _local_canteen_assistant(question, context),
            "source": "local_fallback",
            "error": "Gemini response error: " + str(e)
        }
