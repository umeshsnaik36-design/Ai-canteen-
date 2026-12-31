import os
import re
import pytest

os.environ["ADMIN_PASSWORD"] = "Admin@123"
os.environ["STUDENT_PASSWORD"] = "Student@123"
os.environ["KITCHEN_PASSWORD"] = "Kitchen@123"
from app import app, init_db
from services.utility_agent import recommend_counter
from services.integrations import verify_razorpay_signature


@pytest.fixture()
def client(tmp_path):
    dbfile = str(tmp_path / "test_canteen.db")
    app.config.update(
        TESTING=True,
        SECRET_KEY="test-secret-key",
        DATABASE_PATH=dbfile,
        CSRF_ENABLED=True,
    )
    with app.app_context():
        init_db(seed_demo_history=False)
    with app.test_client() as c:
        yield c


def _extract_csrf(resp):
    m = re.search(r'name="csrf_token"\s+value="([^"]+)"', resp.get_data(as_text=True))
    assert m, "CSRF token missing in form"
    return m.group(1)


def _login(client, email, password):
    page = client.get("/login")
    token = _extract_csrf(page)
    return client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": token},
        follow_redirects=True,
    )


def test_utility_agent_selects_shorter_queue_and_returns_breakdown():
    counters = [
        {"id": 1, "name": "Counter A", "queue_length": 10, "avg_service_minutes": 2.0, "max_capacity": 20},
        {"id": 2, "name": "Counter B", "queue_length": 2, "avg_service_minutes": 2.0, "max_capacity": 20},
    ]
    result = recommend_counter(counters, food_available=True)
    assert result["counter_id"] == 2
    assert result["utility"] > 0
    assert len(result["ranked"]) == 2
    assert result["ranked"][0]["recommended"] is True
    assert "wait_score" in result["ranked"][0]


def test_utility_agent_respects_custom_weights_and_preference():
    counters = [
        {"id": 1, "name": "Counter A", "queue_length": 3, "avg_service_minutes": 2.0},
        {"id": 2, "name": "Counter B", "queue_length": 2, "avg_service_minutes": 2.0},
    ]
    result = recommend_counter(
        counters,
        food_available=True,
        student_preference="1",
        weights={"wait": 0.05, "queue": 0.05, "food": 0.05, "workload": 0.05, "preference": 0.80},
    )
    assert result["counter_id"] == 1


def test_health_and_public_pages(client):
    assert client.get("/health").json["ok"] is True
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/register").status_code == 200
    assert client.get("/collect").status_code == 200
    assert client.get("/api/live").json["mode"] == "SIMULATION"


def test_csrf_blocks_unauthenticated_post_without_token(client):
    resp = client.post("/login", data={"email": "student@canteen.local", "password": "Student@123"})
    assert resp.status_code == 302  # redirected with security warning


