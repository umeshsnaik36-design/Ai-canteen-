# Smart Canteen AI — Intelligent Campus Canteen Management System

A Flask + Python + SQLite campus canteen management system upgraded with a **premium 3D glassmorphism UI**, **light/dark theme toggle**, **Three.js 3D hero scene**, **Chart.js analytics**, **transparent Utility-Based AI queue recommendation engine**, **6-compartment interactive 3D smart locker simulation**, **grounded AI chatbot**, and **full admin/kitchen/student workflows**.

## Quick Start (Windows / macOS / Linux)

1. Install **Python 3.10+**.
2. Extract `Smart_Canteen_AI_Complete_Upgraded.zip` and open the folder in VS Code.
3. Create a virtual environment, install dependencies, configure `.env`, and run:

### Windows (Command Prompt)
```bat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

### Linux / macOS
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python app.py
```

4. Open `http://127.0.0.1:5000` in your browser.

---

## Demo Accounts

Set each password in `.env` (local) or in the Render Environment page (deployed), before the first run.

| Role | Email | Password setting |
|---|---|---|
| **Admin** | `admin@canteen.local` | `ADMIN_PASSWORD` |
| **Kitchen Chef** | `kitchen@canteen.local` | `KITCHEN_PASSWORD` |
| **Student** | `student@canteen.local` | `STUDENT_PASSWORD` |

> If a password is not set, that account gets a random one and cannot be used. Also set a long random `FLASK_SECRET_KEY`.

---

## Recent Updates

- **Deployment:** runs on Render with `gunicorn app:app`.
- **Security:** account passwords and the secret key come from environment variables.
- **Permanent database:** set `DATABASE_URL` to a Postgres database (for example Neon). Without it, the app uses SQLite.
- **Forgot password:** students receive a 6-digit reset code by SMS (needs `TEXTBEE_API_KEY` and `TEXTBEE_DEVICE_ID`).
- **AI chat:** set `GEMINI_API_KEY`. A backup model is tried if the main one is slow or busy.

---

## Upgraded Architecture & Key Modules

- **`app.py`** — Complete Flask backend with automatic SQLite schema migrations, CSRF protection on all state-changing forms/APIs, role-based access control, local image upload (`static/uploads/`), favorites, reviews/ratings, profile & password management, coupon discounts, stock transaction ledger, audit logs, CSV exports, and one-click SQLite database backup.
- **`services/utility_agent.py`** — Transparent Utility-Based AI Agent scoring active counters with customizable weights:
  - `45%` estimated waiting-time score
  - `25%` queue-length score
  - `15%` food-availability score
  - `10%` counter workload score
  - `5%` student preference / specialty score
- **`services/lockers.py`** — Six-compartment smart locker simulation with SHA-256 hashed 6-digit PINs, constant-time `hmac.compare_digest` verification, 4-hour expiration, 5-attempt lockout, admin release/maintenance controls, and PIN regeneration.
- **`services/integrations.py`** — Optional external provider integrations (TextBee SMS, WhatsApp Cloud API, Twilio Voice, Gemini 2.0 Flash, Razorpay HMAC signature verification) plus a grounded local fallback chatbot that reads live menu, queue, and order context.
- **`static/style.css`** — Botanical Emerald & Warm Saffron 3D glassmorphism design system with persistent light/dark theme tokens, mouse-reactive 3D tilt cards, animated ambient orbs, 3D hinged locker doors, sticky cart bar, and responsive layout.
- **`static/three_scene.js`** — Interactive Three.js WebGL hero scene with floating serving tray, golden cloche dome, steaming coffee cup, food bowl, and orbiting AI utility nodes.
- **`static/images/foods/`** — 12 local high-resolution food photographs covering Breakfast, Lunch, Snacks, Dinner, and Drinks.

---

## Honesty & Integration Transparency

- **External Notifications (TextBee SMS, WhatsApp, Twilio Voice):** Require valid credentials in `.env`. When missing, attempts are honestly logged as `not_configured` — never faked as delivered. Provider acceptance (`sent_to_provider`) is distinct from handset delivery confirmation.
- **Payments:** Cash orders are tracked as `cash_due` (admin may mark `cash_paid_admin`). UPI/QR options are honestly tracked as `demo_pending` with no fake settlement. Real online verification requires Razorpay merchant keys and server-side HMAC signature verification via `/payment/verify`.
- **Smart Lockers & ESP32 Hardware:** All 6 locker compartments operate in **software simulation mode** unless `HARDWARE_MODE=real` with properly wired, safety-reviewed ESP32 hardware.
- **AI Analytics vs. Machine Learning:** Charts on `/ai-operations` show **historical SQLite aggregations and a simple daily moving average**, clearly distinguished from trained ML forecasting models.
- **Utility Agent & Chatbot:** The queue recommender is an explainable rule-based Utility AI agent. The chatbot uses Gemini 2.0 Flash when `GEMINI_API_KEY` is configured and otherwise falls back to a clearly labeled grounded local assistant.

---

## Running Automated Tests

```bash
python -m pytest -v
```

Tests verify utility scoring, custom weights, CSRF enforcement, registration/login/role guards, full order → kitchen → locker PIN → collection flow, stock restoration on cancellation, CSV exports, database backup, and honest unconfigured Razorpay rejection.

## Live order tracking, voice alert and complaint box

- **Live progress bar:** the student's order timeline (Placed → Preparing → Ready → Collected) updates by itself every few seconds.
- **Voice alert:** a student taps *Enable voice alerts* once and keeps the dashboard open. As soon as the kitchen marks an order Ready and assigns a locker, a banner appears and the browser speaks in English: "Your food is ready. Please collect it from locker N. The collection code will be sent to your mobile number." The SMS with the PIN is sent by the existing notification system (TextBee). A *Play voice* button covers browsers that block automatic sound. This is a browser alert, not a phone call.
- **Complaint box:** students send a message from the Orders tab; the admin replies from the *Complaints* tab and the student sees the reply and an in-app notification.
