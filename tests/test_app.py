import os
import re
import pytest

os.environ["ADMIN_PASSWORD"] = "Admin@123"
os.environ["STUDENT_PASSWORD"] = "Student@123"
os.environ["KITCHEN_PASSWORD"] = "Kitchen@123"
from app import app, init_db, get_db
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


def test_student_usn_registration_and_profile(client):
    reg_page = client.get("/register")
    tok = _extract_csrf(reg_page)
    r = client.post(
        "/register",
        data={
            "csrf_token": tok,
            "name": "Rohan Gupta",
            "usn": "1MS24CS088",
            "email": "rohan.g@college.edu",
            "phone": "+919811223344",
            "department": "Computer Science",
            "password": "StrongPass123!",
            "confirm_password": "StrongPass123!",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"Registration successful" in r.data

    # Login and verify student profile details (Name, Phone, Email displayed; USN and branch hidden per request)
    _login(client, "rohan.g@college.edu", "StrongPass123!")
    dash = client.get("/dashboard").get_data(as_text=True)
    assert "Rohan Gupta" in dash
    assert "+919811223344" in dash

    prof = client.get("/profile").get_data(as_text=True)
    assert "Rohan Gupta" in prof
    assert "+919811223344" in prof
    assert "rohan.g@college.edu" in prof
    assert prof.count("USN") == 0
    assert "Branch" not in prof
    assert "Department" not in prof

    # Verify database still stores the optional registered USN
    with app.app_context():
        db = get_db()
        u = db.execute("SELECT usn FROM users WHERE email='rohan.g@college.edu'").fetchone()
        assert u and u["usn"] == "1MS24CS088"


def test_three_counters_seeded_and_menu_separation(client):
    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard").get_data(as_text=True)

    # All three counters present
    assert "Counter A – Tiffin" in dash
    assert "Counter B – Snacks" in dash
    assert "Counter C – Lunch" in dash

    # Required foods from prompt are present
    assert "Masala Dosa" in dash
    assert "Samosa" in dash
    assert "South Indian Meals" in dash


def test_utility_ai_recommendation_format_and_zero_food_utility():
    counters = [
        {"id": 1, "name": "Counter A – Tiffin", "queue_length": 4, "avg_service_minutes": 2.0, "max_capacity": 20},
        {"id": 2, "name": "Counter B – Snacks", "queue_length": 12, "avg_service_minutes": 1.5, "max_capacity": 20},
        {"id": 3, "name": "Counter C – Lunch", "queue_length": 20, "avg_service_minutes": 2.0, "max_capacity": 20},
    ]
    rec = recommend_counter(counters, food_available=True)
    assert rec["counter_id"] == 1
    assert "Best Counter for You: Counter A – Tiffin." in rec["display_message"]
    assert "Estimated Waiting Time: 8 Minutes." in rec["display_message"]

    # When food is unavailable, utility must drop to 0
    rec_no_food = recommend_counter(counters, food_available=False)
    assert rec_no_food["utility"] == 0
    assert "unavailable" in rec_no_food["reason"].lower()


def test_smart_locker_expiry_and_collection(client):
    from datetime import datetime, timedelta
    from app import get_db
    from services.lockers import allocate_locker, verify_collection_pin

    with app.app_context():
        db = get_db()
        # Create an order
        cur = db.execute(
            "INSERT INTO orders(user_id, counter_id, total, status, created_at) VALUES(1, 1, 150.0, 'Preparing', ?)",
            (datetime.now().isoformat(timespec="seconds"),),
        )
        oid = cur.lastrowid
        locker_id, pin = allocate_locker(db, oid)
        assert locker_id is not None
        assert len(pin) == 6

        # Mark ready with expiry in the past
        past_iso = (datetime.now() - timedelta(minutes=35)).isoformat(timespec="seconds")
        import hashlib
        pin_hash = hashlib.sha256(pin.encode("utf-8")).hexdigest()
        db.execute(
            "UPDATE orders SET status='Ready', locker_id=?, pin_hash=?, pin_expires=? WHERE id=?",
            (locker_id, pin_hash, past_iso, oid),
        )
        db.commit()

        # Attempt collection with expired PIN
        ok, msg = verify_collection_pin(db, oid, pin)
        assert ok is False
        assert "expired" in msg.lower()

        # Check order is marked Expired and locker is released
        order = db.execute("SELECT status, locker_id FROM orders WHERE id=?", (oid,)).fetchone()
        assert order["status"] == "Expired"

        locker = db.execute("SELECT status FROM lockers WHERE id=?", (locker_id,)).fetchone()
        assert locker["status"] == "available"


def test_ai_operations_reports_and_counter_performance(client):
    _login(client, "admin@canteen.local", "Admin@123")
    rep = client.get("/ai-operations").get_data(as_text=True)
    assert "Daily Sales, Earnings &amp; Counter Performance" in rep
    assert "Counter A – Tiffin" in rep
    assert "Counter B – Snacks" in rep
    assert "Counter C – Lunch" in rep
    assert "Counter Revenue &amp; Orders Comparison" in rep


def test_mobile_login_and_optional_usn(client):
    # Register without USN
    reg_page = client.get("/register")
    tok = _extract_csrf(reg_page)
    r = client.post(
        "/register",
        data={
            "csrf_token": tok,
            "name": "Rohan Sharma",
            "email": "rohan@campus.edu",
            "phone": "9876543210",
            "department": "Mechanical",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"Registration successful" in r.data

    # Log in using 10-digit mobile number instead of email
    login_page = client.get("/login")
    login_tok = _extract_csrf(login_page)
    resp = client.post(
        "/login",
        data={"email": "9876543210", "password": "Password123!", "csrf_token": login_tok},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Rohan Sharma" in resp.data
    assert client.get("/dashboard").status_code == 200


def test_forgot_password_via_mobile_phone_only(client):
    from app import get_db
    from werkzeug.security import generate_password_hash

    # Register a student account with campus email
    reg_page = client.get("/register")
    reg_tok = _extract_csrf(reg_page)
    r = client.post(
        "/register",
        data={
            "csrf_token": reg_tok,
            "name": "Kavya Murthy",
            "email": "kavya@campus.edu",
            "phone": "9876543210",
            "department": "Electronics",
            "password": "InitialPassword123!",
            "confirm_password": "InitialPassword123!",
        },
        follow_redirects=True,
    )
    assert r.status_code == 200
    assert b"Registration successful" in r.data

    # Request reset code using only mobile phone (email empty)
    fp_page = client.get("/forgot-password")
    tok = _extract_csrf(fp_page)
    resp = client.post(
        "/forgot-password",
        data={"phone": "9876543210", "email": "", "csrf_token": tok},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"6-digit code has been sent" in resp.data

    # Set known test verification code in password_resets
    test_code = "654321"
    with app.app_context():
        db = get_db()
        user = db.execute("SELECT id FROM users WHERE phone LIKE '%9876543210'").fetchone()
        assert user is not None
        db.execute(
            "UPDATE password_resets SET code_hash=? WHERE user_id=?",
            (generate_password_hash(test_code), user["id"]),
        )
        db.commit()

    # Reset password using mobile phone and 6-digit code (email optional)
    rp_page = client.get(f"/reset-password?phone=9876543210")
    rp_tok = _extract_csrf(rp_page)
    reset_resp = client.post(
        "/reset-password",
        data={
            "phone": "9876543210",
            "email": "",
            "code": test_code,
            "password": "NewSecurePassword456!",
            "confirm_password": "NewSecurePassword456!",
            "csrf_token": rp_tok,
        },
        follow_redirects=True,
    )
    assert reset_resp.status_code == 200
    assert b"Password changed successfully" in reset_resp.data

    # Verify login with the new password using mobile number
    login_page = client.get("/login")
    l_tok = _extract_csrf(login_page)
    new_login = client.post(
        "/login",
        data={"email": "9876543210", "password": "NewSecurePassword456!", "csrf_token": l_tok},
        follow_redirects=True,
    )
    assert new_login.status_code == 200
    assert b"Kavya Murthy" in new_login.data


def test_homepage_shows_counter_a_b_c_and_utility_ai_when_opened(client):
    home = client.get("/").get_data(as_text=True)
    # Check that Utility AI Best Queue Recommendation is displayed immediately
    assert "Best Counter for You:" in home
    assert "Utility Score" in home
    assert "AI Smart Queue Choice" in home

    # Check that all three counters are prominently displayed
    assert "Three Canteen Counters Status" in home
    assert "Counter A – Tiffin" in home
    assert "Counter B – Snacks" in home
    assert "Counter C – Lunch" in home
    assert "Waiting in Line" in home
    assert "Est. Wait Time" in home
    assert "Queue Condition:" in home
    assert "Food Availability:" in home

    # Food items are NOT displayed on the public homepage (only student login and select counter)
    assert 'id="food-cards-grid"' not in home
    assert 'id="foodDetailModal"' not in home
    assert "Today's Chef Specials" not in home
    assert "Explore the Menu" not in home
    assert "Student Login" in home
    assert "Counter Menu Access" in home


def test_food_tap_opens_animation_on_student_dashboard_and_legacy_foods_deactivated(client):
    # 1. Homepage does NOT display food cards or older orders
    home = client.get("/").get_data(as_text=True)
    assert 'id="foodDetailModal"' not in home
    assert "Your Recent Orders" not in home

    # 2. Student dashboard has tap-to-animate food cards and no bulky watch button
    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard").get_data(as_text=True)
    assert 'id="foodDetailModal"' in dash
    assert 'id="food-cards-grid"' in dash
    assert 'id="sceneDosa"' in dash
    assert 'id="sceneIdli"' in dash
    assert 'id="sceneSamosa"' in dash
    assert 'id="sceneBurger"' in dash
    assert 'id="sceneFries"' in dash
    assert 'id="sceneMomos"' in dash
    assert 'id="sceneBiryani"' in dash
    assert "food-interactive-card" in dash
    assert "openFoodModal(" in dash
    # Bulky separate button removed in favor of direct tap on the card
    assert "Watch Food Prep Animation" not in dash

    # 3. Verify legacy items (like Paneer Butter Masala & Naan) are deactivated
    with app.app_context():
        db = get_db()
        legacy = db.execute("SELECT active FROM foods WHERE name='Paneer Butter Masala & Naan'").fetchone()
        if legacy:
            assert legacy["active"] == 0

        # Verify active foods count across the three counters
        cnt_a = db.execute("SELECT COUNT(*) FROM foods WHERE counter_id=1 AND active=1").fetchone()[0]
        cnt_b = db.execute("SELECT COUNT(*) FROM foods WHERE counter_id=2 AND active=1").fetchone()[0]
        cnt_c = db.execute("SELECT COUNT(*) FROM foods WHERE counter_id=3 AND active=1").fetchone()[0]
        assert cnt_a >= 10
        assert cnt_b >= 10
        assert cnt_c >= 10


def test_unique_food_photos_speed_gauge_and_clean_profile(client):
    # 1. Verify all 30 food items in the database have distinct image files on disk
    with app.app_context():
        db = get_db()
        foods = db.execute("SELECT id, name, counter_id, image FROM foods WHERE active=1 ORDER BY id").fetchall()
        req_30_names = [
            # Counter A
            "Idli", "Masala Dosa", "Plain Dosa", "Set Dosa", "Rava Dosa", "Vada", "Poori", "Upma", "Pongal", "Uttapam",
            # Counter B
            "Samosa", "Onion Bajji", "Mirchi Bajji", "Veg Sandwich", "Veg Burger", "French Fries", "Veg Puff", "Cutlet", "Momos", "Pani Puri",
            # Counter C
            "South Indian Meals", "North Indian Meals", "Veg Thali", "Sambar Rice", "Curd Rice", "Lemon Rice", "Tomato Rice", "Veg Pulao", "Veg Biryani", "Chapati with Curry"
        ]
        
        found_foods = [f for f in foods if f["name"] in req_30_names]
        assert len(found_foods) >= 30, f"Expected at least 30 required foods, found {len(found_foods)}"
        
        images_set = set()
        for f in found_foods:
            img = f["image"]
            assert img, f"Food {f['name']} is missing image path"
            local_path = img.lstrip("/")
            assert os.path.exists(local_path), f"Image file {local_path} for {f['name']} does not exist on disk"
            images_set.add(img)
            
        assert len(images_set) == 30, f"Expected 30 unique images for the 30 required foods, got {len(images_set)}"

    # 2. Verify homepage displays counter photos, speed gauges, and fastest queue badge
    home = client.get("/").get_data(as_text=True)
    assert "counter_tiffin.jpg" in home
    assert "counter_snacks.jpg" in home
    assert "counter_lunch.jpg" in home
    assert "speed-gauge-svg" in home
    assert "FASTEST QUEUE" in home
    assert "AI BEST CHOICE" in home

    # 3. Verify student dashboard displays counter photos, speed gauges, and default recommended counter
    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard").get_data(as_text=True)
    assert "counter_tiffin.jpg" in dash
    assert "counter_snacks.jpg" in dash
    assert "counter_lunch.jpg" in dash
    assert "speed-gauge-svg" in dash
    assert "FASTEST QUEUE" in dash
    assert "data-default-counter=" in dash
    assert "counter-tabs-bar" in dash

    # 4. Verify student profile does NOT contain USN or Branch/Department
    prof = client.get("/profile").get_data(as_text=True)
    assert prof.count("USN") == 0
    assert "Branch" not in prof
    assert "Department" not in prof
    assert "Full Name" in prof
    assert "Mobile Number" in prof
    assert "Email Address" in prof
    assert "Change Password" in prof


def test_food_modal_opens_instantly_without_heavy_blur(client):
    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard").get_data(as_text=True)

    # Modal uses instant pop class instead of slow Bootstrap fade + heavy blur
    assert 'class="modal food-modal-instant" id="foodDetailModal"' in dash
    assert "food-modal-surface" in dash
    assert "backdrop-filter: blur(20px)" not in dash
    # Static CSS and JS are cache-busted so browsers load updates immediately
    assert "style.css?v=fast8" in dash
    assert "food_prep_video.js?v=fast8" in dash
    assert "app.js?v=fast12" in dash

    # Verify modal is placed outside <main class="page-shell"> so backdrop never traps it
    pos_main_open = dash.find("<main ")
    pos_main_close = dash.find("</main>")
    pos_modal = dash.find('id="foodDetailModal"')
    assert pos_modal > pos_main_close and pos_modal > pos_main_open

    # Verify 1.0s part-by-part video stage elements exist in modal
    assert 'id="foodPrepVideoEl"' in dash
    assert 'id="foodPrepVideoSvg"' in dash
    assert 'id="prepVideoProgressFill"' in dash
    assert 'id="prepStepChips"' in dash
    assert 'id="prepVideoTimer"' in dash
    assert 'id="prepVideoDishTag"' in dash

    # Verify JS and CSS use lightweight class-toggle animation restart instead of cloneNode
    with open("static/app.js", encoding="utf-8") as f:
        js = f.read()
    assert "restartPrepAnimation" in js
    assert "cloneNode(true)" not in js
    assert "prep-active" in js
    assert "playFoodPrepVideo" in js

    with open("static/style.css", encoding="utf-8") as f:
        css = f.read()
    assert ".food-modal-instant.show .modal-dialog" in css
    assert "touch-action: manipulation;" in css
    assert ".prep-svg:not(.prep-active) *" in css
    assert "vpBarRun 1s linear forwards" in css
    assert "0.72s forwards" in css  # Part 5 finishes inside 1.0s (0.72 + 0.24 = 0.96s)


def test_home_first_speed_comparison_and_animated_gauges(client):
    # 1. Opening website root (/), /home, or /index displays Home page directly (HTTP 200, NOT redirect to /login)
    for path in ("/", "/home", "/index"):
        home_resp = client.get(path, follow_redirects=False)
        assert home_resp.status_code == 200
        home = home_resp.get_data(as_text=True)
        assert "Three Canteen Counters Status" in home
        assert "Student Login" in home
        assert "data-speed-gauge" in home
        assert "data-target-score=" in home
        assert "speed-gauge-arc" in home
        assert "speed-gauge-needle" not in home  # Clock stick/needle removed
        assert "data-replay-gauges" in home
        assert ">0%</div>" in home  # Starts at 0% before video-style sweep

    # Login page has a clear 1-tap Home link
    login_html = client.get("/login").get_data(as_text=True)
    assert 'href="/"' in login_html

    # Opening /dashboard while logged out redirects to Home page (/) first, NOT directly to /login
    dash_unauth = client.get("/dashboard", follow_redirects=False)
    assert dash_unauth.status_code == 302
    assert dash_unauth.headers.get("Location", "").endswith("/")
    assert "/login" not in dash_unauth.headers.get("Location", "")

    # 2. Clicking AI Queue / Compare Counters from Home page does NOT redirect guests to login
    rec_resp = client.get("/recommend", follow_redirects=False)
    assert rec_resp.status_code == 200
    rec_html = rec_resp.get_data(as_text=True)
    assert "AI Queue Speed Rating Comparison" in rec_html
    assert "data-speed-gauge" in rec_html
    assert "data-speed-bar=" in rec_html
    assert "speed-gauge-arc" in rec_html
    assert "speed-gauge-needle" not in rec_html  # Clock stick/needle removed
    assert "FASTEST" in rec_html

    # 3. Utility API is accessible and exposes speed rating fields
    api_rec = client.get("/api/recommend")
    assert api_rec.status_code == 200
    data = api_rec.get_json()
    assert data["ranked"]
    for item in data["ranked"]:
        assert "speed_score" in item
        assert "speed_label" in item
        assert "is_fastest" in item

    # 4. Verify food modal repeat-open safety and needle-free arc animation
    with open("static/app.js", encoding="utf-8") as f:
        js = f.read()
    assert "clearStuckBackdrops" in js
    assert "fallback-open" in js
    assert "animateGaugeWidget" in js
    assert "animateSpeedBar" in js
    assert "speed-gauge-needle" not in js
    assert "pageshow" in js

    # 5. Verify all 30 official dishes have custom 1-second 5-part cooking video recipes
    with open("static/food_prep_video.js", encoding="utf-8") as f:
        video_js = f.read()
    req_30_lower = [
        "idli", "masala dosa", "plain dosa", "set dosa", "rava dosa", "vada", "poori", "upma", "pongal", "uttapam",
        "samosa", "onion bajji", "mirchi bajji", "veg sandwich", "veg burger", "french fries", "veg puff", "cutlet", "momos", "pani puri",
        "south indian meals", "north indian meals", "veg thali", "sambar rice", "curd rice", "lemon rice", "tomato rice", "veg pulao", "veg biryani", "chapati with curry",
    ]
    for dish in req_30_lower:
        assert f'"{dish}": makeRecipe(' in video_js, f"Missing 1s video recipe for {dish}"


def test_all_30_mp4_videos_and_streaming_route(client):
    expected_slugs = [
        "idli", "masala-dosa", "plain-dosa", "set-dosa", "rava-dosa", "vada", "poori", "upma", "pongal", "uttapam",
        "samosa", "onion-bajji", "mirchi-bajji", "veg-sandwich", "veg-burger", "french-fries", "veg-puff", "cutlet", "momos", "pani-puri",
        "south-indian-meals", "north-indian-meals", "veg-thali", "sambar-rice", "curd-rice", "lemon-rice", "tomato-rice", "veg-pulao", "veg-biryani", "chapati-with-curry",
    ]
    for slug in expected_slugs:
        path = os.path.join("assets", "videos", f"{slug}.mp4")
        assert os.path.exists(path), f"Missing MP4 video: {path}"
        assert os.path.getsize(path) > 10_000, f"MP4 video too small / corrupt: {path}"

    # Verify Flask serves MP4 with video/mp4 MIME type
    resp = client.get("/assets/videos/masala-dosa.mp4")
    assert resp.status_code == 200
    assert resp.mimetype == "video/mp4"

    # Missing video returns 404 (triggers client CSS/SVG fallback cleanly)
    assert client.get("/assets/videos/does-not-exist.mp4").status_code == 404

    # Verify modal has muted inline autoplay video, Replay + Close only (NO Next button), and cart controls
    _login(client, "student@canteen.local", "Student@123")
    dash = client.get("/dashboard").get_data(as_text=True)
    modal_html = dash[dash.find('id="foodDetailModal"'):]
    assert 'muted' in modal_html
    assert 'playsinline' in modal_html
    assert 'autoplay' in modal_html
    assert 'id="replayPrepAnimBtn"' in modal_html
    assert '>Close</button>' in modal_html
    assert '>Next</button>' not in modal_html
    assert 'id="modalQtyVal"' in modal_html
    assert 'id="modalAddToCartBtn"' in modal_html

    with open("static/app.js", encoding="utf-8") as f:
        js = f.read()
    assert "/assets/videos/${slug}.mp4?v=ghibli4" in js
    assert "resetFoodVideoEl" in js
    assert "startSvgFallback" in js
    assert "showCartToast" in js

    for sb_slug in expected_slugs:
        sb_path = os.path.join("assets", "storyboards", f"{sb_slug}.jpg")
        assert os.path.exists(sb_path), f"Missing storyboard: {sb_path}"
        assert os.path.getsize(sb_path) > 50_000
    assert "cart-counter-summary" in js

    # Verify accessible counter tabs and sticky cart summary exist on student dashboard
    assert 'role="tablist"' in dash
    assert 'id="cart-counter-summary"' in dash

    # Place a multi-counter order (Counter A + Counter B + Counter C) and verify each item shows its counter
    tok = _extract_csrf(client.get("/dashboard"))
    with app.app_context():
        db = get_db()
        id_a = db.execute("SELECT id FROM foods WHERE name='Masala Dosa'").fetchone()["id"]
        id_b = db.execute("SELECT id FROM foods WHERE name='Samosa'").fetchone()["id"]
        id_c = db.execute("SELECT id FROM foods WHERE name='Veg Biryani'").fetchone()["id"]
    client.post(
        "/order",
        data={
            "csrf_token": tok,
            "food_id": [str(id_a), str(id_b), str(id_c)],
            "quantity": ["1", "1", "1"],
            "payment_method": "cash",
        },
        follow_redirects=True,
    )
    dash_after = client.get("/dashboard").get_data(as_text=True)
    orders_section = dash_after[dash_after.find('id="tab-orders"'):dash_after.find('id="tab-notifs"')]
    assert "Counter A" in orders_section
    assert "Counter B" in orders_section
    assert "Counter C" in orders_section

    client.get("/logout")
    _login(client, "kitchen@canteen.local", "Kitchen@123")
    k_html = client.get("/kitchen").get_data(as_text=True)
    assert "Counter A" in k_html
    assert "Counter B" in k_html
    assert "Counter C" in k_html


def test_ten_minute_ai_counter_rotation_and_live_meta(client):
    from services.utility_agent import AI_CYCLE_INTERVAL_SEC, apply_ten_minute_ai_cycle, get_cycle_meta

    base_counters = [
        {"id": 1, "name": "Counter A – Tiffin", "queue_length": 4, "avg_service_minutes": 1.5, "max_capacity": 20, "active_orders": 0, "food_available": True},
        {"id": 2, "name": "Counter B – Snacks", "queue_length": 5, "avg_service_minutes": 2.0, "max_capacity": 18, "active_orders": 0, "food_available": True},
        {"id": 3, "name": "Counter C – Lunch", "queue_length": 3, "avg_service_minutes": 2.5, "max_capacity": 16, "active_orders": 0, "food_available": True},
    ]

    # Across three consecutive 10-minute slots, the AI recommendation rotates to all 3 counters
    t0 = 1_800_000_000  # exact multiple of 600s
    winners = []
    for slot_offset in (0, 1, 2):
        cycled = apply_ten_minute_ai_cycle(base_counters, now_ts=t0 + slot_offset * AI_CYCLE_INTERVAL_SEC)
        rec = recommend_counter(cycled, food_available=True)
        winners.append(rec["counter_id"])
    assert set(winners) == {1, 2, 3}, f"Expected all 3 counters to rotate across 10-min slots, got {winners}"

    # Heavy real active orders on the favored counter reroute AI away from it
    loaded = [dict(c) for c in base_counters]
    favored_id = winners[0]
    for c in loaded:
        if c["id"] == favored_id:
            c["active_orders"] = 14
    cycled_loaded = apply_ten_minute_ai_cycle(loaded, now_ts=t0)
    rerouted = recommend_counter(cycled_loaded, food_available=True)
    assert rerouted["counter_id"] != favored_id

    # Metadata reports exact 10-minute cadence and MM:SS format
    meta = get_cycle_meta(now_ts=t0 + 125)
    assert meta["cycle_interval_sec"] == 600
    assert meta["next_update_in_sec"] == 475
    assert meta["next_update_mmss"] == "07:55"

    # API, Home, and Student Dashboard expose live countdown metadata
    api_data = client.get("/api/recommend").get_json()
    assert api_data["cycle_interval_sec"] == 600
    assert 1 <= api_data["next_update_in_sec"] <= 600
    assert ":" in api_data["next_update_mmss"]

    home_html = client.get("/").get_data(as_text=True)
    assert "Updates every 10 min" in home_html
    assert "data-ai-countdown" in home_html
    assert "data-ai-rec-banner" in home_html

    _login(client, "student@canteen.local", "Student@123")
    dash_html = client.get("/dashboard").get_data(as_text=True)
    assert "Updates every 10 min" in dash_html
    assert "data-ai-countdown" in dash_html
    assert "data-ai-rec-banner" in dash_html
    assert "data-counter-card=" in dash_html


def test_welcome_storefront_intro_on_home_only(client):
    # Static assets exist for before/after desktop & mobile renovation time-lapse
    for img_name in (
        "welcome_before_desktop.jpg",
        "welcome_storefront_blank.jpg",
        "welcome_before_mobile.jpg",
        "welcome_storefront_mobile.jpg",
    ):
        backdrop = os.path.join("static", "images", img_name)
        assert os.path.exists(backdrop)
        assert os.path.getsize(backdrop) > 50_000
    assert os.path.exists(os.path.join("static", "welcome_intro.css"))
    assert os.path.exists(os.path.join("static", "welcome_intro.js"))

    # Home page includes clean full-bleed renovation welcome overlay outside <main>
    home_html = client.get("/").get_data(as_text=True)
    assert 'id="scWelcomeIntro"' in home_html
    assert 'id="scIntroSkip"' not in home_html
    assert "sc-intro-caption" not in home_html
    assert "sc-renovation-fascia-layer" in home_html
    assert "sc-renovation-lights" in home_html
    assert "sc-garland-svg" in home_html
    assert "welcome_intro.css?v=intro5" in home_html
    assert "welcome_intro.js?v=intro5" in home_html
    assert "three_scene.js?v=3d2" in home_html
    assert 'id="heroRotateHint"' in home_html
    assert "welcome_before_desktop.jpg" in home_html
    assert "welcome_before_mobile.jpg" in home_html
    assert "welcome_storefront_blank.jpg" in home_html
    assert "welcome_storefront_mobile.jpg" in home_html
    assert "WELCOME TO" in home_html
    assert "SMART AI CANTEEN" in home_html
    assert "data-replay-welcome" in home_html
    assert home_html.find('id="scWelcomeIntro"') > home_html.find("</main>")

    # Other pages do NOT load the welcome splash
    login_html = client.get("/login").get_data(as_text=True)
    assert 'id="scWelcomeIntro"' not in login_html
    assert "auth_reno.css?v=reno1" in login_html
    assert 'id="loginCardShell"' in login_html
    assert 'id="toggleLoginPwd"' in login_html
    assert os.path.exists(os.path.join("static", "auth_reno.css"))
    assert os.path.exists(os.path.join("static", "auth_reno.js"))

    _login(client, "student@canteen.local", "Student@123")
    dash_html = client.get("/dashboard").get_data(as_text=True)
    assert 'id="scWelcomeIntro"' not in dash_html

    # Confirm 3D hero script supports touch drag, inertia, and pinch-to-zoom
    with open(os.path.join("static", "three_scene.js"), encoding="utf-8") as f:
        tjs = f.read()
    assert "setPointerCapture" in tjs
    assert "getPinchDistance" in tjs
    assert "touchAction = \"none\"" in tjs


def test_auth_renovation_pages_and_glassy_anime_galleries(client):
    # Storyboard route serves JPEG storyboards with 404 on missing files
    sb_resp = client.get("/assets/storyboards/masala-dosa.jpg")
    assert sb_resp.status_code == 200
    assert sb_resp.mimetype == "image/jpeg"
    assert client.get("/assets/storyboards/does-not-exist.jpg").status_code == 404

    # All 3 auth pages use clean renovation time-lapse shell WITHOUT the green top garland line
    for route, title_text in (
        ("/login", "Welcome Back"),
        ("/register", "Student Registration"),
        ("/forgot-password", "Forgot Password"),
    ):
        html = client.get(route).get_data(as_text=True)
        assert "auth_reno.css?v=reno1" in html
        assert "auth_reno.js?v=reno1" in html
        assert "auth-blueprint-grid" in html
        assert "auth-scanline" in html
        assert "auth-garland-svg" not in html
        assert "data-auth-title" in html
        assert title_text in html

    # Home page keeps glassy surfaces (gal2) and ambient orbs, with Anime Kitchen Gallery REMOVED
    home_html = client.get("/").get_data(as_text=True)
    assert "gallery_anime.css?v=gal2" in home_html
    assert "anime-gallery-page" in home_html
    assert "glass-ambient-orb" in home_html
    assert 'id="anime-kitchen-gallery"' not in home_html
    assert 'id="animeLightboxModal"' not in home_html
    assert "gallery_anime.js" not in home_html

    # Kitchen page uses glassy layout (gal2), status rails, and ORIGINAL food photos (NOT anime storyboards)
    _login(client, "kitchen@canteen.local", "Kitchen@123")
    kitchen_html = client.get("/kitchen").get_data(as_text=True)
    assert "gallery_anime.css?v=gal2" in kitchen_html
    assert "anime-gallery-page" in kitchen_html
    assert "glass-ambient-orb" in kitchen_html
    assert "kitchen-sb-thumb" in kitchen_html
    assert "/assets/storyboards/" not in kitchen_html

    # Admin page uses glassy layout (gal2), animated order status, 3-counter real-photo dashboard, and anime 3D lockers
    client.get("/logout")
    _login(client, "admin@canteen.local", "Admin@123")
    admin_html = client.get("/admin").get_data(as_text=True)
    assert "gallery_anime.css?v=gal2" in admin_html
    assert "gallery_anime.js?v=gal1" in admin_html
    assert "admin_fx.css?v=adm3" in admin_html
    assert "anime-gallery-page" in admin_html
    assert "glass-ambient-orb" in admin_html
    assert 'id="adminCounterFoodDash"' in admin_html
    assert "All 3 Counters Food Status" in admin_html
    assert "Sold Out" in admin_html
    assert 'id="replayStatusAnimBtn"' in admin_html
    assert 'id="adminStatusBars"' in admin_html
    assert 'id="adminLockerGrid"' in admin_html
    assert "admin-locker-unit" in admin_html
    assert "locker-led-rail" in admin_html
    assert "/assets/storyboards/" not in admin_html
    assert "Anime Menu Gallery" not in admin_html
    assert 'id="animeLightboxModal"' in admin_html

    # Anime hide-and-seek password eye assets load globally on every password page
    assert os.path.exists(os.path.join("static", "anime_eye.css"))
    assert os.path.exists(os.path.join("static", "anime_eye.js"))
    for p_route in ("/login", "/register", "/reset-password"):
        p_html = client.get(p_route).get_data(as_text=True)
        assert "anime_eye.css?v=eye2" in p_html
        assert "anime_eye.js?v=eye1" in p_html
        assert 'type="password"' in p_html
    client.get("/logout")
    _login(client, "student@canteen.local", "Student@123")
    prof_html = client.get("/profile").get_data(as_text=True)
    assert "anime_eye.css?v=eye2" in prof_html
    assert "anime_eye.js?v=eye1" in prof_html
    assert 'type="password"' in prof_html