def test_register_login_profile_and_role_guards(client):
    reg_page = client.get("/register")
    tok = _extract_csrf(reg_page)
    r = client.post(
        "/register",
        data={
            "csrf_token": tok,
            "name": "Priya Nair",
            "email": "priya@college.edu",
            "phone": "+919876543210",
            "department": "AI & Data Science",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"Registration successful" in r.data

    _login(client, "priya@college.edu", "Password123!")
    assert client.get("/dashboard").status_code == 200
    assert client.get("/recommend").status_code == 200
    assert client.get("/profile").status_code == 200

    # Student must NOT access admin or kitchen routes
    denied = client.get("/admin", follow_redirects=True)
    assert b"permission" in denied.data.lower()
    denied_k = client.get("/kitchen", follow_redirects=True)
    assert b"permission" in denied_k.data.lower()


def test_full_order_kitchen_locker_collection_and_feedback_flow(client):
    # 1. Student logs in and places an order with WELCOME10 coupon
    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard")
    tok = _extract_csrf(dash)

    r = client.post(
        "/order",
        data={
            "csrf_token": tok,
            "food_id": ["1"],
            "quantity": ["2"],
            "coupon": "WELCOME10",
            "payment_method": "cash",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"Order #1 placed" in r.data

    # 2. Check chatbot grounded response
    chat_resp = client.post(
        "/chat",
        json={"message": "Check my order status"},
        headers={"X-CSRF-Token": tok},
    )
    assert chat_resp.status_code == 200
    assert "#1" in chat_resp.json["answer"]

    # 3. Check favorite toggle
    fav_resp = client.post("/favorite/1", headers={"X-CSRF-Token": tok, "X-Requested-With": "fetch"})
    assert fav_resp.status_code == 200
    assert fav_resp.json["favorited"] is True

    # 4. Kitchen logs in and transitions Placed -> Preparing -> Ready
    client.get("/logout")
    _login(client, "kitchen@canteen.local", "Kitchen@123")
    k_page = client.get("/kitchen")
    ktok = _extract_csrf(k_page)

    r1 = client.post("/kitchen/status/1", data={"csrf_token": ktok, "status": "Preparing"}, follow_redirects=True)
    assert b"Preparing" in r1.data

    r2 = client.post("/kitchen/status/1", data={"csrf_token": ktok, "status": "Ready"}, follow_redirects=True)
    html = r2.get_data(as_text=True)
    pin_match = re.search(r"Simulation PIN:\s*(\d{6})", html)
    assert pin_match, "Expected generated 6-digit simulation PIN in flash message"
    pin = pin_match.group(1)

    # 5. Wrong PIN is rejected with remaining attempts warning
    c_page = client.get("/collect")
    ctok = _extract_csrf(c_page)
    wrong_pin = "000000" if pin != "000000" else "999999"
    bad = client.post("/collect", data={"csrf_token": ctok, "order_id": "1", "pin": wrong_pin}, follow_redirects=True)
    assert b"Incorrect collection PIN" in bad.data

    # 6. Correct PIN verifies and releases the locker
    good = client.post("/collect", data={"csrf_token": ctok, "order_id": "1", "pin": pin}, follow_redirects=True)
    assert b"verified" in good.data.lower()

    # 7. Admin checks analytics, CSVs, and backup endpoint
    client.get("/logout")
    _login(client, "admin@canteen.local", "Admin@123")
    assert client.get("/admin").status_code == 200
    assert client.get("/ai-operations").status_code == 200
    assert client.get("/reports/sales.csv").status_code == 200
    assert client.get("/reports/payments.csv").status_code == 200
    assert client.get("/admin/backup").status_code == 200


def test_order_cancellation_restores_stock(client):
    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard")
    tok = _extract_csrf(dash)

    client.post(
        "/order",
        data={"csrf_token": tok, "food_id": ["1"], "quantity": ["3"], "payment_method": "upi"},
        follow_redirects=True,
    )
    cancel_resp = client.post("/cancel/1", data={"csrf_token": tok}, follow_redirects=True)
    assert b"cancelled and stock restored" in cancel_resp.data.lower()


def test_razorpay_verification_rejects_unconfigured_keys():
    ok, status = verify_razorpay_signature("order_1", "pay_1", "sig_1")
    assert ok is False
    assert status == "not_configured"


def test_forgot_password_by_sms(client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.send_textbee_sms", lambda phone, msg: sent.append(msg) or {"status": "sent_to_provider"})

    def post(url, **data):
        data["csrf_token"] = _extract_csrf(client.get("/login"))
        return client.post(url, data=data, follow_redirects=True)

    post("/register", name="Asha", email="asha@example.com", phone="+910000000000",
         password="oldpass123", confirm_password="oldpass123")
    post("/forgot-password", email="student@canteen.local")
    post("/forgot-password", email="nobody@example.com")
    assert sent == []
    post("/forgot-password", email="asha@example.com")
    post("/forgot-password", email="asha@example.com")
    assert len(sent) == 1
    code = re.search(r"\d{6}", sent[0]).group(0)
    wrong = "000000" if code != "000000" else "111111"
    new = {"email": "asha@example.com", "password": "newpass123", "confirm_password": "newpass123"}
    assert b"Wrong or expired" in post("/reset-password", code=wrong, **new).data
    assert b"Password changed" in post("/reset-password", code=code, **new).data
    assert b"Wrong or expired" in post("/reset-password", code=code, **new).data
    assert b"Incorrect email or password" not in post("/login", email="asha@example.com", password="newpass123").data


def test_my_orders_api_requires_login_and_shows_live_status(client):
    assert client.get("/api/my-orders").status_code in (302, 401, 403)
    _login(client, "student@canteen.local", "Student@123")
    tok = _extract_csrf(client.get("/dashboard"))
    client.post("/order", data={"csrf_token": tok, "food_id": ["1"], "quantity": ["1"], "payment_method": "cash"})
    r = client.get("/api/my-orders")
    assert r.status_code == 200 and r.json == {"1": {"status": "Placed", "locker": None}}
    page = client.get("/dashboard").get_data(as_text=True)
    assert 'data-live-steps="1"' in page and 'id="voiceEnable"' in page
    client.get("/logout")
    _login(client, "kitchen@canteen.local", "Kitchen@123")
    ktok = _extract_csrf(client.get("/kitchen"))
    client.post("/kitchen/status/1", data={"csrf_token": ktok, "status": "Preparing"})
    client.get("/logout")
    _login(client, "student@canteen.local", "Student@123")
    assert client.get("/api/my-orders").json == {"1": {"status": "Preparing", "locker": None}}


def test_complaint_box_student_to_admin_reply_and_role_guards(client):
    _login(client, "student@canteen.local", "Student@123")
    tok = _extract_csrf(client.get("/dashboard"))
    assert client.post("/complaint", data={"csrf_token": tok, "message": "   "}, follow_redirects=True).status_code == 200
    r = client.post("/complaint", data={"csrf_token": tok, "message": "Dosa was cold"}, follow_redirects=True)
    assert b"sent to the admin" in r.data and b"Waiting for a reply" in r.data
    client.get("/logout")

    _login(client, "kitchen@canteen.local", "Kitchen@123")
    ktok = _extract_csrf(client.get("/kitchen"))
    assert client.post("/admin/complaint/1/reply", data={"csrf_token": ktok, "reply": "x"}).status_code in (302, 403)
    assert b"Dosa was cold" not in client.get("/kitchen").data
    client.get("/logout")

    _login(client, "admin@canteen.local", "Admin@123")
    page = client.get("/admin")
    assert b"Dosa was cold" in page.data
    atok = _extract_csrf(page)
    r = client.post("/admin/complaint/1/reply", data={"csrf_token": atok, "reply": "We will fix it"}, follow_redirects=True)
    assert b"Reply sent" in r.data
    client.get("/logout")

    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard").get_data(as_text=True)
    assert "We will fix it" in dash and "Admin reply" in dash
