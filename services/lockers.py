"""Smart locker management service (6 compartments).

Physical locker actuation is strictly SIMULATED unless HARDWARE_MODE=real
with a verified ESP32 controller endpoint.
"""
import hashlib
import hmac
import secrets
from datetime import datetime

MAX_PIN_ATTEMPTS = 5


def get_lockers(db):
    rows = db.execute(
        """
        SELECT l.*, o.status AS order_status, o.pin_expires, o.pin_attempts,
               u.name AS student_name
        FROM lockers l
        LEFT JOIN orders o ON o.id = l.order_id
        LEFT JOIN users u ON u.id = o.user_id
        ORDER BY l.id
        """
    ).fetchall()
    return [dict(r) for r in rows]


def allocate_locker(db, order_id, preferred_locker_id=None):
    row = None
    if preferred_locker_id:
        row = db.execute(
            "SELECT * FROM lockers WHERE id=? AND status='available' LIMIT 1",
            (preferred_locker_id,),
        ).fetchone()
    if not row:
        row = db.execute(
            "SELECT * FROM lockers WHERE status='available' ORDER BY id LIMIT 1"
        ).fetchone()
    if not row:
        return None, None
    pin = f"{secrets.randbelow(1000000):06d}"
    now_iso = datetime.now().isoformat(timespec="seconds")
    db.execute(
        "UPDATE lockers SET status='occupied', order_id=?, last_event='Assigned' WHERE id=?",
        (order_id, row["id"]),
    )
    db.execute(
        "INSERT INTO locker_events(locker_id, order_id, event, created_at) VALUES(?,?,?,?)",
        (row["id"], order_id, "Assigned (simulation)", now_iso),
    )
    return row["id"], pin


def verify_collection_pin(db, order_id, pin):
    pin = (pin or "").strip()
    if not pin.isdigit() or len(pin) != 6:
        return False, "Please enter a valid 6-digit numeric PIN."

    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        return False, f"Order #{order_id} was not found."
    if order["status"] == "Collected":
        return False, f"Order #{order_id} has already been collected."
    if order["status"] == "Expired":
        return False, f"Order #{order_id} has expired (30-minute pickup window has passed). Food safety rules require disposal."
    if order["status"] != "Ready" or not order["pin_hash"]:
        return False, f"Order #{order_id} is not ready for collection yet (current status: {order['status']})."

    attempts = int(order["pin_attempts"] or 0)
    if attempts >= MAX_PIN_ATTEMPTS:
        return False, "Too many failed PIN attempts. Please contact the canteen admin to reset your PIN."

    if order["pin_expires"]:
        try:
            if datetime.fromisoformat(order["pin_expires"]) < datetime.now():
                now_iso = datetime.now().isoformat(timespec="seconds")
                db.execute(
                    "UPDATE orders SET status='Expired', pin_hash=NULL, pickup_code=NULL WHERE id=?",
                    (order_id,),
                )
                if order["locker_id"]:
                    db.execute(
                        "UPDATE lockers SET status='available', order_id=NULL, last_event='Expired' WHERE id=?",
                        (order["locker_id"],),
                    )
                    db.execute(
                        "INSERT INTO locker_events(locker_id, order_id, event, created_at) VALUES(?,?,?,?)",
                        (order["locker_id"], order_id, "Expired after 30 min (food safety disposal)", now_iso),
                    )
                db.commit()
                return False, "Collection PIN has expired (30-minute limit exceeded). Collection is no longer permitted."
        except ValueError:
            pass

    provided_hash = hashlib.sha256(pin.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(provided_hash, order["pin_hash"]):
        new_attempts = attempts + 1
        db.execute("UPDATE orders SET pin_attempts=? WHERE id=?", (new_attempts, order_id))
        db.commit()
        remaining = max(0, MAX_PIN_ATTEMPTS - new_attempts)
        if remaining == 0:
            return False, "Incorrect PIN. Maximum attempts reached; contact admin to reset."
        return False, f"Incorrect collection PIN. {remaining} attempt(s) remaining."

    now_iso = datetime.now().isoformat(timespec="seconds")
    db.execute(
        """
        UPDATE orders
        SET status='Collected', pin_hash=NULL, pickup_code=NULL, pin_attempts=0, collected_at=?
        WHERE id=?
        """,
        (now_iso, order_id),
    )
    if order["locker_id"]:
        db.execute(
            "UPDATE lockers SET status='available', order_id=NULL, last_event='Collected' WHERE id=?",
            (order["locker_id"],),
        )
        db.execute(
            "INSERT INTO locker_events(locker_id, order_id, event, created_at) VALUES(?,?,?,?)",
            (order["locker_id"], order_id, "Collected & released (simulation)", now_iso),
        )
    return True, f"Order #{order_id} verified! Locker {order['locker_id'] or ''} released (simulation)."


def release_locker_admin(db, locker_id, new_status="available"):
    if new_status not in ("available", "maintenance"):
        return False, "Invalid locker status."
    locker = db.execute("SELECT * FROM lockers WHERE id=?", (locker_id,)).fetchone()
    if not locker:
        return False, "Locker not found."
    now_iso = datetime.now().isoformat(timespec="seconds")
    prev_order_id = locker["order_id"]
    db.execute(
        "UPDATE lockers SET status=?, order_id=NULL, last_event=? WHERE id=?",
        (new_status, f"Admin set {new_status}", locker_id),
    )
    db.execute(
        "INSERT INTO locker_events(locker_id, order_id, event, created_at) VALUES(?,?,?,?)",
        (locker_id, prev_order_id, f"Admin set {new_status} (simulation)", now_iso),
    )
    return True, f"{locker['name']} marked as {new_status}."


def reset_order_pin(db, order_id):
    from datetime import timedelta

    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order or order["status"] != "Ready":
        return None, "Only orders in Ready status can have a collection PIN regenerated."
    pin = f"{secrets.randbelow(1000000):06d}"
    pin_hash = hashlib.sha256(pin.encode("utf-8")).hexdigest()
    expires = (datetime.now() + timedelta(hours=4)).isoformat(timespec="seconds")
    db.execute(
        "UPDATE orders SET pin_hash=?, pin_expires=?, pin_attempts=0 WHERE id=?",
        (pin_hash, expires, order_id),
    )
    if order["locker_id"]:
        db.execute(
            "INSERT INTO locker_events(locker_id, order_id, event, created_at) VALUES(?,?,?,?)",
            (order["locker_id"], order_id, "PIN regenerated by admin", datetime.now().isoformat(timespec="seconds")),
        )
    return pin, None
