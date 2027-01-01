import csv
import hashlib
import hmac
import io
import os
import secrets
import sqlite3
import tempfile
import uuid
from datetime import datetime, timedelta
from functools import wraps

from dotenv import load_dotenv
from flask import (
    Flask,
    Response,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from services.database import PostgresConnection
from services.integrations import (
    gemini_answer,
    integration_status_summary,
    send_textbee_sms,
    send_voice_call,
    send_whatsapp,
    verify_razorpay_signature,
)
from services.lockers import (
    allocate_locker,
    get_lockers,
    release_locker_admin,
    reset_order_pin,
    verify_collection_pin,
)
from services.utility_agent import (
    DEFAULT_WEIGHTS,
    apply_ten_minute_ai_cycle,
    get_cycle_meta,
    recommend_counter,
)

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif"}
CATEGORIES = ["Breakfast", "Lunch", "Snacks", "Dinner", "Drinks"]

app = Flask(__name__)
from werkzeug.middleware.proxy_fix import ProxyFix
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY") or os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config["DATABASE_PATH"] = os.getenv("DATABASE_PATH", os.path.join(BASE_DIR, "instance", "canteen.db"))
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024  # 4 MB max image upload
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(os.path.dirname(app.config["DATABASE_PATH"]) or ".", exist_ok=True)


def get_db():
    if "db" not in g:
        url = os.getenv("DATABASE_URL")
        if url:
            g.db = PostgresConnection(url)
        else:
            db_path = app.config["DATABASE_PATH"]
            os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
            g.db = sqlite3.connect(db_path)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
        check_and_expire_orders(g.db)
    return g.db


@app.teardown_appcontext
def close_db(error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _ensure_column(db, table, column, definition):
    if os.getenv("DATABASE_URL"):
        query = "SELECT column_name FROM information_schema.columns WHERE table_name=? AND table_schema=current_schema()"
        existing = {row[0] for row in db.execute(query, (table,)).fetchall()}
    else:
        existing = {row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def check_and_expire_orders(db):
    """Scan Ready orders whose 30-minute pickup window has passed and mark them Expired."""
    now_iso = datetime.now().isoformat(timespec="seconds")
    try:
        expired_rows = db.execute(
            """
            SELECT o.id, o.user_id, o.locker_id, u.phone, u.name
            FROM orders o
            JOIN users u ON u.id = o.user_id
            WHERE o.status = 'Ready' AND o.pin_expires IS NOT NULL AND o.pin_expires < ?
            """,
            (now_iso,),
        ).fetchall()
        for row in expired_rows:
            order_id = row["id"]
            locker_id = row["locker_id"]
            db.execute(
                "UPDATE orders SET status='Expired', pin_hash=NULL, pickup_code=NULL WHERE id=?",
                (order_id,),
            )
            if locker_id:
                db.execute(
                    "UPDATE lockers SET status='available', order_id=NULL, last_event='Expired (food safety removal)' WHERE id=?",
                    (locker_id,),
                )
                db.execute(
                    "INSERT INTO locker_events(locker_id, order_id, event, created_at) VALUES(?,?,?,?)",
                    (locker_id, order_id, "Expired after 30 min (food safety disposal)", now_iso),
                )
            log_notification(
                db,
                row["user_id"],
                "in_app",
                f"Order #{order_id} has expired (30-minute pickup window passed). Uncollected food has been cleared per safety guidelines.",
                "delivered_in_app",
                "order_expired",
            )
            kitchen_users = db.execute("SELECT id FROM users WHERE role IN ('kitchen', 'admin')").fetchall()
            for k in kitchen_users:
                log_notification(
                    db,
                    k["id"],
                    "in_app",
                    f"Order #{order_id} (Locker {locker_id or 'N/A'}) has expired after 30 minutes. Compartment released for safety disposal.",
                    "delivered_in_app",
                    "kitchen_order_expired",
                )
        if expired_rows:
            db.commit()
        return len(expired_rows)
    except Exception:
        return 0


def log_audit(db, action, details=""):
    db.execute(
        "INSERT INTO audit_logs(actor_id, action, details, created_at) VALUES(?,?,?,?)",
        (session.get("user_id"), action, details, datetime.now().isoformat(timespec="seconds")),
    )


def log_notification(db, user_id, channel, message, status, event_type="general"):
    db.execute(
        """
        INSERT INTO notifications(user_id, channel, message, status, event_type, is_read, created_at)
        VALUES(?,?,?,?,?,?,?)
        """,
        (user_id, channel, message, status, event_type, 0, datetime.now().isoformat(timespec="seconds")),
    )


def dispatch_external_notifications(db, user_id, phone, message, event_type, channels=("sms",)):
    """Record in-app notification + attempt configured external providers honestly."""
    results = {}
    log_notification(db, user_id, "in_app", message, "delivered_in_app", event_type)
    if not phone:
        for ch in channels:
            log_notification(db, user_id, ch, message, "no_phone_number", event_type)
            results[ch] = {"status": "no_phone_number"}
        return results
    for ch in channels:
        if ch == "sms":
            res = send_textbee_sms(phone, message)
        elif ch == "whatsapp":
            res = send_whatsapp(phone, message)
        elif ch == "voice":
            res = send_voice_call(phone, message)
        else:
            continue
        log_notification(db, user_id, ch, message, res["status"], event_type)
        results[ch] = res
    return results


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_uploaded_image(file_storage):
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename):
        return False
    ext = secure_filename(file_storage.filename).rsplit(".", 1)[1].lower()
    fname = f"food_{uuid.uuid4().hex[:12]}.{ext}"
    path = os.path.join(app.config["UPLOAD_FOLDER"], fname)
    file_storage.save(path)
    return f"/static/uploads/{fname}"


def _seed_password(name):
    """Password for a built-in account. Random (nobody can log in) if not set."""
    return os.getenv(name) or secrets.token_urlsafe(24)


def init_db(seed_demo_history=True):
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          email TEXT UNIQUE NOT NULL,
          phone TEXT,
          password_hash TEXT NOT NULL,
          role TEXT NOT NULL DEFAULT 'student',
          preferred_counter_id INTEGER,
          department TEXT DEFAULT 'Computer Science',
          created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS foods(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          category TEXT NOT NULL DEFAULT 'Snacks',
          description TEXT,
          price REAL NOT NULL,
          stock INTEGER NOT NULL DEFAULT 0,
          image TEXT,
          prep_minutes INTEGER DEFAULT 5,
          is_special INTEGER DEFAULT 0,
          is_veg INTEGER DEFAULT 1,
          calories INTEGER DEFAULT 280,
          rating REAL DEFAULT 4.5,
          active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS counters(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          specialty TEXT DEFAULT 'All',
          queue_length INTEGER DEFAULT 0,
          avg_service_minutes REAL DEFAULT 2.0,
          max_capacity INTEGER DEFAULT 20,
          active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS orders(
          id INTEGER PRIMARY KEY,
          user_id INTEGER NOT NULL,
          counter_id INTEGER,
          total REAL NOT NULL,
          discount_amount REAL DEFAULT 0,
          coupon_code TEXT,
          status TEXT NOT NULL,
          payment_method TEXT,
          payment_status TEXT DEFAULT 'pending',
          locker_id INTEGER,
          pin_hash TEXT,
          pin_expires TEXT,
          pin_attempts INTEGER DEFAULT 0,
          notes TEXT,
          created_at TEXT NOT NULL,
          collected_at TEXT,
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS order_items(
          id INTEGER PRIMARY KEY,
          order_id INTEGER,
          food_id INTEGER,
          quantity INTEGER,
          unit_price REAL,
          FOREIGN KEY(order_id) REFERENCES orders(id),
          FOREIGN KEY(food_id) REFERENCES foods(id)
        );
        CREATE TABLE IF NOT EXISTS coupons(
          code TEXT PRIMARY KEY,
          discount_percent INTEGER NOT NULL,
          active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS lockers(
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          status TEXT DEFAULT 'available',
          order_id INTEGER,
          last_event TEXT
        );
        CREATE TABLE IF NOT EXISTS locker_events(
          id INTEGER PRIMARY KEY,
          locker_id INTEGER,
          order_id INTEGER,
          event TEXT,
          created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS notifications(
          id INTEGER PRIMARY KEY,
          user_id INTEGER,
          channel TEXT,
          message TEXT,
          status TEXT,
          event_type TEXT DEFAULT 'general',
          is_read INTEGER DEFAULT 0,
          created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS feedback(
          id INTEGER PRIMARY KEY,
          user_id INTEGER,
          order_id INTEGER,
          food_id INTEGER,
          rating INTEGER,
          comment TEXT,
          created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS complaints(
          id INTEGER PRIMARY KEY,
          user_id INTEGER NOT NULL,
          message TEXT NOT NULL,
          reply TEXT,
          created_at TEXT,
          replied_at TEXT
        );
        CREATE TABLE IF NOT EXISTS favorites(
          id INTEGER PRIMARY KEY,
          user_id INTEGER NOT NULL,
          food_id INTEGER NOT NULL,
          UNIQUE(user_id, food_id),
          FOREIGN KEY(user_id) REFERENCES users(id),
          FOREIGN KEY(food_id) REFERENCES foods(id)
        );
        CREATE TABLE IF NOT EXISTS payments(
          id INTEGER PRIMARY KEY,
          order_id INTEGER NOT NULL,
          user_id INTEGER NOT NULL,
          amount REAL NOT NULL,
          method TEXT NOT NULL,
          status TEXT NOT NULL,
          reference TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT,
          FOREIGN KEY(order_id) REFERENCES orders(id),
          FOREIGN KEY(user_id) REFERENCES users(id)
        );
        CREATE TABLE IF NOT EXISTS stock_transactions(
          id INTEGER PRIMARY KEY,
          food_id INTEGER,
          change_amount INTEGER,
          reason TEXT,
          created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS password_resets(
          id INTEGER PRIMARY KEY,
          user_id INTEGER NOT NULL,
          code_hash TEXT NOT NULL,
          expires_at TEXT NOT NULL,
          attempts INTEGER DEFAULT 0,
          used INTEGER DEFAULT 0,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit_logs(
          id INTEGER PRIMARY KEY,
          actor_id INTEGER,
          action TEXT,
          details TEXT,
          created_at TEXT
        );
        """
    )

    # Safe migrations for pre-existing databases from the original ZIP
    _ensure_column(db, "users", "usn", "TEXT")
    _ensure_column(db, "users", "preferred_counter_id", "INTEGER")
    _ensure_column(db, "users", "department", "TEXT DEFAULT 'Computer Science'")
    _ensure_column(db, "users", "created_at", "TEXT")
    _ensure_column(db, "foods", "counter_id", "INTEGER")
    _ensure_column(db, "foods", "is_special", "INTEGER DEFAULT 0")
    _ensure_column(db, "foods", "is_veg", "INTEGER DEFAULT 1")
    _ensure_column(db, "foods", "calories", "INTEGER DEFAULT 280")
    _ensure_column(db, "foods", "rating", "REAL DEFAULT 4.5")
    _ensure_column(db, "counters", "specialty", "TEXT DEFAULT 'All'")
    _ensure_column(db, "counters", "max_capacity", "INTEGER DEFAULT 20")
    _ensure_column(db, "orders", "discount_amount", "REAL DEFAULT 0")
    _ensure_column(db, "orders", "coupon_code", "TEXT")
    _ensure_column(db, "orders", "pin_attempts", "INTEGER DEFAULT 0")
    _ensure_column(db, "orders", "notes", "TEXT")
    _ensure_column(db, "orders", "collected_at", "TEXT")
    _ensure_column(db, "orders", "pickup_code", "TEXT")
    _ensure_column(db, "notifications", "event_type", "TEXT DEFAULT 'general'")
    _ensure_column(db, "notifications", "is_read", "INTEGER DEFAULT 0")
    _ensure_column(db, "feedback", "food_id", "INTEGER")
    _ensure_column(db, "feedback", "created_at", "TEXT")

    now_iso = datetime.now().isoformat(timespec="seconds")

    # Seed users (always keep admin/student + add kitchen operator)
    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO users(name, email, phone, usn, password_hash, role, department, created_at) VALUES(?,?,?,?,?,?,?,?)",
            [
                ("Demo Admin", "admin@canteen.local", "9000000000", "ADM001", generate_password_hash(_seed_password("ADMIN_PASSWORD")), "admin", "Administration", now_iso),
                ("Demo Student", "student@canteen.local", "9000000001", "1MS21CS001", generate_password_hash(_seed_password("STUDENT_PASSWORD")), "student", "Computer Science", now_iso),
                ("Kitchen Chef", "kitchen@canteen.local", "9000000002", "KIT001", generate_password_hash(_seed_password("KITCHEN_PASSWORD")), "kitchen", "Canteen Kitchen", now_iso),
            ],
        )
    else:
        existing_kitchen = db.execute("SELECT id FROM users WHERE email='kitchen@canteen.local'").fetchone()
        if not existing_kitchen:
            db.execute(
                "INSERT INTO users(name, email, phone, usn, password_hash, role, department, created_at) VALUES(?,?,?,?,?,?,?,?)",
                ("Kitchen Chef", "kitchen@canteen.local", "9000000002", "KIT001", generate_password_hash(_seed_password("KITCHEN_PASSWORD")), "kitchen", "Canteen Kitchen", now_iso),
            )
        # Ensure student account has USN if empty
        db.execute("UPDATE users SET usn='1MS21CS001' WHERE email='student@canteen.local' AND (usn IS NULL OR usn='')")

    # Keep passwords in sync with ADMIN_PASSWORD / KITCHEN_PASSWORD / STUDENT_PASSWORD
    for _email, _var in (("admin@canteen.local", "ADMIN_PASSWORD"), ("kitchen@canteen.local", "KITCHEN_PASSWORD"), ("student@canteen.local", "STUDENT_PASSWORD")):
        if os.getenv(_var):
            db.execute("UPDATE users SET password_hash=? WHERE email=?", (generate_password_hash(os.getenv(_var)), _email))

    # Configure the 3 primary counters: Counter A – Tiffin, Counter B – Snacks, Counter C – Lunch
    counter_defs = [
        (1, "Counter A – Tiffin", "Tiffin", 4, 1.5, 20),
        (2, "Counter B – Snacks", "Snacks", 5, 2.0, 18),
        (3, "Counter C – Lunch", "Lunch", 3, 2.5, 16),
    ]
    for cid, cname, cspec, cq, cmin, ccap in counter_defs:
        exists = db.execute("SELECT id FROM counters WHERE id=?", (cid,)).fetchone()
        if exists:
            db.execute("UPDATE counters SET name=?, specialty=? WHERE id=?", (cname, cspec, cid))
        else:
            db.execute(
                "INSERT INTO counters(id, name, specialty, queue_length, avg_service_minutes, max_capacity, active) VALUES(?,?,?,?,?,?,1)",
                (cid, cname, cspec, cq, cmin, ccap),
            )

    # 30 Required Menu Items (10 in Counter A, 10 in Counter B, 10 in Counter C)
    required_30_foods = [
        # Counter A – Tiffin (id=1)
        ("Idli", "Tiffin", "Fluffy steamed rice cakes served with aromatic sambar and dual coconut chutneys.", 30.0, 40, "/static/images/foods/idli.jpg", 4, 0, 1, 220, 4.8, 1),
        ("Masala Dosa", "Tiffin", "Crispy golden crepe filled with fragrant spiced potato masala, served with sambar & chutney.", 45.0, 35, "/static/images/foods/masala_dosa.jpg", 7, 1, 1, 320, 4.9, 1),
        ("Plain Dosa", "Tiffin", "Crisp and golden savory crepe cooked on a hot cast iron tawa with fresh churned butter.", 35.0, 30, "/static/images/foods/plain_dosa.jpg", 5, 0, 1, 260, 4.6, 1),
        ("Set Dosa", "Tiffin", "Stack of three soft and spongy dosas served with creamy vegetable sagu and coconut chutney.", 40.0, 30, "/static/images/foods/set_dosa.jpg", 6, 0, 1, 290, 4.7, 1),
        ("Rava Dosa", "Tiffin", "Crispy semolina dosa laced with crushed black pepper, cumin seeds, and fresh green chillies.", 50.0, 25, "/static/images/foods/rava_dosa.jpg", 8, 1, 1, 310, 4.8, 1),
        ("Vada", "Tiffin", "Golden-fried crispy lentil doughnut fritters with a fluffy interior and crisp outer crust.", 25.0, 45, "/static/images/foods/vada.jpg", 4, 0, 1, 240, 4.7, 1),
        ("Poori", "Tiffin", "Golden puffed whole wheat pooris served with spiced potato sagu and tangy onion pickle.", 40.0, 35, "/static/images/foods/poori.jpg", 6, 0, 1, 360, 4.7, 1),
        ("Upma", "Tiffin", "Warm spiced semolina porridge tempered with roasted mustard seeds, curry leaves and cashews.", 30.0, 25, "/static/images/foods/upma.jpg", 5, 0, 1, 210, 4.5, 1),
        ("Pongal", "Tiffin", "Wholesome melted ghee rice and moong dal tempered with black pepper, ginger and crunchy cashews.", 35.0, 25, "/static/images/foods/pongal.jpg", 5, 0, 1, 280, 4.7, 1),
        ("Uttapam", "Tiffin", "Thick savory rice pancake topped with finely chopped onions, fresh tomatoes and green coriander.", 45.0, 30, "/static/images/foods/uttapam.jpg", 7, 0, 1, 290, 4.7, 1),

        # Counter B – Snacks (id=2)
        ("Samosa", "Snacks", "Flaky pyramid pastries filled with spiced cumin potatoes and green peas, with tamarind dip.", 25.0, 50, "/static/images/foods/samosa_snacks.jpg", 3, 0, 1, 280, 4.7, 2),
        ("Onion Bajji", "Snacks", "Thin sliced sweet onion rings dipped in spiced gram flour batter and fried until crisp golden.", 30.0, 40, "/static/images/foods/onion_bajji.jpg", 5, 0, 1, 250, 4.6, 2),
        ("Mirchi Bajji", "Snacks", "Fresh mild green bhavnagri chillies stuffed with tangy spices, batter-fried and dusted with chaat.", 30.0, 35, "/static/images/foods/mirchi_bajji.jpg", 5, 0, 1, 240, 4.6, 2),
        ("Veg Sandwich", "Snacks", "Toasted double-deck sandwich layered with mint chutney, crisp cucumber, tomatoes and cheese.", 45.0, 30, "/static/images/foods/veg_sandwich.jpg", 6, 0, 1, 260, 4.6, 2),
        ("Veg Burger", "Snacks", "Flame-toasted sesame bun with a spiced vegetable patty, crisp lettuce, cheese, and herb mayo.", 60.0, 30, "/static/images/foods/veg_burger.jpg", 7, 1, 1, 380, 4.8, 2),
        ("French Fries", "Snacks", "Crisp golden potato batons tossed in Himalayan rock salt and peri-peri spice with ketchup.", 50.0, 40, "/static/images/foods/french_fries.jpg", 5, 0, 1, 310, 4.7, 2),
        ("Veg Puff", "Snacks", "Multilayered flaky puff pastry envelope stuffed with savory curried vegetables.", 25.0, 40, "/static/images/foods/veg_puff.jpg", 3, 0, 1, 270, 4.5, 2),
        ("Cutlet", "Snacks", "Crispy crumb-coated spiced vegetable patties seared on the griddle, served with sweet dip.", 35.0, 30, "/static/images/foods/veg_cutlet.jpg", 5, 0, 1, 240, 4.6, 2),
        ("Momos", "Snacks", "Steamed Tibetan dumplings stuffed with minced cabbage, carrots and ginger, served with chilli dip.", 60.0, 35, "/static/images/foods/momos.jpg", 8, 1, 1, 220, 4.9, 2),
        ("Pani Puri", "Snacks", "Crisp hollow puris filled with spiced potato-chickpea mash, sweet dates dip, and chilled zesty mint pani.", 35.0, 50, "/static/images/foods/pani_puri.jpg", 3, 1, 1, 180, 4.9, 2),

        # Counter C – Lunch (id=3)
        ("South Indian Meals", "Lunch", "Traditional banana-leaf style feast with steamed rice, sambar, rasam, kootu, papad & payasam.", 75.0, 30, "/static/images/foods/veg_meals.jpg", 8, 1, 1, 580, 4.9, 3),
        ("North Indian Meals", "Lunch", "Rich thali with 2 butter chapatis, paneer butter masala, dal makhani, jeera rice & gulab jamun.", 85.0, 25, "/static/images/foods/north_indian_meals.jpg", 10, 1, 1, 640, 4.9, 3),
        ("Veg Thali", "Lunch", "Balanced daily campus thali with steamed rice, dal tadka, seasonal dry sabji, phulkas and curd.", 80.0, 30, "/static/images/foods/veg_thali.jpg", 8, 1, 1, 600, 4.8, 3),
        ("Sambar Rice", "Lunch", "Slow-simmered tangy sambar rice infused with pure ghee, drumsticks, shallots and curry leaves.", 45.0, 35, "/static/images/foods/sambar_rice.jpg", 5, 0, 1, 360, 4.7, 3),
        ("Curd Rice", "Lunch", "Cooling tempered curd rice garnished with roasted mustard seeds, ginger, green chillies & pomegranate.", 40.0, 35, "/static/images/foods/curd_rice.jpg", 4, 0, 1, 290, 4.8, 3),
        ("Lemon Rice", "Lunch", "Fragrant turmeric rice tossed with freshly squeezed lemon juice, crunchy peanuts and curry leaves.", 40.0, 30, "/static/images/foods/lemon_rice.jpg", 5, 0, 1, 340, 4.6, 3),
        ("Tomato Rice", "Lunch", "Spiced South Indian tomato bath cooked with ripe country tomatoes, whole spices and mint.", 45.0, 30, "/static/images/foods/tomato_rice.jpg", 5, 0, 1, 350, 4.6, 3),
        ("Veg Pulao", "Lunch", "Long-grain basmati rice cooked with garden green peas, carrots, French beans and whole aromatic spices.", 65.0, 30, "/static/images/foods/veg_fried_rice.jpg", 8, 0, 1, 420, 4.7, 3),
        ("Veg Biryani", "Lunch", "Dum-cooked royal basmati biryani layered with marinated vegetables, saffron milk, fried onions & raita.", 85.0, 25, "/static/images/foods/veg_biryani.jpg", 10, 1, 1, 490, 4.9, 3),
        ("Chapati with Curry", "Lunch", "Three soft hand-rolled whole wheat chapatis served with flavorful vegetable mixed curry & salad.", 50.0, 35, "/static/images/foods/chapati_curry.jpg", 7, 0, 1, 360, 4.7, 3),
    ]

    for fname, fcat, fdesc, fprice, fstock, fimg, fprep, fspec, fveg, fcal, frat, fcid in required_30_foods:
        existing_food = db.execute("SELECT id, stock FROM foods WHERE name=?", (fname,)).fetchone()
        if existing_food:
            cur_stock = existing_food["stock"]
            new_stock = max(cur_stock, fstock) if cur_stock <= 0 else cur_stock
            db.execute(
                "UPDATE foods SET counter_id=?, category=?, description=?, price=?, stock=?, image=?, prep_minutes=?, is_special=?, is_veg=?, calories=?, rating=?, active=1 WHERE id=?",
                (fcid, fcat, fdesc, fprice, new_stock, fimg, fprep, fspec, fveg, fcal, frat, existing_food["id"]),
            )
        else:
            db.execute(
                """
                INSERT INTO foods(name, category, description, price, stock, image, prep_minutes, is_special, is_veg, calories, rating, counter_id, active)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1)
                """,
                (fname, fcat, fdesc, fprice, fstock, fimg, fprep, fspec, fveg, fcal, frat, fcid),
            )

    # Deactivate older/legacy foods that are not part of the 30 official counter foods
    official_names = [f[0] for f in required_30_foods]
    placeholders = ",".join("?" for _ in official_names)
    db.execute(f"UPDATE foods SET active=0 WHERE name NOT IN ({placeholders})", official_names)

    if db.execute("SELECT COUNT(*) FROM lockers").fetchone()[0] == 0:
        db.executemany("INSERT INTO lockers(name) VALUES(?)", [(f"Locker {i}",) for i in range(1, 7)])

    db.execute("INSERT OR IGNORE INTO coupons(code, discount_percent, active) VALUES('WELCOME10', 10, 1)")
    db.execute("INSERT OR IGNORE INTO coupons(code, discount_percent, active) VALUES('CAMPUS15', 15, 1)")
    db.execute("INSERT OR IGNORE INTO coupons(code, discount_percent, active) VALUES('STUDENT5', 5, 1)")

    # Seed modest historical orders/reviews once on a fresh non-test DB so analytics charts are populated immediately
    if seed_demo_history and not app.config.get("TESTING") and db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
        student_row = db.execute("SELECT id FROM users WHERE role='student' LIMIT 1").fetchone()
        all_foods = db.execute("SELECT id, price FROM foods ORDER BY id").fetchall()
        all_counters = db.execute("SELECT id FROM counters ORDER BY id").fetchall()
        if student_row and all_foods and all_counters:
            sid = student_row["id"]
            base_dt = datetime.now()
            demo_orders = [
                (6, 9, [(0, 1), (10, 1)], "cash", "cash_paid_admin", "Collected"),
                (5, 12, [(2, 1), (11, 1)], "upi", "demo_pending", "Collected"),
                (4, 16, [(4, 2), (9, 2)], "cash", "cash_paid_admin", "Collected"),
                (3, 13, [(3, 1), (5, 1)], "qr", "demo_pending", "Collected"),
                (2, 19, [(7, 1), (11, 1)], "cash", "cash_paid_admin", "Collected"),
                (1, 10, [(1, 1), (10, 1)], "cash", "cash_paid_admin", "Collected"),
                (1, 17, [(6, 1), (9, 1)], "upi", "demo_pending", "Collected"),
                (0, 12, [(2, 1), (4, 1)], "cash", "cash_due", "Placed"),
            ]
            for idx, (days_ago, hour, items_idx, pay_method, pay_status, status) in enumerate(demo_orders):
                dt = (base_dt - timedelta(days=days_ago)).replace(hour=min(22, hour), minute=(idx * 13) % 60, second=0)
                dt_iso = dt.isoformat(timespec="seconds")
                total = 0.0
                valid_items = []
                for f_idx, qty in items_idx:
                    if f_idx < len(all_foods):
                        food_row = all_foods[f_idx]
                        total += food_row["price"] * qty
                        valid_items.append((food_row["id"], qty, food_row["price"]))
                cid = all_counters[idx % len(all_counters)]["id"]
                cur = db.execute(
                    """
                    INSERT INTO orders(user_id, counter_id, total, status, payment_method, payment_status, created_at, collected_at)
                    VALUES(?,?,?,?,?,?,?,?)
                    """,
                    (sid, cid, round(total, 2), status, pay_method, pay_status, dt_iso, dt_iso if status == "Collected" else None),
                )
                oid = cur.lastrowid
                for fid, qty, price in valid_items:
                    db.execute(
                        "INSERT INTO order_items(order_id, food_id, quantity, unit_price) VALUES(?,?,?,?)",
                        (oid, fid, qty, price),
                    )
                db.execute(
                    "INSERT INTO payments(order_id, user_id, amount, method, status, reference, created_at) VALUES(?,?,?,?,?,?,?)",
                    (oid, sid, round(total, 2), pay_method, pay_status, f"DEMO-SEED-{oid}", dt_iso),
                )
            if db.execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 0:
                db.executemany(
                    "INSERT INTO feedback(user_id, order_id, food_id, rating, comment, created_at) VALUES(?,?,?,?,?,?)",
                    [
                        (sid, 1, all_foods[0]["id"], 5, "Super crispy Masala Dosa and piping hot sambar!", now_iso),
                        (sid, 2, all_foods[2]["id"], 5, "Filling Veg Meals thali at a great campus price.", now_iso),
                        (sid, 3, all_foods[4]["id"], 4, "Fresh evening samosas with tasty mint chutney.", now_iso),
                    ],
                )
            log_notification(
                db, sid, "in_app",
                "Welcome to Smart Canteen AI! Demo history records have been seeded for analytics charts.",
                "delivered_in_app", "welcome",
            )

    db.commit()


# ---------------------------------------------------------------------------
# Security: CSRF protection & Context Helpers
# ---------------------------------------------------------------------------
def get_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(24)
    return session["csrf_token"]


@app.before_request
def csrf_protect():
    if app.config.get("WTF_CSRF_ENABLED", True) is False or app.config.get("TESTING") and request.headers.get("X-Skip-CSRF") == "1":
        return
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        # Skip CSRF only in pytest when explicitly disabled via app.config["CSRF_ENABLED"] = False
        if not app.config.get("CSRF_ENABLED", True):
            return
        token = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
        if not token and request.is_json:
            body = request.get_json(silent=True) or {}
            token = body.get("csrf_token")
        expected = session.get("csrf_token")
        if not expected or not token or not hmac.compare_digest(str(token), str(expected)):
            if request.is_json or request.path.startswith("/api/") or request.path == "/chat":
                return jsonify({"error": "Invalid or missing CSRF token. Refresh the page and retry."}), 400
            flash("Session security check failed. Please try submitting the form again.", "error")
            return redirect(request.referrer or url_for("index"))


@app.context_processor
def inject_globals():
    unread = 0
    if session.get("user_id"):
        try:
            unread = get_db().execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0",
                (session["user_id"],),
            ).fetchone()[0]
        except sqlite3.Error:
            unread = 0
    return {
        "current_user": session.get("name"),
        "current_role": session.get("role"),
        "current_user_id": session.get("user_id"),
        "csrf_token": get_csrf_token,
        "categories": CATEGORIES,
        "unread_notifications": unread,
        "hardware_mode": "HARDWARE_CONFIGURED" if os.getenv("HARDWARE_MODE", "simulation") == "real" else "SIMULATION",
        "integrations": integration_status_summary(),
    }


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            flash("Please log in from the Home page to continue.", "warning")
            return redirect(url_for("index"))
        return fn(*args, **kwargs)

    return wrapper


def role_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if session.get("role") not in roles:
                flash("You do not have permission to access that page.", "error")
                return redirect(url_for("index"))
            return fn(*args, **kwargs)

        return wrapper

    return deco


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, title="Page Not Found", message="The page you requested does not exist."), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template("error.html", code=403, title="Access Denied", message="You do not have permission to view this resource."), 403


@app.errorhandler(413)
def too_large(e):
    flash("Uploaded image exceeds the 4 MB size limit.", "error")
    return redirect(request.referrer or url_for("admin"))


@app.errorhandler(500)
def server_error(e):
    return render_template("error.html", code=500, title="Server Error", message="Something went wrong on the server. Please try again."), 500


# ---------------------------------------------------------------------------
# Helper queries
# ---------------------------------------------------------------------------
def _counters_with_load(db, apply_cycle=True):
    rows = db.execute(
        """
        SELECT c.*,
               COALESCE((SELECT COUNT(*) FROM orders o WHERE o.counter_id=c.id AND o.status IN ('Placed','Preparing')), 0) AS active_orders,
               COALESCE((SELECT COUNT(*) FROM foods f WHERE f.counter_id=c.id AND f.active=1 AND f.stock>0), 0) AS available_foods_count,
               COALESCE((SELECT COUNT(*) FROM foods f WHERE f.counter_id=c.id AND f.active=1), 0) AS total_foods_count
        FROM counters c
        WHERE c.active=1
        ORDER BY c.id
        """
    ).fetchall()
    raw_counters = [dict(r) for r in rows]
    if apply_cycle:
        raw_counters = apply_ten_minute_ai_cycle(raw_counters)

    counter_images = {
        1: "/static/images/counters/counter_tiffin.jpg",
        2: "/static/images/counters/counter_snacks.jpg",
        3: "/static/images/counters/counter_lunch.jpg",
    }
    counters = []
    min_wait = 999.0
    for c in raw_counters:
        q = max(0, int(c.get("queue_length", 0) or 0))
        mins = max(0.5, float(c.get("avg_service_minutes", 2.0) or 2.0))
        c["wait_minutes"] = round(q * mins, 1)
        if q <= 5:
            c["queue_status"] = "Short"
        elif q <= 15:
            c["queue_status"] = "Medium"
        else:
            c["queue_status"] = "Long"
        avail_cnt = int(c.get("available_foods_count", 0) or 0)
        tot_cnt = int(c.get("total_foods_count", 0) or 0)
        c["food_available"] = avail_cnt > 0
        c["food_status"] = f"Available ({avail_cnt}/{tot_cnt} items)" if avail_cnt > 0 else "Out of Stock"
        c["image"] = counter_images.get(c["id"], "/static/images/counters/counter_tiffin.jpg")
        # Speed & queue efficiency rating (0-100%) for gauge meter visualization
        speed = max(20, min(99, int(round(100 - (c["wait_minutes"] * 3.2) - (q * 1.5)))))
        c["speed_score"] = speed
        if c["food_available"] and c["wait_minutes"] < min_wait:
            min_wait = c["wait_minutes"]
        counters.append(c)

    for c in counters:
        c["is_fastest"] = (c["food_available"] and c["wait_minutes"] == min_wait)
    return counters


def _order_items_map(db, order_ids):
    if not order_ids:
        return {}
    placeholders = ",".join("?" for _ in order_ids)
    rows = db.execute(
        f"""
        SELECT oi.order_id, oi.food_id, oi.quantity, oi.unit_price,
               f.name AS food_name, f.prep_minutes, f.image,
               f.counter_id, c.name AS counter_name
        FROM order_items oi
        JOIN foods f ON f.id = oi.food_id
        LEFT JOIN counters c ON c.id = f.counter_id
        WHERE oi.order_id IN ({placeholders})
        ORDER BY oi.id
        """,
        order_ids,
    ).fetchall()
    mapping = {}
    for r in rows:
        mapping.setdefault(r["order_id"], []).append(dict(r))
    return mapping


# ---------------------------------------------------------------------------
# Public & Auth Routes
# ---------------------------------------------------------------------------
@app.route("/index")
@app.route("/home")
@app.route("/")
def index():
    db = get_db()
    foods = db.execute("SELECT * FROM foods WHERE active=1 ORDER BY is_special DESC, category, name").fetchall()
    specials = [f for f in foods if f["is_special"]]
    counters = _counters_with_load(db)
    rec = recommend_counter(counters, food_available=True)
    rec.update(get_cycle_meta())
    reviews = db.execute(
        """
        SELECT fb.rating, fb.comment, fb.created_at, u.name AS student_name, f.name AS food_name
        FROM feedback fb
        JOIN users u ON u.id = fb.user_id
        LEFT JOIN foods f ON f.id = fb.food_id
        ORDER BY fb.id DESC LIMIT 6
        """
    ).fetchall()
    recent_orders = []
    if session.get("user_id"):
        recent_orders = db.execute(
            """
            SELECT o.*, c.name AS counter_name
            FROM orders o
            LEFT JOIN counters c ON c.id = o.counter_id
            WHERE o.user_id=?
            ORDER BY o.id DESC LIMIT 4
            """,
            (session["user_id"],),
        ).fetchall()
    stats = {
        "menu_count": len(foods),
        "lockers_free": db.execute("SELECT COUNT(*) FROM lockers WHERE status='available'").fetchone()[0],
        "avg_wait": rec["wait_minutes"] if rec["wait_minutes"] is not None else 0,
        "orders_served": db.execute("SELECT COUNT(*) FROM orders WHERE status='Collected'").fetchone()[0],
    }
    return render_template(
        "index.html",
        foods=foods,
        specials=specials,
        rec=rec,
        counters=counters,
        reviews=reviews,
        stats=stats,
        recent_orders=recent_orders,
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        usn = request.form.get("usn", "").strip().upper()
        if not usn:
            usn = f"1MS24CS{secrets.randbelow(900)+100}"
        department = request.form.get("department", "Computer Science").strip() or "Computer Science"
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", password)
        if not name or not email or "@" not in email:
            flash("Enter your full name and a valid email address.", "error")
        elif not phone:
            flash("Please enter your mobile phone number for order alerts.", "error")
        elif len(password) < 8:
            flash("Password must be at least 8 characters long.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        else:
            db = get_db()
            try:
                cur = db.execute(
                    "INSERT INTO users(name, email, phone, usn, password_hash, role, department, created_at) VALUES(?,?,?,?,?,?,?,?)",
                    (name, email, phone, usn, generate_password_hash(password), "student", department, datetime.now().isoformat(timespec="seconds")),
                )
                log_notification(db, cur.lastrowid, "in_app", f"Welcome {name} ({usn})! Your Smart Canteen AI account is ready.", "delivered_in_app", "welcome")
                db.commit()
                flash("Registration successful! Please log in with your credentials.", "success")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.", "error")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        identifier = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        db = get_db()
        clean_phone = identifier.replace(" ", "").replace("-", "")
        user = db.execute(
            """
            SELECT * FROM users 
            WHERE LOWER(email)=LOWER(?) 
               OR phone=? 
               OR phone=? 
               OR (length(?) >= 10 AND phone LIKE ?)
            """,
            (
                identifier,
                identifier,
                "+91" + clean_phone if not clean_phone.startswith("+") else clean_phone,
                clean_phone,
                f"%{clean_phone[-10:]}",
            ),
        ).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(
                user_id=user["id"],
                name=user["name"],
                role=user["role"],
                usn=user["usn"] if "usn" in user.keys() else "",
                csrf_token=secrets.token_hex(24),
            )
            flash(f"Welcome back, {user['name']}!", "success")
            if user["role"] == "kitchen":
                return redirect(url_for("kitchen"))
            if user["role"] == "admin":
                return redirect(url_for("admin"))
            target_counter = request.args.get("counter") or request.form.get("counter")
            next_url = request.args.get("next") or request.form.get("next")
            if target_counter:
                return redirect(url_for("dashboard", counter=target_counter))
            if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect(url_for("dashboard"))
        flash("Incorrect email, mobile number or password.", "error")
    return render_template("login.html")


def _can_reset(user):
    """Only self-registered students: demo and staff accounts have no private phone."""
    return bool(
        user and user["role"] == "student" and user["phone"]
        and not user["email"].endswith("@canteen.local")
    )


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip().lower()
        db = get_db()
        user = None

        if phone:
            clean_phone = phone.replace(" ", "").replace("-", "")
            user = db.execute(
                """
                SELECT * FROM users 
                WHERE phone=? 
                   OR phone=? 
                   OR (length(?) >= 10 AND phone LIKE ?)
                """,
                (phone, "+91" + clean_phone if not clean_phone.startswith("+") else clean_phone, clean_phone, f"%{clean_phone[-10:]}"),
            ).fetchone()

        if not user and email:
            user = db.execute("SELECT * FROM users WHERE LOWER(email)=LOWER(?)", (email,)).fetchone()

        if _can_reset(user):
            now = datetime.now()
            hour_ago = (now - timedelta(hours=1)).isoformat(timespec="seconds")
            minute_ago = (now - timedelta(minutes=1)).isoformat(timespec="seconds")

            def sent_since(since, where="", args=()):
                query = "SELECT COUNT(*) FROM password_resets WHERE created_at>?" + where
                return db.execute(query, (since, *args)).fetchone()[0]

            # Limit SMS so nobody can spam a student or drain the sender's plan.
            mine = (" AND user_id=?", (user["id"],))
            if not sent_since(minute_ago, *mine) and sent_since(hour_ago, *mine) < 3 and sent_since(hour_ago) < 20:
                code = f"{secrets.randbelow(1000000):06d}"
                db.execute(
                    "INSERT INTO password_resets(user_id, code_hash, expires_at, attempts, used, created_at) VALUES(?,?,?,0,0,?)",
                    (user["id"], generate_password_hash(code),
                     (now + timedelta(minutes=10)).isoformat(timespec="seconds"), now.isoformat(timespec="seconds")),
                )
                db.commit()
                # The code goes by SMS only; it is never stored or shown in the app.
                result = send_textbee_sms(user["phone"], f"Smart Canteen password reset code: {code}. Valid for 10 minutes.")
                app.logger.warning("Password reset SMS status: %s %s", result.get("status"), result.get("code", ""))
        # Same reply for every request, so accounts cannot be discovered.
        flash("If that student account exists, a 6-digit code has been sent to the mobile number.", "success")
        target_phone = phone or (user["phone"] if user else "")
        target_email = email or (user["email"] if user else "")
        return redirect(url_for("reset_password", phone=target_phone, email=target_email))
    return render_template("forgot_password.html")


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    phone = (request.values.get("phone") or request.form.get("phone") or "").strip()
    email = (request.values.get("email") or request.form.get("email") or "").strip().lower()
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        password = request.form.get("password", "")
        if len(password) < 8:
            flash("New password must be at least 8 characters.", "error")
        elif password != request.form.get("confirm_password", ""):
            flash("Passwords do not match.", "error")
        else:
            db = get_db()
            user = None
            if phone:
                clean_phone = phone.replace(" ", "").replace("-", "")
                user = db.execute(
                    """
                    SELECT * FROM users 
                    WHERE phone=? 
                       OR phone=? 
                       OR (length(?) >= 10 AND phone LIKE ?)
                    """,
                    (phone, "+91" + clean_phone if not clean_phone.startswith("+") else clean_phone, clean_phone, f"%{clean_phone[-10:]}"),
                ).fetchone()

            if not user and email:
                user = db.execute("SELECT * FROM users WHERE LOWER(email)=LOWER(?)", (email,)).fetchone()

            row = None
            if _can_reset(user):
                row = db.execute(
                    "SELECT * FROM password_resets WHERE user_id=? ORDER BY id DESC LIMIT 1", (user["id"],)
                ).fetchone()
            if row and not row["used"] and row["attempts"] < 5 and row["expires_at"] > datetime.now().isoformat(timespec="seconds"):
                db.execute("UPDATE password_resets SET attempts=attempts+1 WHERE id=?", (row["id"],))
                if check_password_hash(row["code_hash"], code):
                    db.execute("UPDATE password_resets SET used=1 WHERE id=?", (row["id"],))
                    db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(password), user["id"]))
                    db.commit()
                    flash("Password changed successfully. Please log in with your new password.", "success")
                    return redirect(url_for("login"))
                db.commit()
            flash("Wrong or expired code. Request a new one if needed.", "error")
    return render_template("reset_password.html", phone=phone, email=email)


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out safely.", "success")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Student Dashboard, Ordering, Favorites, Feedback & Profile
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    if session["role"] == "admin":
        return redirect(url_for("admin"))
    if session["role"] == "kitchen":
        return redirect(url_for("kitchen"))
    db = get_db()
    uid = session["user_id"]
    orders = db.execute(
        """
        SELECT o.*, c.name AS counter_name
        FROM orders o
        LEFT JOIN counters c ON c.id = o.counter_id
        WHERE o.user_id=?
        ORDER BY o.id DESC
        """,
        (uid,),
    ).fetchall()
    items_map = _order_items_map(db, [o["id"] for o in orders])
    foods = db.execute("SELECT * FROM foods WHERE active=1 ORDER BY is_special DESC, category, name").fetchall()
    fav_ids = {r[0] for r in db.execute("SELECT food_id FROM favorites WHERE user_id=?", (uid,)).fetchall()}
    user = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    counters = _counters_with_load(db)
    rec = recommend_counter(counters, food_available=True, student_preference=user["preferred_counter_id"])
    rec.update(get_cycle_meta())
    notifications = db.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 12",
        (uid,),
    ).fetchall()
    coupons = db.execute("SELECT * FROM coupons WHERE active=1 ORDER BY discount_percent DESC").fetchall()
    reviewed_orders = {r[0] for r in db.execute("SELECT order_id FROM feedback WHERE user_id=? AND order_id IS NOT NULL", (uid,)).fetchall()}
    lockers = get_lockers(db)
    complaints = db.execute(
        "SELECT * FROM complaints WHERE user_id=? ORDER BY id DESC LIMIT 5", (uid,)
    ).fetchall()
    return render_template(
        "student.html",
        complaints=complaints,
        orders=orders,
        items_map=items_map,
        foods=foods,
        fav_ids=fav_ids,
        rec=rec,
        counters=counters,
        notifications=notifications,
        coupons=coupons,
        reviewed_orders=reviewed_orders,
        lockers=lockers,
        user=user,
    )


@app.route("/order", methods=["POST"])
@login_required
def place_order():
    db = get_db()
    ids = request.form.getlist("food_id")
    quantities = request.form.getlist("quantity")
    payment = request.form.get("payment_method", "cash").lower()
    if payment not in ("cash", "upi", "qr"):
        payment = "cash"
    coupon = request.form.get("coupon", "").strip().upper()
    notes = request.form.get("notes", "").strip()[:200]
    preferred_counter = request.form.get("preferred_counter_id") or None

    # Deduplicate cart quantities per food_id to prevent over-ordering stock
    requested = {}
    for fid_raw, q_raw in zip(ids, quantities):
        try:
            fid = int(fid_raw)
            q = int(q_raw)
        except ValueError:
            continue
        if q > 0:
            requested[fid] = requested.get(fid, 0) + q

    cart = []
    stock_errors = []
    for fid, q in requested.items():
        food = db.execute("SELECT * FROM foods WHERE id=? AND active=1", (fid,)).fetchone()
        if not food:
            continue
        if q > food["stock"]:
            stock_errors.append(f"{food['name']} (only {food['stock']} left)")
        else:
            cart.append((food, q))

    if stock_errors:
        flash("Insufficient stock for: " + ", ".join(stock_errors), "error")
        return redirect(url_for("dashboard"))
    if not cart:
        flash("Your cart is empty. Select at least one food item to order.", "error")
        return redirect(url_for("dashboard"))

    subtotal = sum(f["price"] * q for f, q in cart)
    discount_amount = 0.0
    applied_coupon = None
    if coupon:
        c = db.execute("SELECT * FROM coupons WHERE code=? AND active=1", (coupon,)).fetchone()
        if c:
            discount_amount = round(subtotal * (c["discount_percent"] / 100.0), 2)
            applied_coupon = coupon
        else:
            flash(f"Coupon '{coupon}' is not valid; regular price applied.", "warning")

    total = round(max(0.0, subtotal - discount_amount), 2)
    counters = _counters_with_load(db)
    user = db.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    pref = preferred_counter or (user["preferred_counter_id"] if user else None)
    rec = recommend_counter(counters, food_available=True, student_preference=pref)
    counter_id = rec["counter_id"]
    counter_name = rec["counter_name"] or f"Counter {counter_id}"

    pay_status = "cash_due" if payment == "cash" else "demo_pending"
    now_iso = datetime.now().isoformat(timespec="seconds")
    cur = db.execute(
        """
        INSERT INTO orders(user_id, counter_id, total, discount_amount, coupon_code, status, payment_method, payment_status, notes, created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        """,
        (session["user_id"], counter_id, total, discount_amount, applied_coupon, "Placed", payment, pay_status, notes, now_iso),
    )
    order_id = cur.lastrowid

    for food, q in cart:
        db.execute(
            "INSERT INTO order_items(order_id, food_id, quantity, unit_price) VALUES(?,?,?,?)",
            (order_id, food["id"], q, food["price"]),
        )
        db.execute("UPDATE foods SET stock=stock-? WHERE id=?", (q, food["id"]))
        db.execute(
            "INSERT INTO stock_transactions(food_id, change_amount, reason, created_at) VALUES(?,?,?,?)",
            (food["id"], -q, f"Order #{order_id}", now_iso),
        )

    db.execute(
        "INSERT INTO payments(order_id, user_id, amount, method, status, reference, created_at) VALUES(?,?,?,?,?,?,?)",
        (order_id, session["user_id"], total, payment, pay_status, f"SC-{order_id}-{uuid.uuid4().hex[:6].upper()}", now_iso),
    )

    if counter_id:
        db.execute("UPDATE counters SET queue_length=queue_length+1 WHERE id=?", (counter_id,))

    msg = (
        f"Order #{order_id} placed (₹{total:.2f}). "
        f"Recommended queue: {counter_name} (est. {rec['wait_minutes']} min wait). "
        f"Payment: {pay_status}."
    )
    notif_res = dispatch_external_notifications(db, session["user_id"], user["phone"], msg, "order_placed", channels=("sms",))
    db.commit()

    sms_note = ""
    if notif_res.get("sms", {}).get("status") == "sent_to_provider":
        sms_note = " SMS sent to provider."
    elif notif_res.get("sms", {}).get("status") == "not_configured":
        sms_note = " (SMS not configured — saved in-app.)"

    flash(f"Order #{order_id} placed! Join {counter_name} (~{rec['wait_minutes']} min wait).{sms_note}", "success")
    return redirect(url_for("dashboard"))


@app.route("/cancel/<int:order_id>", methods=["POST"])
@login_required
def cancel_order(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (order_id, session["user_id"])).fetchone()
    if not order or order["status"] != "Placed":
        flash("Only newly Placed orders can be cancelled.", "error")
    else:
        now_iso = datetime.now().isoformat(timespec="seconds")
        items = db.execute("SELECT * FROM order_items WHERE order_id=?", (order_id,)).fetchall()
        for it in items:
            db.execute("UPDATE foods SET stock=stock+? WHERE id=?", (it["quantity"], it["food_id"]))
            db.execute(
                "INSERT INTO stock_transactions(food_id, change_amount, reason, created_at) VALUES(?,?,?,?)",
                (it["food_id"], it["quantity"], f"Cancelled Order #{order_id}", now_iso),
            )
        db.execute("UPDATE orders SET status='Cancelled', payment_status='cancelled' WHERE id=?", (order_id,))
        db.execute("UPDATE payments SET status='cancelled', updated_at=? WHERE order_id=?", (now_iso, order_id))
        if order["counter_id"]:
            db.execute("UPDATE counters SET queue_length=MAX(0, queue_length-1) WHERE id=?", (order["counter_id"],))
        log_notification(db, session["user_id"], "in_app", f"Order #{order_id} was cancelled and stock restored.", "delivered_in_app", "order_cancelled")
        db.commit()
        flash(f"Order #{order_id} cancelled and stock restored.", "success")
    return redirect(url_for("dashboard"))


@app.route("/favorite/<int:food_id>", methods=["POST"])
@login_required
def toggle_favorite(food_id):
    db = get_db()
    uid = session["user_id"]
    existing = db.execute("SELECT id FROM favorites WHERE user_id=? AND food_id=?", (uid, food_id)).fetchone()
    if existing:
        db.execute("DELETE FROM favorites WHERE id=?", (existing["id"],))
        favorited = False
    else:
        db.execute("INSERT OR IGNORE INTO favorites(user_id, food_id) VALUES(?,?)", (uid, food_id))
        favorited = True
    db.commit()
    if request.is_json or request.headers.get("X-Requested-With") == "fetch":
        return jsonify({"ok": True, "favorited": favorited, "food_id": food_id})
    return redirect(url_for("dashboard"))


@app.route("/feedback", methods=["POST"])
@login_required
def submit_feedback():
    db = get_db()
    order_id = request.form.get("order_id")
    food_id = request.form.get("food_id")
    comment = request.form.get("comment", "").strip()[:350]
    try:
        rating = max(1, min(5, int(request.form.get("rating", 5))))
        order_id = int(order_id) if order_id else None
        food_id = int(food_id) if food_id else None
    except ValueError:
        flash("Invalid feedback details.", "error")
        return redirect(url_for("dashboard"))
    if order_id:
        own = db.execute("SELECT id FROM orders WHERE id=? AND user_id=?", (order_id, session["user_id"])).fetchone()
        if not own:
            flash("Order not found.", "error")
            return redirect(url_for("dashboard"))
    db.execute(
        "INSERT INTO feedback(user_id, order_id, food_id, rating, comment, created_at) VALUES(?,?,?,?,?,?)",
        (session["user_id"], order_id, food_id, rating, comment, datetime.now().isoformat(timespec="seconds")),
    )
    if food_id:
        avg_r = db.execute("SELECT AVG(rating) FROM feedback WHERE food_id=?", (food_id,)).fetchone()[0]
        if avg_r:
            db.execute("UPDATE foods SET rating=? WHERE id=?", (round(avg_r, 1), food_id))
    db.commit()
    flash("Thank you for your feedback and rating!", "success")
    return redirect(url_for("dashboard"))


@app.route("/api/my-orders")
@login_required
def api_my_orders():
    """Status of the logged-in student's orders; the dashboard polls this for live updates and voice alerts."""
    rows = get_db().execute("SELECT id, status, locker_id, pickup_code, pin_expires FROM orders WHERE user_id=?", (session["user_id"],)).fetchall()
    data = {}
    for r in rows:
        item = {"status": r["status"], "locker": r["locker_id"]}
        if r["status"] == "Ready":
            item["pickup_code"] = r["pickup_code"]
            item["pin_expires"] = r["pin_expires"]
        data[str(r["id"])] = item
    resp = jsonify(data)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/complaint", methods=["POST"])
@login_required
def submit_complaint():
    message = request.form.get("message", "").strip()[:500]
    if not message:
        flash("Please type your complaint or feedback.", "error")
        return redirect(url_for("dashboard"))
    db = get_db()
    db.execute(
        "INSERT INTO complaints(user_id, message, created_at) VALUES(?,?,?)",
        (session["user_id"], message, datetime.now().isoformat(timespec="seconds")),
    )
    db.commit()
    flash("Your message was sent to the admin.", "success")
    return redirect(url_for("dashboard"))


@app.route("/admin/complaint/<int:complaint_id>/reply", methods=["POST"])
@role_required("admin")
def admin_complaint_reply(complaint_id):
    reply = request.form.get("reply", "").strip()[:500]
    db = get_db()
    row = db.execute("SELECT user_id FROM complaints WHERE id=?", (complaint_id,)).fetchone()
    if not row or not reply:
        flash("Complaint not found or reply is empty.", "error")
        return redirect(url_for("admin"))
    now_iso = datetime.now().isoformat(timespec="seconds")
    db.execute("UPDATE complaints SET reply=?, replied_at=? WHERE id=?", (reply, now_iso, complaint_id))
    log_notification(db, row["user_id"], "in_app", f"Admin replied to your complaint: {reply}", "delivered_in_app", "complaint_reply")
    db.commit()
    flash("Reply sent.", "success")
    return redirect(url_for("admin"))


@app.route("/notifications/read", methods=["POST"])
@login_required
def mark_notifications_read():
    db = get_db()
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (session["user_id"],))
    db.commit()
    if request.is_json:
        return jsonify({"ok": True})
    return redirect(request.referrer or url_for("dashboard"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    db = get_db()
    uid = session["user_id"]
    if request.method == "POST":
        action = request.form.get("action", "profile")
        if action == "password":
            cur_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm = request.form.get("confirm_password", "")
            user = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if not check_password_hash(user["password_hash"], cur_pw):
                flash("Current password is incorrect.", "error")
            elif len(new_pw) < 8:
                flash("New password must be at least 8 characters.", "error")
            elif new_pw != confirm:
                flash("New passwords do not match.", "error")
            else:
                db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(new_pw), uid))
                log_audit(db, "password_change", f"User #{uid} changed password")
                db.commit()
                flash("Password updated securely.", "success")
        else:
            name = request.form.get("name", "").strip()
            usn = request.form.get("usn", "").strip().upper()
            phone = request.form.get("phone", "").strip()
            department = request.form.get("department", "").strip() or "Computer Science"
            pref = request.form.get("preferred_counter_id") or None
            if not name:
                flash("Name cannot be empty.", "error")
            else:
                pref_id = int(pref) if pref and pref.isdigit() else None
                db.execute(
                    "UPDATE users SET name=?, phone=?, usn=?, department=?, preferred_counter_id=? WHERE id=?",
                    (name, phone, usn, department, pref_id, uid),
                )
                session["name"] = name
                session["usn"] = usn
                db.commit()
                flash("Profile updated successfully.", "success")
        return redirect(url_for("profile"))
    user = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    counters = db.execute("SELECT * FROM counters WHERE active=1").fetchall()
    order_count = db.execute("SELECT COUNT(*) FROM orders WHERE user_id=?", (uid,)).fetchone()[0]
    fav_foods = db.execute(
        """
        SELECT f.* FROM favorites fav JOIN foods f ON f.id = fav.food_id
        WHERE fav.user_id=? AND f.active=1 ORDER BY f.name
        """,
        (uid,),
    ).fetchall()
    return render_template("profile.html", user=user, counters=counters, order_count=order_count, fav_foods=fav_foods)


# ---------------------------------------------------------------------------
# AI Utility-Based Queue Recommendation
# ---------------------------------------------------------------------------
@app.route("/recommend", methods=["GET", "POST"])
def recommend():
    db = get_db()
    counters = _counters_with_load(db)
    user = None
    if session.get("user_id"):
        user = db.execute("SELECT preferred_counter_id FROM users WHERE id=?", (session["user_id"],)).fetchone()
    pref = request.values.get("preferred_counter_id")
    if pref is None:
        pref = user["preferred_counter_id"] if user else None
    pref_cat = request.values.get("preferred_category") or None
    food_avail = request.values.get("food_available", "1") != "0"

    weights = dict(DEFAULT_WEIGHTS)
    for k in DEFAULT_WEIGHTS:
        raw = request.values.get(f"w_{k}")
        if raw is not None:
            try:
                weights[k] = float(raw)
            except ValueError:
                pass

    result = recommend_counter(
        counters,
        food_available=food_avail,
        student_preference=pref if pref not in ("", "none", None) else None,
        weights=weights,
        preferred_category=pref_cat,
    )
    result.update(get_cycle_meta())
    return render_template(
        "recommend.html",
        counters=counters,
        result=result,
        default_weights=DEFAULT_WEIGHTS,
        selected_pref=str(pref or ""),
        selected_category=pref_cat or "",
        food_avail=food_avail,
    )


@app.route("/api/recommend")
def api_recommend():
    counters = _counters_with_load(get_db())
    pref = request.args.get("preferred_counter_id") or None
    food_avail = request.args.get("food_available", "1") != "0"
    weights = {}
    for k in DEFAULT_WEIGHTS:
        if request.args.get(f"w_{k}") is not None:
            weights[k] = request.args.get(f"w_{k}")
    result = recommend_counter(counters, food_available=food_avail, student_preference=pref, weights=weights or None)
    result.update(get_cycle_meta())
    return jsonify(result)


# ---------------------------------------------------------------------------
# Payment Verification (Optional Razorpay Hook — Never Fakes Payment)
# ---------------------------------------------------------------------------
@app.route("/payment/verify", methods=["POST"])
@login_required
def payment_verify():
    data = request.get_json(silent=True) or request.form
    order_id = data.get("order_id")
    rp_order = data.get("razorpay_order_id")
    rp_payment = data.get("razorpay_payment_id")
    rp_sig = data.get("razorpay_signature")
    ok, status = verify_razorpay_signature(rp_order, rp_payment, rp_sig)
    if not ok:
        return jsonify({
            "verified": False,
            "status": status,
            "message": "Payment not verified. Demo payments cannot be marked paid without verified Razorpay credentials and signature.",
        }), 400
    db = get_db()
    now_iso = datetime.now().isoformat(timespec="seconds")
    db.execute("UPDATE orders SET payment_status='paid_verified' WHERE id=? AND user_id=?", (order_id, session["user_id"]))
    db.execute("UPDATE payments SET status='paid_verified', reference=?, updated_at=? WHERE order_id=?", (rp_payment, now_iso, order_id))
    db.commit()
    return jsonify({"verified": True, "status": "paid_verified"})


# ---------------------------------------------------------------------------
# Admin Dashboard & Full Record Management
# ---------------------------------------------------------------------------
@app.route("/admin")
@role_required("admin")
def admin():
    db = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    stats = {
        "students": db.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0],
        "orders": db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
        "sales": db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Cancelled'").fetchone()[0],
        "today_revenue": db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Cancelled' AND substr(created_at,1,10)=?", (today,)).fetchone()[0],
        "pending": db.execute("SELECT COUNT(*) FROM orders WHERE status IN ('Placed','Preparing')").fetchone()[0],
        "ready": db.execute("SELECT COUNT(*) FROM orders WHERE status='Ready'").fetchone()[0],
        "completed": db.execute("SELECT COUNT(*) FROM orders WHERE status='Collected'").fetchone()[0],
        "available_foods": db.execute("SELECT COUNT(*) FROM foods WHERE active=1 AND stock>0").fetchone()[0],
        "total_foods": db.execute("SELECT COUNT(*) FROM foods WHERE active=1").fetchone()[0],
    }
    orders = db.execute(
        """
        SELECT o.*, u.name AS student, u.email AS student_email, c.name AS counter
        FROM orders o
        JOIN users u ON u.id = o.user_id
        LEFT JOIN counters c ON c.id = o.counter_id
        ORDER BY o.id DESC LIMIT 40
        """
    ).fetchall()
    foods = db.execute("SELECT * FROM foods WHERE active=1 ORDER BY category, name").fetchall()
    counters = db.execute("SELECT * FROM counters ORDER BY id").fetchall()
    students = db.execute(
        """
        SELECT u.*, (SELECT COUNT(*) FROM orders o WHERE o.user_id=u.id) AS order_count
        FROM users u ORDER BY u.id
        """
    ).fetchall()
    payments = db.execute(
        """
        SELECT p.*, u.name AS student_name, o.status AS order_status
        FROM payments p
        JOIN users u ON u.id = p.user_id
        LEFT JOIN orders o ON o.id = p.order_id
        ORDER BY p.id DESC LIMIT 30
        """
    ).fetchall()
    notifications = db.execute(
        """
        SELECT n.*, u.name AS user_name
        FROM notifications n LEFT JOIN users u ON u.id = n.user_id
        ORDER BY n.id DESC LIMIT 30
        """
    ).fetchall()
    coupons = db.execute("SELECT * FROM coupons ORDER BY code").fetchall()
    locker_events = db.execute("SELECT * FROM locker_events ORDER BY id DESC LIMIT 15").fetchall()
    audit_logs = db.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 15").fetchall()
    complaints = db.execute(
        "SELECT c.*, u.name AS student FROM complaints c JOIN users u ON u.id = c.user_id ORDER BY c.id DESC LIMIT 50"
    ).fetchall()

    # Chart payloads for admin dashboard
    daily_rows = db.execute(
        """
        SELECT substr(created_at,1,10) AS day, COUNT(*) AS orders, COALESCE(SUM(total),0) AS revenue
        FROM orders WHERE status!='Cancelled'
        GROUP BY day ORDER BY day DESC LIMIT 7
        """
    ).fetchall()
    daily_rows = list(reversed(daily_rows))
    status_rows = db.execute("SELECT status, COUNT(*) AS n FROM orders GROUP BY status").fetchall()
    lockers_list = get_lockers(db)

    # Group all active foods by counter with available vs sold-out counts
    counter_food_stats = []
    for c in counters:
        c_foods = [dict(f) for f in foods if (f["counter_id"] or 1) == c["id"]]
        avail = sum(1 for f in c_foods if int(f.get("stock") or 0) > 0)
        sold_out = len(c_foods) - avail
        tot = len(c_foods)
        counter_food_stats.append({
            "id": c["id"],
            "name": c["name"],
            "specialty": c["specialty"] or "Fresh Food",
            "total": tot,
            "available": avail,
            "sold_out": sold_out,
            "pct_available": round((avail / tot) * 100) if tot else 0,
            "foods": c_foods,
        })

    locker_counts = {
        "available": sum(1 for l in lockers_list if l["status"] == "available"),
        "occupied": sum(1 for l in lockers_list if l["status"] == "occupied"),
        "maintenance": sum(1 for l in lockers_list if l["status"] not in ("available", "occupied")),
    }

    return render_template(
        "admin.html",
        stats=stats,
        orders=orders,
        foods=foods,
        counters=counters,
        counter_food_stats=counter_food_stats,
        lockers=lockers_list,
        locker_counts=locker_counts,
        students=students,
        payments=payments,
        notifications=notifications,
        coupons=coupons,
        locker_events=locker_events,
        audit_logs=audit_logs,
        complaints=complaints,
        daily_chart={"labels": [r["day"] for r in daily_rows], "orders": [r["orders"] for r in daily_rows], "revenue": [round(r["revenue"], 2) for r in daily_rows]},
        status_chart={"labels": [r["status"] for r in status_rows], "values": [r["n"] for r in status_rows]},
    )


@app.route("/admin/food", methods=["POST"])
@role_required("admin")
def admin_food():
    db = get_db()
    name = request.form.get("name", "").strip()
    try:
        price = float(request.form.get("price", 0))
        stock = int(request.form.get("stock", 0))
        prep = max(1, int(request.form.get("prep", 5)))
        calories = max(0, int(request.form.get("calories", 280) or 280))
    except ValueError:
        flash("Price, stock, preparation time and calories must be numbers.", "error")
        return redirect(url_for("admin"))

    uploaded = save_uploaded_image(request.files.get("image_file"))
    if uploaded is False:
        flash("Unsupported image format. Upload PNG, JPG, JPEG, WEBP, or GIF.", "error")
        return redirect(url_for("admin"))
    image_url = uploaded or request.form.get("image", "").strip() or "/static/images/foods/veg_meals.jpg"
    category = request.form.get("category", "Snacks").strip() or "Snacks"
    is_special = 1 if request.form.get("is_special") in ("1", "on", "true") else 0
    is_veg = 1 if request.form.get("is_veg", "1") in ("1", "on", "true") else 0
    try:
        counter_id = int(request.form.get("counter_id", 1) or 1)
    except ValueError:
        counter_id = 1

    if name and price >= 0 and stock >= 0:
        cur = db.execute(
            """
            INSERT INTO foods(name, category, description, price, stock, image, prep_minutes, is_special, is_veg, calories, rating, counter_id)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (name, category, request.form.get("description", "").strip(), price, stock, image_url, prep, is_special, is_veg, calories, 4.5, counter_id),
        )
        db.execute(
            "INSERT INTO stock_transactions(food_id, change_amount, reason, created_at) VALUES(?,?,?,?)",
            (cur.lastrowid, stock, "Initial stock (admin)", datetime.now().isoformat(timespec="seconds")),
        )
        log_audit(db, "food_added", f"Added food item '{name}' (₹{price:.2f}, stock {stock}, Counter {counter_id})")
        db.commit()
        flash(f"Food item '{name}' added successfully.", "success")
    else:
        flash("Enter a valid food name, non-negative price and stock.", "error")
    return redirect(url_for("admin"))


@app.route("/admin/food/<int:food_id>/edit", methods=["POST"])
@role_required("admin")
def admin_food_edit(food_id):
    db = get_db()
    food = db.execute("SELECT * FROM foods WHERE id=?", (food_id,)).fetchone()
    if not food:
        flash("Food item not found.", "error")
        return redirect(url_for("admin"))
    name = request.form.get("name", food["name"]).strip()
    try:
        price = float(request.form.get("price", food["price"]))
        stock = max(0, int(request.form.get("stock", food["stock"])))
        prep = max(1, int(request.form.get("prep", food["prep_minutes"])))
        counter_id = int(request.form.get("counter_id", food["counter_id"] or 1) or 1)
    except ValueError:
        flash("Price, stock, prep time and counter must be valid numbers.", "error")
        return redirect(url_for("admin"))

    uploaded = save_uploaded_image(request.files.get("image_file"))
    if uploaded is False:
        flash("Unsupported image format.", "error")
        return redirect(url_for("admin"))
    image_url = uploaded or request.form.get("image", "").strip() or food["image"]
    category = request.form.get("category", food["category"]).strip() or food["category"]
    desc = request.form.get("description", food["description"] or "").strip()
    is_special = 1 if request.form.get("is_special") in ("1", "on", "true") else 0

    diff = stock - food["stock"]
    db.execute(
        """
        UPDATE foods SET name=?, category=?, description=?, price=?, stock=?, image=?, prep_minutes=?, is_special=?, counter_id=?
        WHERE id=?
        """,
        (name, category, desc, price, stock, image_url, prep, is_special, counter_id, food_id),
    )
    if diff != 0:
        db.execute(
            "INSERT INTO stock_transactions(food_id, change_amount, reason, created_at) VALUES(?,?,?,?)",
            (food_id, diff, "Admin edit", datetime.now().isoformat(timespec="seconds")),
        )
    log_audit(db, "food_edited", f"Edited food #{food_id} ({name})")
    db.commit()
    flash(f"Updated '{name}'.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/food/<int:food_id>/delete", methods=["POST"])
@role_required("admin")
def admin_food_delete(food_id):
    db = get_db()
    food = db.execute("SELECT name FROM foods WHERE id=?", (food_id,)).fetchone()
    if food:
        db.execute("UPDATE foods SET active=0, stock=0 WHERE id=?", (food_id,))
        log_audit(db, "food_deleted", f"Archived food #{food_id} ({food['name']})")
        db.commit()
        flash(f"Removed '{food['name']}' from the active menu.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/counter", methods=["POST"])
@role_required("admin")
def admin_counter():
    db = get_db()
    try:
        cid = int(request.form["counter_id"])
        q = max(0, int(request.form.get("queue_length", 0)))
        mins = max(0.5, float(request.form.get("avg_service_minutes", 2)))
        cap = max(5, int(request.form.get("max_capacity", 20)))
    except (ValueError, KeyError):
        flash("Enter valid queue values.", "error")
        return redirect(url_for("admin"))
    specialty = request.form.get("specialty", "All").strip() or "All"
    active = 1 if request.form.get("active", "1") in ("1", "on", "true") else 0
    db.execute(
        "UPDATE counters SET queue_length=?, avg_service_minutes=?, max_capacity=?, specialty=?, active=? WHERE id=?",
        (q, mins, cap, specialty, active, cid),
    )
    log_audit(db, "counter_updated", f"Counter #{cid}: q={q}, service={mins}m")
    db.commit()
    flash("Counter updated.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/counter/add", methods=["POST"])
@role_required("admin")
def admin_counter_add():
    db = get_db()
    name = request.form.get("name", "").strip()
    specialty = request.form.get("specialty", "All").strip() or "All"
    try:
        mins = max(0.5, float(request.form.get("avg_service_minutes", 2.0)))
        cap = max(5, int(request.form.get("max_capacity", 20)))
    except ValueError:
        flash("Invalid counter parameters.", "error")
        return redirect(url_for("admin"))
    if name:
        db.execute(
            "INSERT INTO counters(name, specialty, queue_length, avg_service_minutes, max_capacity, active) VALUES(?,?,?,?,?,1)",
            (name, specialty, 0, mins, cap),
        )
        log_audit(db, "counter_added", f"Added counter '{name}'")
        db.commit()
        flash(f"Added counter '{name}'.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/locker/<int:locker_id>/status", methods=["POST"])
@role_required("admin")
def admin_locker_status(locker_id):
    db = get_db()
    new_status = request.form.get("status", "available")
    ok, msg = release_locker_admin(db, locker_id, new_status)
    if ok:
        log_audit(db, "locker_admin", msg)
        db.commit()
        flash(msg, "success")
    else:
        flash(msg, "error")
    return redirect(url_for("admin"))


@app.route("/admin/order/<int:order_id>/reset-pin", methods=["POST"])
@role_required("admin")
def admin_reset_pin(order_id):
    db = get_db()
    pin, err = reset_order_pin(db, order_id)
    if err:
        flash(err, "error")
    else:
        log_audit(db, "pin_reset", f"Regenerated collection PIN for Order #{order_id}")
        db.commit()
        flash(f"New simulation PIN for Order #{order_id}: {pin} (valid for 4 hours).", "success")
    return redirect(url_for("admin"))


@app.route("/admin/order/<int:order_id>/payment", methods=["POST"])
@role_required("admin")
def admin_mark_payment(order_id):
    db = get_db()
    new_status = request.form.get("payment_status", "")
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        flash("Order not found.", "error")
    elif new_status not in ("cash_paid_admin", "cash_due", "demo_pending"):
        flash("Unsupported manual payment status. Online UPI/QR payments require gateway verification.", "error")
    elif new_status == "cash_paid_admin" and order["payment_method"] != "cash":
        flash("Only Cash orders can be manually marked paid by admin. Online UPI/QR requires verified gateway callback.", "error")
    else:
        now_iso = datetime.now().isoformat(timespec="seconds")
        db.execute("UPDATE orders SET payment_status=? WHERE id=?", (new_status, order_id))
        db.execute("UPDATE payments SET status=?, updated_at=? WHERE order_id=?", (new_status, now_iso, order_id))
        log_audit(db, "payment_status", f"Order #{order_id} payment -> {new_status}")
        db.commit()
        flash(f"Order #{order_id} payment status updated to {new_status}.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/student/<int:user_id>/role", methods=["POST"])
@role_required("admin")
def admin_user_role(user_id):
    db = get_db()
    new_role = request.form.get("role", "student")
    if new_role not in ("student", "kitchen", "admin"):
        flash("Invalid role.", "error")
    elif user_id == session["user_id"]:
        flash("You cannot change your own active admin role.", "warning")
    else:
        db.execute("UPDATE users SET role=? WHERE id=?", (new_role, user_id))
        log_audit(db, "role_change", f"User #{user_id} role -> {new_role}")
        db.commit()
        flash(f"User #{user_id} role updated to {new_role}.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/coupon", methods=["POST"])
@role_required("admin")
def admin_coupon():
    db = get_db()
    code = request.form.get("code", "").strip().upper()
    action = request.form.get("action", "add")
    if action == "toggle" and code:
        db.execute("UPDATE coupons SET active = CASE WHEN active=1 THEN 0 ELSE 1 END WHERE code=?", (code,))
        db.commit()
        flash(f"Coupon {code} toggled.", "success")
    else:
        try:
            pct = max(1, min(75, int(request.form.get("discount_percent", 10))))
        except ValueError:
            pct = 10
        if code:
            db.execute("INSERT OR REPLACE INTO coupons(code, discount_percent, active) VALUES(?,?,1)", (code, pct))
            db.commit()
            flash(f"Coupon {code} ({pct}% off) saved.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/notify", methods=["POST"])
@role_required("admin")
def admin_notify():
    db = get_db()
    try:
        user_id = int(request.form.get("user_id", 0))
    except ValueError:
        user_id = 0
    channel = request.form.get("channel", "in_app")
    message = request.form.get("message", "").strip()[:300]
    user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user or not message:
        flash("Select a valid recipient and enter a message.", "error")
        return redirect(url_for("admin"))
    if channel == "in_app":
        log_notification(db, user["id"], "in_app", message, "delivered_in_app", "admin_reminder")
        db.commit()
        flash(f"In-app notification sent to {user['name']}.", "success")
    else:
        res = dispatch_external_notifications(db, user["id"], user["phone"], message, "admin_reminder", channels=(channel,))
        db.commit()
        st = res.get(channel, {}).get("status", "unknown")
        if st == "sent_to_provider":
            flash(f"{channel.upper()} request accepted by provider (delivery not yet confirmed by handset).", "success")
        else:
            flash(f"{channel.upper()} status: {st} — logged honestly without faking delivery.", "warning")
    return redirect(url_for("admin"))


@app.route("/admin/backup")
@role_required("admin")
def admin_backup():
    if os.getenv("DATABASE_URL"):
        flash("Data is stored in Postgres. Use your database provider's backup tools.", "warning")
        return redirect(url_for("admin"))
    db_path = app.config["DATABASE_PATH"]
    if not os.path.exists(db_path):
        flash("Database file not found.", "error")
        return redirect(url_for("admin"))
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(tmp.name)
    src.backup(dst)
    dst.close()
    src.close()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(tmp.name, as_attachment=True, download_name=f"smart_canteen_backup_{ts}.db", mimetype="application/octet-stream")


# ---------------------------------------------------------------------------
# Kitchen Dashboard & Order Status Workflow
# ---------------------------------------------------------------------------
@app.route("/kitchen")
@role_required("admin", "kitchen")
def kitchen():
    db = get_db()
    status_filter = request.args.get("status", "active")
    if status_filter == "all":
        orders = db.execute(
            """
            SELECT o.*, u.name AS student, u.phone AS student_phone, u.usn AS student_usn, c.name AS counter_name
            FROM orders o JOIN users u ON u.id = o.user_id
            LEFT JOIN counters c ON c.id = o.counter_id
            ORDER BY o.id DESC LIMIT 50
            """
        ).fetchall()
    elif status_filter in ("Placed", "Preparing", "Ready", "Collected", "Expired"):
        orders = db.execute(
            """
            SELECT o.*, u.name AS student, u.phone AS student_phone, u.usn AS student_usn, c.name AS counter_name
            FROM orders o JOIN users u ON u.id = o.user_id
            LEFT JOIN counters c ON c.id = o.counter_id
            WHERE o.status=? ORDER BY o.id DESC
            """,
            (status_filter,),
        ).fetchall()
    else:
        orders = db.execute(
            """
            SELECT o.*, u.name AS student, u.phone AS student_phone, u.usn AS student_usn, c.name AS counter_name
            FROM orders o JOIN users u ON u.id = o.user_id
            LEFT JOIN counters c ON c.id = o.counter_id
            WHERE o.status IN ('Placed','Preparing','Ready') ORDER BY o.id
            """
        ).fetchall()
    items_map = _order_items_map(db, [o["id"] for o in orders])
    prep_map = {}
    for oid, its in items_map.items():
        prep_map[oid] = sum((it["prep_minutes"] or 5) * max(1, it["quantity"] // 2) for it in its)
    foods = db.execute("SELECT * FROM foods WHERE active=1 ORDER BY category, name").fetchall()
    lockers = get_lockers(db)
    available_lockers = [l for l in lockers if l["status"] == "available"]
    counts = {
        r["status"]: r["n"]
        for r in db.execute("SELECT status, COUNT(*) n FROM orders GROUP BY status").fetchall()
    }
    return render_template(
        "kitchen.html",
        orders=orders,
        items_map=items_map,
        prep_map=prep_map,
        foods=foods,
        lockers=lockers,
        available_lockers=available_lockers,
        counts=counts,
        status_filter=status_filter,
    )


@app.route("/kitchen/status/<int:order_id>", methods=["POST"])
@role_required("admin", "kitchen")
def kitchen_status(order_id):
    db = get_db()
    order = db.execute(
        "SELECT o.*, u.phone, u.name, u.usn FROM orders o JOIN users u ON u.id = o.user_id WHERE o.id=?",
        (order_id,),
    ).fetchone()
    if not order:
        flash("Order not found.", "error")
        return redirect(url_for("kitchen"))
    new = request.form.get("status")
    allowed = {"Placed": "Preparing", "Preparing": "Ready", "Ready": "Collected"}
    if allowed.get(order["status"]) != new:
        flash(f"Invalid transition: {order['status']} → {new}.", "error")
        return redirect(url_for("kitchen"))

    locker_id = None
    pin = None
    now_iso = datetime.now().isoformat(timespec="seconds")
    if new == "Ready":
        preferred_locker = request.form.get("locker_id")
        preferred_locker_id = None
        if preferred_locker and preferred_locker.isdigit():
            preferred_locker_id = int(preferred_locker)
        locker_id, pin = allocate_locker(db, order_id, preferred_locker_id=preferred_locker_id)
        if not locker_id:
            flash("All 6 smart lockers are occupied. Keep order in Preparing until a locker is released.", "error")
            return redirect(url_for("kitchen"))
        pin_hash = hashlib.sha256(pin.encode("utf-8")).hexdigest()
        pin_expires = (datetime.now() + timedelta(minutes=30)).isoformat(timespec="seconds")
        db.execute(
            "UPDATE orders SET status='Ready', locker_id=?, pin_hash=?, pickup_code=?, pin_expires=?, pin_attempts=0 WHERE id=?",
            (locker_id, pin_hash, pin, pin_expires, order_id),
        )
        if order["counter_id"]:
            db.execute("UPDATE counters SET queue_length=MAX(0, queue_length-1) WHERE id=?", (order["counter_id"],))
        msg = f"Your food is ready! Order #{order_id}, Locker {locker_id}, PIN: {pin}. Valid for 30 minutes (simulation)."
        dispatch_external_notifications(db, order["user_id"], order["phone"], msg, "order_ready", channels=("sms", "whatsapp", "voice"))
        db.commit()
        flash(f"Order #{order_id} marked Ready in Locker {locker_id}. Simulation PIN: {pin} (valid 30 minutes).", "success")
    elif new == "Preparing":
        db.execute("UPDATE orders SET status='Preparing' WHERE id=?", (order_id,))
        log_notification(db, order["user_id"], "in_app", f"Chef has started preparing Order #{order_id}!", "delivered_in_app", "order_preparing")
        db.commit()
        flash(f"Order #{order_id} moved to Preparing.", "success")
    elif new == "Collected":
        # Manual kitchen handover fallback
        db.execute("UPDATE orders SET status='Collected', pin_hash=NULL, pickup_code=NULL, collected_at=? WHERE id=?", (now_iso, order_id))
        if order["locker_id"]:
            db.execute("UPDATE lockers SET status='available', order_id=NULL, last_event='Manual release' WHERE id=?", (order["locker_id"],))
            db.execute(
                "INSERT INTO locker_events(locker_id, order_id, event, created_at) VALUES(?,?,?,?)",
                (order["locker_id"], order_id, "Collected via kitchen desk (simulation)", now_iso),
            )
        log_notification(db, order["user_id"], "in_app", f"Order #{order_id} marked Collected.", "delivered_in_app", "order_collected")
        db.commit()
        flash(f"Order #{order_id} marked Collected and locker released.", "success")
    return redirect(url_for("kitchen"))


@app.route("/kitchen/food/<int:food_id>/toggle", methods=["POST"])
@role_required("admin", "kitchen")
def kitchen_food_toggle(food_id):
    db = get_db()
    food = db.execute("SELECT * FROM foods WHERE id=?", (food_id,)).fetchone()
    if not food:
        flash("Food item not found.", "error")
    else:
        new_stock = 0 if food["stock"] > 0 else 25
        db.execute("UPDATE foods SET stock=? WHERE id=?", (new_stock, food_id))
        db.execute(
            "INSERT INTO stock_transactions(food_id, change_amount, reason, created_at) VALUES(?,?,?,?)",
            (food_id, new_stock - food["stock"], "Kitchen availability toggle", datetime.now().isoformat(timespec="seconds")),
        )
        db.commit()
        label = "available (25 stock)" if new_stock > 0 else "sold out (0 stock)"
        flash(f"{food['name']} marked {label}.", "success")
    return redirect(request.referrer or url_for("kitchen"))


# ---------------------------------------------------------------------------
# Smart Locker Collection (Kiosk / Student)
# ---------------------------------------------------------------------------
@app.route("/collect", methods=["GET", "POST"])
def collect():
    db = get_db()
    opened_locker = None
    if request.method == "POST":
        try:
            oid = int(request.form.get("order_id", ""))
            pin = request.form.get("pin", "")
        except ValueError:
            flash("Enter a valid numeric Order ID.", "error")
            return redirect(url_for("collect"))
        order_before = db.execute("SELECT locker_id FROM orders WHERE id=?", (oid,)).fetchone()
        ok, msg = verify_collection_pin(db, oid, pin)
        if ok:
            db.commit()
            opened_locker = order_before["locker_id"] if order_before else None
            flash(msg, "success")
            return render_template("collect.html", lockers=get_lockers(db), opened_locker=opened_locker)
        flash(msg, "error")
        return redirect(url_for("collect"))
    return render_template("collect.html", lockers=get_lockers(db), opened_locker=opened_locker)


# ---------------------------------------------------------------------------
# AI Chatbot & Live API
# ---------------------------------------------------------------------------
# AI order preparation helper. It only prepares a draft; it never creates an
# order. The actual order is created by /chat/confirm-order after user action.
# ---------------------------------------------------------------------------
def _extract_chat_order(message, foods):
    import re

    text = (message or "").casefold().strip()
    if not text:
        return None

    order_words = (
        "order", "buy", "i want", "i need", "get me", "give me",
        "i'd like", "i would like", "can i have", "could i have",
        "add to cart", "place an order", "please get", "please order",
    )
    has_order_intent = any(word in text for word in order_words)

    number_words = {
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    }

    # Aliases map student-friendly names to actual menu names in SQLite.
    aliases = {
        "masala dosa": ("dosa",),
        "filter coffee": ("coffee",),
        "masala chai": ("tea", "chai"),
        "crispy samosa plate": ("samosa", "samosa plate"),
        "idli vada combo": ("idli vada",),
        "veg meals thali": ("veg meals",),
        "paneer butter masala & naan": ("paneer butter masala",),
        "veg fried rice": ("fried rice",),
    }

    candidates = []
    for food in foods:
        canonical = str(food["name"]).strip().casefold()
        labels = set((canonical, *aliases.get(canonical, ())))
        for label in labels:
            if not label:
                continue
            pattern = re.compile(
                r"(?<![a-z0-9])" + re.escape(label) + r"(?![a-z0-9])"
            )
            for match in pattern.finditer(text):
                candidates.append({
                    "start": match.start(),
                    "end": match.end(),
                    "food": food,
                })

    # Resolve overlapping aliases by keeping the longest match at each span.
    candidates.sort(
        key=lambda item: (item["start"], -(item["end"] - item["start"]))
    )
    selected = []
    occupied = []
    for candidate in candidates:
        left, right = candidate["start"], candidate["end"]
        if any(left < old_right and right > old_left for old_left, old_right in occupied):
            continue
        selected.append(candidate)
        occupied.append((left, right))

    if not selected:
        return None

    quantity_pattern = re.compile(
        r"(?:^|\b)(\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
        r"\s*(?:x|×)?"
        r"(?:\s+(?:plates?|cups?|pieces?|servings?))?"
        r"\s*(?:of\s+)?$"
    )
    suffix_quantity_pattern = re.compile(
        r"^\s*(?:x|×)?\s*(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b"
    )

    combined = {}
    has_quantity = False
    for match in selected:
        food = match["food"]
        prefix = text[max(0, match["start"] - 80):match["start"]]
        quantity_match = quantity_pattern.search(prefix)
        quantity = 1

        if quantity_match:
            token = quantity_match.group(1)
            quantity = int(token) if token.isdigit() else number_words[token]
            has_quantity = True
        else:
            suffix = text[match["end"]:match["end"] + 16]
            suffix_match = suffix_quantity_pattern.search(suffix)
            if suffix_match:
                token = suffix_match.group(1)
                quantity = int(token) if token.isdigit() else number_words[token]
                has_quantity = True

        food_id = int(food["id"])
        if food_id not in combined:
            combined[food_id] = {
                "food_id": food_id,
                "name": str(food["name"]),
                "quantity": 0,
                "price": float(food["price"]),
                "stock": int(food["stock"]),
            }
        combined[food_id]["quantity"] += quantity

    # A menu question must not become an order just because it names food.
    if not has_order_intent and not has_quantity:
        return None

    items = []
    for item in combined.values():
        quantity = item["quantity"]
        if quantity < 1 or quantity > 50:
            return {"error": "Please order between 1 and 50 units per food item."}
        if quantity > item["stock"]:
            return {
                "error": f"Only {item['stock']} {item['name']} available."
            }
        item["line_total"] = round(item["price"] * quantity, 2)
        items.append(item)

    return {
        "items": items,
        "total": round(sum(item["line_total"] for item in items), 2),
    }


@app.route("/chat", methods=["POST"])
@login_required
def chat():
    db = get_db()
    data = request.get_json(silent=True) or {}
    question = str(data.get("message", "")).strip()

    # Include IDs so the browser can submit the exact database foods later.
    foods = [
        dict(row)
        for row in db.execute(
            """
            SELECT id, name, category, price, stock,
                   prep_minutes, rating, is_special
            FROM foods
            WHERE active=1
            """
        )
    ]

    draft = _extract_chat_order(question, foods)
    if draft and draft.get("error"):
        return jsonify({"answer": draft["error"]})
    if draft:
        return jsonify({
            "answer": (
                "Please review your order summary. Nothing has been ordered yet. "
                "Click Confirm Order only when the items and total are correct."
            ),
            "order_draft": draft,
        })

    counters = _counters_with_load(db)
    rec = recommend_counter(counters, food_available=True)
    orders = [
        dict(row)
        for row in db.execute(
            """
            SELECT id, status, total, payment_status, locker_id
            FROM orders
            WHERE user_id=?
            ORDER BY id DESC
            LIMIT 3
            """,
            (session["user_id"],),
        )
    ]

    result = gemini_answer(
        question,
        context={
            "foods": foods,
            "recommendation": rec,
            "orders": orders,
        },
    )
    return jsonify(result)


@app.route("/chat/confirm-order", methods=["POST"])
@login_required
def chat_confirm_order():
    db = get_db()
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])

    if not isinstance(items, list) or not items or len(items) > 20:
        return jsonify({"success": False, "error": "Please provide a valid order."}), 400

    requested = {}
    for item in items:
        if not isinstance(item, dict):
            return jsonify({"success": False, "error": "Invalid food item."}), 400
        try:
            food_id = int(item.get("food_id"))
            quantity = int(item.get("quantity"))
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "Invalid food ID or quantity."}), 400
        if food_id <= 0 or quantity <= 0:
            return jsonify({"success": False, "error": "Invalid food ID or quantity."}), 400
        requested[food_id] = requested.get(food_id, 0) + quantity
        if requested[food_id] > 50:
            return jsonify({"success": False, "error": "Maximum 50 units per food item."}), 400

    try:
        # Recheck current stock while holding a SQLite write transaction.
        db.execute("BEGIN IMMEDIATE")
        cart = []
        for food_id, quantity in requested.items():
            food = db.execute(
                "SELECT * FROM foods WHERE id=? AND active=1", (food_id,)
            ).fetchone()
            if not food:
                db.rollback()
                return jsonify({"success": False, "error": "A selected food item is unavailable."}), 400
            if quantity > food["stock"]:
                db.rollback()
                return jsonify({
                    "success": False,
                    "error": f"Only {food['stock']} of {food['name']} available.",
                }), 400
            cart.append((food, quantity))

        total = round(sum(food["price"] * quantity for food, quantity in cart), 2)
        counters = _counters_with_load(db)
        user = db.execute(
            "SELECT * FROM users WHERE id=?", (session["user_id"],)
        ).fetchone()
        rec = recommend_counter(
            counters,
            food_available=True,
            student_preference=user["preferred_counter_id"] if user else None,
        )
        counter_id = rec["counter_id"]
        counter_name = rec["counter_name"] or f"Counter {counter_id}"
        now_iso = datetime.now().isoformat(timespec="seconds")

        cur = db.execute(
            """
            INSERT INTO orders(
                user_id, counter_id, total, discount_amount, coupon_code,
                status, payment_method, payment_status, notes, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?)
            """,
            (
                session["user_id"], counter_id, total, 0, None,
                "Placed", "cash", "cash_due",
                "Ordered through AI chatbot", now_iso,
            ),
        )
        order_id = cur.lastrowid

        for food, quantity in cart:
            db.execute(
                """
                INSERT INTO order_items(order_id, food_id, quantity, unit_price)
                VALUES(?,?,?,?)
                """,
                (order_id, food["id"], quantity, food["price"]),
            )
            updated = db.execute(
                """
                UPDATE foods SET stock=stock-?
                WHERE id=? AND active=1 AND stock>=?
                """,
                (quantity, food["id"], quantity),
            )
            if updated.rowcount != 1:
                db.rollback()
                return jsonify({
                    "success": False,
                    "error": f"Stock changed for {food['name']}. Please prepare the order again.",
                }), 409
            db.execute(
                """
                INSERT INTO stock_transactions(food_id, change_amount, reason, created_at)
                VALUES(?,?,?,?)
                """,
                (food["id"], -quantity, f"Order #{order_id}", now_iso),
            )

        db.execute(
            """
            INSERT INTO payments(order_id, user_id, amount, method, status, reference, created_at)
            VALUES(?,?,?,?,?,?,?)
            """,
            (
                order_id, session["user_id"], total, "cash", "cash_due",
                f"SC-{order_id}-{uuid.uuid4().hex[:6].upper()}", now_iso,
            ),
        )
        if counter_id:
            db.execute(
                "UPDATE counters SET queue_length=queue_length+1 WHERE id=?",
                (counter_id,),
            )

        notification_message = (
            f"Order #{order_id} placed (₹{total:.2f}). "
            f"Recommended queue: {counter_name} "
            f"(est. {rec['wait_minutes']} min wait). Payment: cash_due."
        )
        log_notification(
            db, session["user_id"], "in_app", notification_message,
            "delivered_in_app", "order_placed",
        )
        db.commit()

        # Try SMS after the order is safely committed. A provider problem must
        # never undo a successfully placed order.
        sms_status = "not_attempted"
        try:
            if user and user["phone"]:
                sms_result = send_textbee_sms(user["phone"], notification_message)
                sms_status = sms_result.get("status", "unknown")
                log_notification(
                    db, session["user_id"], "sms", notification_message,
                    sms_status, "order_placed",
                )
                db.commit()
            else:
                sms_status = "no_phone_number"
        except Exception:
            db.rollback()
            app.logger.exception("AI chatbot order SMS notification failed")
            sms_status = "provider_error"

        return jsonify({
            "success": True,
            "order_id": order_id,
            "total": total,
            "counter": counter_name,
            "wait_minutes": rec["wait_minutes"],
            "message": f"Order #{order_id} placed successfully!",
            "sms_status": sms_status,
        })

    except Exception:
        db.rollback()
        app.logger.exception("AI chatbot order creation failed")
        return jsonify({
            "success": False,
            "error": "Unable to place your order. Please try again.",
        }), 500


@app.route("/api/live")
def api_live():
    db = get_db()
    counters = _counters_with_load(db)
    counts = {r["status"]: r["n"] for r in db.execute("SELECT status, COUNT(*) n FROM orders GROUP BY status")}
    return jsonify(
        {
            "counters": counters,
            "orders": counts,
            "lockers": get_lockers(db),
            "recommendation": recommend_counter(counters, food_available=True),
            "mode": "SIMULATION" if os.getenv("HARDWARE_MODE", "simulation") != "real" else "HARDWARE_CONFIGURED",
        }
    )


# ---------------------------------------------------------------------------
# AI Analytics Operations, Reports & CSV Exports
# ---------------------------------------------------------------------------
@app.route("/ai-operations")
@app.route("/admin/reports")
@role_required("admin")
def ai_operations():
    db = get_db()
    today_iso = datetime.now().strftime("%Y-%m-%d")
    week_ago_iso = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    month_iso = datetime.now().strftime("%Y-%m")

    daily_orders = db.execute("SELECT COUNT(*) FROM orders WHERE substr(created_at, 1, 10)=? AND status!='Cancelled'", (today_iso,)).fetchone()[0]
    daily_earnings = db.execute("SELECT COALESCE(SUM(total), 0) FROM orders WHERE substr(created_at, 1, 10)=? AND status!='Cancelled'", (today_iso,)).fetchone()[0]
    weekly_earnings = db.execute("SELECT COALESCE(SUM(total), 0) FROM orders WHERE substr(created_at, 1, 10)>=? AND status!='Cancelled'", (week_ago_iso,)).fetchone()[0]
    monthly_earnings = db.execute("SELECT COALESCE(SUM(total), 0) FROM orders WHERE substr(created_at, 1, 7)=? AND status!='Cancelled'", (month_iso,)).fetchone()[0]
    total_items_sold = db.execute("SELECT COALESCE(SUM(quantity), 0) FROM order_items oi JOIN orders o ON o.id = oi.order_id WHERE o.status!='Cancelled'").fetchone()[0]
    completed_orders = db.execute("SELECT COUNT(*) FROM orders WHERE status='Collected'").fetchone()[0]
    expired_orders = db.execute("SELECT COUNT(*) FROM orders WHERE status='Expired'").fetchone()[0]

    popular = db.execute(
        """
        SELECT f.name, f.category, SUM(i.quantity) AS qty, ROUND(SUM(i.quantity * i.unit_price), 2) AS revenue
        FROM order_items i JOIN foods f ON f.id = i.food_id
        JOIN orders o ON o.id = i.order_id
        WHERE o.status!='Cancelled'
        GROUP BY f.id ORDER BY qty DESC LIMIT 10
        """
    ).fetchall()
    hourly = db.execute(
        """
        SELECT substr(created_at, 12, 2) AS hour, COUNT(*) AS orders
        FROM orders WHERE status!='Cancelled'
        GROUP BY hour ORDER BY hour
        """
    ).fetchall()
    daily = db.execute(
        """
        SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS orders, ROUND(SUM(total), 2) AS revenue
        FROM orders WHERE status!='Cancelled'
        GROUP BY day ORDER BY day DESC LIMIT 14
        """
    ).fetchall()
    daily = list(reversed(daily))
    monthly = db.execute(
        """
        SELECT substr(created_at, 1, 7) AS month, COUNT(*) AS orders, ROUND(SUM(total), 2) AS revenue
        FROM orders WHERE status!='Cancelled'
        GROUP BY month ORDER BY month DESC LIMIT 6
        """
    ).fetchall()
    monthly = list(reversed(monthly))
    categories_sales = db.execute(
        """
        SELECT f.category, SUM(i.quantity) AS qty, ROUND(SUM(i.quantity * i.unit_price), 2) AS revenue
        FROM order_items i JOIN foods f ON f.id = i.food_id
        JOIN orders o ON o.id = i.order_id
        WHERE o.status!='Cancelled'
        GROUP BY f.category ORDER BY revenue DESC
        """
    ).fetchall()
    total = db.execute("SELECT COUNT(*) FROM orders WHERE status!='Cancelled'").fetchone()[0]
    total_revenue = db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Cancelled'").fetchone()[0]
    counters = _counters_with_load(db)
    rec = recommend_counter(counters, food_available=True)

    # Counter Performance Comparison (Counter A, B, C)
    counter_perf = []
    for c in counters:
        cid = c["id"]
        c_orders = db.execute("SELECT COUNT(*) FROM orders WHERE counter_id=? AND status!='Cancelled'", (cid,)).fetchone()[0]
        c_rev = db.execute("SELECT COALESCE(SUM(total), 0) FROM orders WHERE counter_id=? AND status!='Cancelled'", (cid,)).fetchone()[0]
        c_items = db.execute(
            """
            SELECT COALESCE(SUM(oi.quantity), 0)
            FROM order_items oi JOIN orders o ON o.id = oi.order_id
            WHERE o.counter_id=? AND o.status!='Cancelled'
            """,
            (cid,),
        ).fetchone()[0]
        top_dish_row = db.execute(
            """
            SELECT f.name, SUM(oi.quantity) as qty
            FROM order_items oi JOIN foods f ON f.id = oi.food_id
            JOIN orders o ON o.id = oi.order_id
            WHERE o.counter_id=? AND o.status!='Cancelled'
            GROUP BY f.id ORDER BY qty DESC LIMIT 1
            """,
            (cid,),
        ).fetchone()
        top_dish = top_dish_row["name"] if top_dish_row else "—"
        counter_perf.append({
            "id": cid,
            "name": c["name"],
            "specialty": c["specialty"],
            "queue_length": c["queue_length"],
            "wait_minutes": c["wait_minutes"],
            "queue_status": c["queue_status"],
            "total_orders": c_orders,
            "total_revenue": round(c_rev, 2),
            "total_items_sold": c_items,
            "popular_dish": top_dish,
            "food_available": c["food_available"],
            "food_status": c["food_status"],
        })

    # Performance Highlights
    highest_earning = max(counter_perf, key=lambda x: x["total_revenue"]) if counter_perf else None
    most_orders = max(counter_perf, key=lambda x: x["total_orders"]) if counter_perf else None
    shortest_wait = min(counter_perf, key=lambda x: x["wait_minutes"]) if counter_perf else None
    most_popular_cat = categories_sales[0]["category"] if categories_sales else "Tiffin"
    best_counter = rec.get("counter_name", "Counter A – Tiffin")

    avg_daily = round(sum(r["orders"] for r in daily) / max(1, len(daily)), 1) if daily else 0.0
    peak_hour = max(hourly, key=lambda r: r["orders"])["hour"] + ":00" if hourly else "N/A"

    return render_template(
        "ai_operations.html",
        popular=popular,
        hourly=hourly,
        daily=daily,
        monthly=monthly,
        categories_sales=categories_sales,
        total=total,
        total_revenue=round(total_revenue, 2),
        avg_daily=avg_daily,
        peak_hour=peak_hour,
        rec=rec,
        daily_orders=daily_orders,
        daily_earnings=round(daily_earnings, 2),
        weekly_earnings=round(weekly_earnings, 2),
        monthly_earnings=round(monthly_earnings, 2),
        total_items_sold=total_items_sold,
        completed_orders=completed_orders,
        expired_orders=expired_orders,
        counter_perf=counter_perf,
        highest_earning=highest_earning,
        most_orders=most_orders,
        shortest_wait=shortest_wait,
        most_popular_cat=most_popular_cat,
        best_counter=best_counter,
    )


@app.route("/reports/sales.csv")
@role_required("admin")
def sales_csv():
    rows = get_db().execute(
        """
        SELECT o.id, u.name, c.name, o.total, o.discount_amount, o.coupon_code,
               o.status, o.payment_method, o.payment_status, o.locker_id, o.created_at
        FROM orders o
        JOIN users u ON u.id = o.user_id
        LEFT JOIN counters c ON c.id = o.counter_id
        ORDER BY o.id DESC
        """
    ).fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Order ID", "Student", "Counter", "Total", "Discount", "Coupon", "Status", "Payment Method", "Payment Status", "Locker ID", "Created At"])
    for r in rows:
        w.writerow(list(r))
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=smart_canteen_sales_report.csv"},
    )


@app.route("/reports/payments.csv")
@role_required("admin")
def payments_csv():
    rows = get_db().execute(
        """
        SELECT p.id, p.order_id, u.name, p.amount, p.method, p.status, p.reference, p.created_at
        FROM payments p JOIN users u ON u.id = p.user_id ORDER BY p.id DESC
        """
    ).fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Payment ID", "Order ID", "Student", "Amount", "Method", "Status", "Reference", "Created At"])
    for r in rows:
        w.writerow(list(r))
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=smart_canteen_payments.csv"},
    )


@app.route("/assets/videos/<path:filename>")
def serve_food_video(filename):
    videos_dir = os.path.join(BASE_DIR, "assets", "videos")
    resp = send_from_directory(videos_dir, filename, conditional=True, mimetype="video/mp4")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/assets/storyboards/<path:filename>")
def serve_food_storyboard(filename):
    sb_dir = os.path.join(BASE_DIR, "assets", "storyboards")
    resp = send_from_directory(sb_dir, filename, conditional=True, mimetype="image/jpeg")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/favicon.ico")
def favicon():
    return ("", 204)


@app.route("/health")
def health():
    return jsonify(
        {
            "ok": True,
            "app": "Smart Canteen AI",
            "mode": os.getenv("HARDWARE_MODE", "simulation"),
            "integrations": integration_status_summary(),
        }
    )


with app.app_context():
    init_db()

# CHATBOT CONNECTION TEST
@app.route("/chat/ping", methods=["GET"])
def chat_ping():
    return jsonify({
        "ok": True,
        "message": "Smart Canteen AI chatbot route is working!"
    }), 200


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", 5000)),
        debug=os.getenv("FLASK_DEBUG", "false").lower() == "true",
    )
