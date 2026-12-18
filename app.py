"""Nexus Store - e-commerce storefront with order management and admin panel.

Configuration is read from environment variables (or a .env file). See .env.example.
"""
import csv
import io
import hmac
import hashlib
import urllib.error
import urllib.request
import urllib.parse
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from functools import wraps

from flask import (Flask, Response, abort, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

try:  # optional dependency
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # pragma: no cover
    pass

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger("nexus")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def env(name, default=""):
    return os.environ.get(name, default)


def parse_promos(raw):
    codes = {}
    for part in raw.split(","):
        if ":" in part:
            code, pct = part.split(":", 1)
            try:
                codes[code.strip().upper()] = max(0, min(90, int(pct)))
            except ValueError:
                continue
    return codes


class Config:
    STORE_NAME = env("STORE_NAME", "Velvet")
    STORE_TAGLINE = env("STORE_TAGLINE", "Timeless clothing, delivered with care")
    CURRENCY = env("CURRENCY_SYMBOL", "EGP")
    CURRENCY_CODE = env("CURRENCY_CODE", "EGP")
    SUPPORT_PHONE = env("SUPPORT_PHONE", "")
    SUPPORT_EMAIL = env("SUPPORT_EMAIL", "")
    WHATSAPP_NUMBER = re.sub(r"\D", "", env("WHATSAPP_NUMBER", ""))
    ANNOUNCEMENT = env("ANNOUNCEMENT", "New season drop — free shipping on orders over 1,000")
    FREE_SHIPPING_THRESHOLD = float(env("FREE_SHIPPING_THRESHOLD", "1000"))
    SHIPPING_FEE = float(env("SHIPPING_FEE", "60"))
    PROMO_CODES = parse_promos(env("PROMO_CODES", "VELVET10:10"))
    ORDER_PREFIX = env("ORDER_PREFIX", "VL")
    SITE_URL = env("SITE_URL", "").rstrip("/")
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 1800  # 30 minutes for admin sessions
    SESSION_COOKIE_SECURE = env("COOKIE_SECURE", "0") == "1"
    DATABASE = env("DATABASE_PATH", os.path.join(BASE_DIR, "store.db"))
    PAYMOB_API_KEY = env("PAYMOB_API_KEY", "").strip()
    PAYMOB_PUBLIC_KEY = env("PAYMOB_PUBLIC_KEY", "").strip()
    PAYMOB_HMAC_SECRET = env("PAYMOB_HMAC_SECRET", "").strip()
    PAYMOB_INTEGRATION_IDS = [x.strip() for x in env("PAYMOB_INTEGRATION_IDS", "").split(",") if x.strip().isdigit()]
    PAYMOB_MODE = env("PAYMOB_MODE", "test").strip().lower()
    PAYMOB_BASE_URL = env("PAYMOB_BASE_URL", "https://accept.paymob.com").rstrip("/")
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")


app = Flask(__name__)
app.config.from_object(Config)

# --- Secrets & admin credentials --------------------------------------------
# Development can start without a .env file; production must be explicitly configured.
IS_PRODUCTION = env("APP_ENV", "development").strip().lower() == "production"
_secret = env("SECRET_KEY").strip()
if IS_PRODUCTION and len(_secret) < 32:
    raise RuntimeError("Production requires SECRET_KEY with at least 32 characters. Configure it in .env.")
if IS_PRODUCTION and not app.config.get("SESSION_COOKIE_SECURE"):
    raise RuntimeError("Production requires COOKIE_SECURE=1 so session cookies are sent only over HTTPS.")
app.secret_key = _secret or secrets.token_hex(32)
if not _secret:
    log.warning("Development SECRET_KEY generated for this run. Set SECRET_KEY in .env for persistent sessions.")

ADMIN_EMAIL = env("ADMIN_EMAIL", "admin@example.com").strip().lower()
if env("ADMIN_PASSWORD_HASH"):
    ADMIN_HASH = env("ADMIN_PASSWORD_HASH")
elif env("ADMIN_PASSWORD"):
    ADMIN_HASH = generate_password_hash(env("ADMIN_PASSWORD"))
elif IS_PRODUCTION:
    raise RuntimeError("Production requires ADMIN_PASSWORD or ADMIN_PASSWORD_HASH in .env.")
else:
    _temp = secrets.token_urlsafe(12)
    ADMIN_HASH = generate_password_hash(_temp)
    log.warning("Development admin credentials -> %s / %s", ADMIN_EMAIL, _temp)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ORDER_STATUSES = ["pending", "confirmed", "shipped", "delivered", "cancelled"]
SHIPPING_STATUSES = {"preparing": "قيد التجهيز", "with_courier": "مع المندوب", "delivered": "تم التوصيل"}
PAYMENT_METHODS = {"cod": "Cash on delivery", "bank_transfer": "Bank transfer"}
def paymob_configured():
    mode = app.config.get("PAYMOB_MODE", "test")
    prefixes = {"test": ("sk_test_", "pk_test_"), "live": ("sk_live_", "pk_live_")}
    expected = prefixes.get(mode)
    api_key = app.config.get("PAYMOB_API_KEY", "")
    public_key = app.config.get("PAYMOB_PUBLIC_KEY", "")
    # Fail closed if the selected mode and key prefixes disagree. This prevents
    # accidentally using live merchant credentials while the UI says Sandbox.
    return bool(expected and api_key.startswith(expected[0]) and public_key.startswith(expected[1])
                and app.config.get("PAYMOB_HMAC_SECRET") and app.config.get("PAYMOB_INTEGRATION_IDS"))
ALLOWED_IMAGES = {"png": b"\x89PNG", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff",
                  "gif": b"GIF8", "webp": b"RIFF"}


# --- Database ---------------------------------------------------------------
def get_db():
    if "db" not in g:
        # A bounded wait avoids transient "database is locked" failures under light concurrency.
        g.db = sqlite3.connect(app.config["DATABASE"], timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA busy_timeout = 15000")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(app.config["DATABASE"], timeout=15)
    db.execute("PRAGMA busy_timeout = 15000")
    # WAL improves reader/writer coexistence for SQLite deployments on persistent local disks.
    # Do not use SQLite on ephemeral or network-shared storage for a production shop.
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, price REAL NOT NULL, category TEXT NOT NULL,
            image_url TEXT NOT NULL, rating REAL, is_new BOOLEAN, is_bestseller BOOLEAN,
            short_specs TEXT, full_specs TEXT
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_number TEXT UNIQUE NOT NULL, access_token TEXT NOT NULL,
            customer_name TEXT NOT NULL, phone TEXT NOT NULL, email TEXT,
            address TEXT NOT NULL, city TEXT NOT NULL, notes TEXT,
            payment_method TEXT NOT NULL, promo_code TEXT,
            subtotal REAL NOT NULL, discount REAL NOT NULL, shipping REAL NOT NULL,
            total REAL NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            product_id INTEGER, name TEXT NOT NULL, image_url TEXT,
            unit_price REAL NOT NULL, quantity INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS subscribers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS paymob_webhook_events (
            transaction_id TEXT PRIMARY KEY,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            outcome TEXT NOT NULL,
            received_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chat_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            user_message TEXT NOT NULL,
            bot_response TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            channel TEXT NOT NULL DEFAULT 'in_app',
            message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'recorded',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
        CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
    """)
    # Lightweight migrations for databases created by older versions.
    order_cols = {r[1] for r in db.execute("PRAGMA table_info(orders)")}
    for col, ddl in [
        ("payment_status", "TEXT NOT NULL DEFAULT 'unpaid'"),
        ("paymob_intention_id", "TEXT"),
        ("paymob_order_id", "TEXT"),
        ("paymob_transaction_id", "TEXT"),
    ]:
        if col not in order_cols:
            db.execute(f"ALTER TABLE orders ADD COLUMN {col} {ddl}")
    # Additive migrations: keep all existing table/column names intact.
    order_cols = {r[1] for r in db.execute("PRAGMA table_info(orders)")}
    for col, ddl in [("shipping_status", "TEXT NOT NULL DEFAULT 'preparing'"),
                     ("carrier_name", "TEXT"), ("tracking_code", "TEXT")]:
        if col not in order_cols:
            db.execute(f"ALTER TABLE orders ADD COLUMN {col} {ddl}")
    db.execute("CREATE INDEX IF NOT EXISTS idx_orders_paymob_order ON orders(paymob_order_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_chat_logs_created ON chat_logs(created_at)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_notifications_order ON notifications(order_id, id)")
    cols = {r[1] for r in db.execute("PRAGMA table_info(products)")}
    for col, ddl in [("brand", "TEXT"), ("stock", "INTEGER NOT NULL DEFAULT 10"),
                     ("description", "TEXT"), ("created_at", "TEXT"),
                     ("sizes", "TEXT"), ("colors", "TEXT"), ("image_url_2", "TEXT"),
                     ("compare_at_price", "REAL")]:
        if col not in cols:
            db.execute(f"ALTER TABLE products ADD COLUMN {col} {ddl}")
    item_cols = {r[1] for r in db.execute("PRAGMA table_info(order_items)")}
    if "size" not in item_cols:
        db.execute("ALTER TABLE order_items ADD COLUMN size TEXT")
    db.execute("UPDATE products SET brand = TRIM(SUBSTR(category, 1, INSTR(category || ' ', ' ') - 1)) "
               "WHERE brand IS NULL OR brand = ''")
    db.execute("UPDATE products SET created_at = ? WHERE created_at IS NULL", (now_iso(),))
    db.commit()
    db.close()


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def product_dict(row):
    d = dict(row)
    try:
        d["full_specs"] = json.loads(d["full_specs"]) if d.get("full_specs") else {}
    except (TypeError, ValueError):
        d["full_specs"] = {}
    d["is_new"] = bool(d.get("is_new"))
    d["is_bestseller"] = bool(d.get("is_bestseller"))
    d["in_stock"] = (d.get("stock") or 0) > 0
    for key in ("sizes", "colors"):
        try:
            d[key] = json.loads(d.get(key) or "[]")
            if not isinstance(d[key], list):
                d[key] = []
        except (TypeError, ValueError):
            d[key] = []
    d["image_url_2"] = d.get("image_url_2") or ""
    d["compare_at_price"] = d.get("compare_at_price") or None
    d["on_sale"] = bool(d["compare_at_price"] and d["compare_at_price"] > d.get("price", 0))
    # Departments for storefront filters: categories map to Women / Men / Kids.
    category = (d.get("category") or "").lower()
    name_l = (d.get("name") or "").lower()
    if "kid" in category or name_l.startswith(("junior", "petit", "mini", "nautical")):
        d["section"] = "Kids"
    elif category in ("dresses", "knitwear") or "women" in category:
        d["section"] = "Women"
    elif category in ("shirts", "suits") or "men" in category or name_l.endswith("men"):
        d["section"] = "Men"
    elif category in ("denim", "outerwear"):
        d["section"] = "Women"
    else:
        d["section"] = "Women"
    return d


# --- Helpers: rate limiting, CSRF, auth, validation -------------------------
_hits = defaultdict(deque)


def rate_limited(key, limit, window):
    now = time.time()
    q = _hits[key]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


def client_ip():
    return request.remote_addr or "?"


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("admin_logged_in"):
            if request.path.startswith("/admin/api"):
                return jsonify({"error": "Unauthorized"}), 401
            return redirect(url_for("admin_login"))
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path.startswith("/admin/api"):
            if not secrets.compare_digest(request.headers.get("X-CSRF-Token", ""), session.get("csrf", "x")):
                return jsonify({"error": "Invalid CSRF token. Reload the page."}), 403
        return fn(*a, **kw)
    return wrapper


def clean(value, maxlen):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:maxlen]


EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9]{7,15}$")


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


@app.errorhandler(ApiError)
def handle_api_error(err):
    return jsonify({"error": err.message}), err.status


# --- Template context & security headers ------------------------------------
@app.context_processor
def inject_globals():
    return {"cfg": Config, "csrf_token": csrf_token, "year": datetime.now().year}


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    resp.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
    resp.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
    if request.is_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.path.startswith("/admin") or request.path.startswith("/order/"):
        resp.headers["Cache-Control"] = "no-store"
    # Order access URLs contain a bearer token in the query string. Never send it
    # as a Referer header to same-origin assets or third-party resources.
    if request.path.startswith("/order/"):
        resp.headers["Referrer-Policy"] = "no-referrer"
    return resp


# --- Pricing -----------------------------------------------------------------
def price_cart(db, raw_items, promo_code=""):
    """Authoritative server-side pricing. Never trusts client prices."""
    if not isinstance(raw_items, list) or not raw_items:
        raise ApiError("Your cart is empty.")
    merged, chosen_sizes = {}, {}
    for it in raw_items[:50]:
        try:
            pid, qty = int(it["id"]), int(it["quantity"])
        except (KeyError, TypeError, ValueError):
            raise ApiError("Invalid cart data.")
        merged[pid] = merged.get(pid, 0) + qty
        chosen_sizes.setdefault(pid, clean(it.get("size"), 12))
    lines, subtotal = [], 0.0
    for pid, qty in merged.items():
        if qty < 1 or qty > 10:
            raise ApiError("Quantity must be between 1 and 10 per product.")
        row = db.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise ApiError("A product in your cart is no longer available.")
        if row["stock"] < qty:
            left = max(row["stock"], 0)
            raise ApiError(f"{row['name']}: only {left} in stock." if left else f"{row['name']} is out of stock.")
        line_total = round(row["price"] * qty, 2)
        subtotal += line_total
        lines.append({"id": pid, "name": row["name"], "image_url": row["image_url"],
                      "unit_price": row["price"], "quantity": qty, "line_total": line_total,
                      "size": chosen_sizes.get(pid, "")})
    subtotal = round(subtotal, 2)
    code = clean(promo_code, 40).upper()
    pct = Config.PROMO_CODES.get(code, 0)
    discount = round(subtotal * pct / 100, 2)
    after = subtotal - discount
    shipping = 0.0 if after >= Config.FREE_SHIPPING_THRESHOLD else Config.SHIPPING_FEE
    return {"lines": lines, "subtotal": subtotal, "discount": discount,
            "promo_code": code if pct else "", "promo_percent": pct,
            "shipping": shipping, "total": round(after + shipping, 2)}


# --- Storefront pages ---------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/product/<int:pid>")
def product_detail(pid):
    row = get_db().execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
    if not row:
        abort(404)
    return render_template("product.html", product=product_dict(row))


@app.route("/checkout")
def checkout():
    methods = dict(PAYMENT_METHODS)
    if paymob_configured() and not (app.config["PAYMOB_MODE"] == "live" and env("ALLOW_LIVE_PAYMENTS", "0") != "1"):
        methods["paymob"] = "Pay online securely with Paymob (test mode)" if app.config["PAYMOB_MODE"] == "test" else "Pay online securely with Paymob"
    return render_template("checkout.html", payment_methods=methods)


@app.route("/track", methods=["GET", "POST"])
def track():
    order, error = None, None
    if request.method == "POST":
        if rate_limited("track:" + client_ip(), 10, 600):
            error = "Too many attempts. Please try again in a few minutes."
        else:
            number = clean(request.form.get("order_number"), 40).upper()
            phone = re.sub(r"[^\d]", "", request.form.get("phone", ""))
            row = get_db().execute("SELECT * FROM orders WHERE order_number = ?", (number,)).fetchone()
            stored_phone = re.sub(r"[^\d]", "", row["phone"]) if row else ""
            # Require the complete phone number; matching only the last few digits
            # makes order-number guessing an avoidable privacy weakness.
            if row and len(phone) >= 7 and secrets.compare_digest(stored_phone, phone):
                return redirect(url_for("order_view", number=number, t=row["access_token"]))
            error = "We could not find an order matching those details."
    return render_template("track.html", error=error, order=order)


@app.route("/order/<number>")
def order_view(number):
    db = get_db()
    row = db.execute("SELECT * FROM orders WHERE order_number = ?", (number,)).fetchone()
    token = request.args.get("t", "")
    if not row or not secrets.compare_digest(token, row["access_token"]):
        abort(404)
    items = db.execute("SELECT * FROM order_items WHERE order_id = ?", (row["id"],)).fetchall()
    methods = dict(PAYMENT_METHODS)
    if row["payment_method"] == "paymob":
        methods["paymob"] = "Paymob online payment"
    notifications = db.execute("SELECT message, status, created_at FROM notifications WHERE order_id = ? ORDER BY id DESC LIMIT 30", (row["id"],)).fetchall()
    return render_template("order.html", order=row, items=items, statuses=ORDER_STATUSES,
                           payment_methods=methods, notifications=notifications,
                           shipping_statuses=SHIPPING_STATUSES)


# --- Store assistant: product recommendations + safe order status lookup -----
def _normal_phone(value):
    return re.sub(r"\D", "", value or "")


def _chat_normalize_arabic(value):
    value = str(value or "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    value = value.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    value = value.replace("ة", "ه").replace("ى", "ي")
    return value.lower()


def _chat_extract_budget(message):
    """Parse Arabic/English budgets, including joined typos like 10تلاف جنيه."""
    normalized = _chat_normalize_arabic(message)
    # Accept common Arabic spellings/typos of thousand, with or without spaces.
    pattern = r"(?<![\w])([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)\s*(الف|الاف|تلاف|تلافات|الفا|الافا|الافين|مليون|مليونين|k|جنيه|egp)?"
    match = re.search(pattern, normalized)
    if match:
        try:
            amount = float(match.group(1).replace(",", ""))
        except ValueError:
            return None
        unit = match.group(2) or ""
        if unit in {"الف", "الاف", "تلاف", "تلافات", "الفا", "الافا", "الافين", "k"}:
            amount *= 1000
        elif unit == "مليون":
            amount *= 1000000
        elif unit == "مليونين":
            amount *= 2000000
        return amount

    # Common amount phrases written fully in Arabic words.
    words = {
        "الف": 1000, "الفين": 2000, "ثلاثه الاف": 3000,
        "اربعه الاف": 4000, "خمسه الاف": 5000,
        "سته الاف": 6000, "سبعه الاف": 7000,
        "ثمانيه الاف": 8000, "تسعه الاف": 9000,
        "عشره الاف": 10000,
    }
    for phrase, amount in words.items():
        if phrase in normalized:
            return float(amount)
    return None


def _chat_reply(message):
    db = get_db()
    msg = clean(message, 500)
    normalized = _chat_normalize_arabic(msg)
    upper = msg.upper()
    # Invoice/order number lookup returns status only; it does not expose address,
    # email, payment details, or the private order access token.
    number_match = re.search(r"\b[A-Z]{1,8}-?\d{6,10}-?[A-Z0-9]{2,8}\b", upper)
    if number_match:
        number = number_match.group(0).replace(" ", "")
        row = db.execute("SELECT order_number, status, shipping_status, carrier_name, tracking_code FROM orders WHERE UPPER(order_number)=?", (number,)).fetchone()
        if row:
            return {"text": f"الطلب {row['order_number']}: حالة الطلب {row['status']}، وحالة الشحن {SHIPPING_STATUSES.get(row['shipping_status'], row['shipping_status'] or 'غير محددة')}. شركة الشحن: {row['carrier_name'] or 'لم تحدد بعد'}. كود التتبع: {row['tracking_code'] or 'لم يضف بعد'}.", "products": []}
        return {"text": "لم أجد طلبًا بهذا الرقم. راجع رقم الفاتورة وحاول مرة أخرى.", "products": []}
    digits = _normal_phone(msg)
    if len(digits) >= 7 and len(msg.strip()) <= 24:
        rows = db.execute("SELECT order_number, status, shipping_status, carrier_name, tracking_code, phone FROM orders ORDER BY id DESC LIMIT 500").fetchall()
        matched = [r for r in rows if secrets.compare_digest(_normal_phone(r["phone"]), digits)][:5]
        if matched:
            lines = [f"{r['order_number']}: {r['status']} / {SHIPPING_STATUSES.get(r['shipping_status'], r['shipping_status'] or 'غير محددة')}" for r in matched]
            return {"text": "وجدت الطلبات المرتبطة بهذا الهاتف (أعرض حالة الشحن فقط):\n" + "\n".join(lines), "products": []}
        return {"text": "لم أجد طلبات مرتبطة برقم الهاتف المدخل.", "products": []}

    budget = _chat_extract_budget(msg)
    # Remove amount/currency words before using the remaining text as product intent.
    intent_text = re.sub(r"[0-9٠-٩]+(?:[.,][0-9]+)?", " ", normalized)
    filler = {"الف", "الاف", "تلاف", "تلافات", "الافا", "الافين", "مليون", "مليونين", "جنيه", "جنيهات", "جنيه", "مصري", "egp", "k",
              "عايز", "عاوز", "محتاج", "منتج", "سعر", "شراء", "ممكن", "ميزانيتي", "ميزانيه", "حدود", "في", "حدودك",
              "the", "for", "and", "with", "need", "want"}
    intent_words = [w for w in re.split(r"\W+", intent_text) if len(w) > 2 and w not in filler]
    terms = intent_words[:5]

    if budget is None and not terms:
        return {"text": "أهلًا بك! اكتب ميزانيتك مثل 3 آلاف جنيه، أو قل لي ما تبحث عنه (قميص، فستان، جاكيت، بنطلون، كاجوال أو رسمي).", "products": []}

    clauses, args = ["stock > 0"], []
    if budget is not None:
        clauses.append("price <= ?")
        args.append(budget)
    if terms:
        term_clauses = []
        for term in terms:
            term_clauses.append("(name LIKE ? OR category LIKE ? OR brand LIKE ? OR description LIKE ? OR short_specs LIKE ?)")
            args.extend([f"%{term}%"] * 5)
        clauses.append("(" + " OR ".join(term_clauses) + ")")
    sql = "SELECT id,name,price,category,brand,stock,short_specs FROM products WHERE " + " AND ".join(clauses) + " ORDER BY is_bestseller DESC, rating DESC, price ASC LIMIT 5"
    rows = db.execute(sql, args).fetchall()
    if not rows and terms:
        # If category wording did not match, still show available items in budget.
        rows = db.execute("SELECT id,name,price,category,brand,stock,short_specs FROM products WHERE stock>0 AND (? IS NULL OR price<=?) ORDER BY is_bestseller DESC,rating DESC,price ASC LIMIT 5", (budget, budget)).fetchall()

    products = [{"id": r["id"], "name": r["name"], "price": r["price"], "category": r["category"],
                 "stock": r["stock"], "url": url_for("product_detail", pid=r["id"])} for r in rows]
    if products:
        budget_label = f" بميزانية {budget:,.0f} جنيه" if budget is not None else ""
        intro = "دي أفضل المنتجات المتاحة حاليًا في المخزون" + budget_label + ":"
    else:
        intro = (f"لم أجد منتجات متاحة داخل ميزانية {budget:,.0f} جنيه. جرّب زيادة الميزانية قليلًا." if budget is not None
                 else "لم أجد منتجًا مطابقًا. جرّب كتابة نوع القطعة (قميص، فستان، جاكيت، بنطلون) أو الميزانية بشكل أبسط.")
    return {"text": intro, "products": products}


@app.route("/api/chat", methods=["POST"])
def api_chat():
    if rate_limited("chat:" + client_ip(), 30, 300):
        return jsonify({"error": "طلبات كثيرة. حاول مرة أخرى بعد قليل."}), 429
    data = request.get_json(silent=True) or {}
    message = clean(data.get("message"), 500)
    if not message:
        raise ApiError("اكتب رسالة أولًا.")
    conversation_id = session.get("chat_conversation_id")
    if not conversation_id:
        conversation_id = uuid.uuid4().hex
        session["chat_conversation_id"] = conversation_id
    try:
        result = _chat_reply(message)
        db = get_db()
        db.execute("INSERT INTO chat_logs (conversation_id,user_message,bot_response,created_at) VALUES (?,?,?,?)",
                   (conversation_id, message, json.dumps(result, ensure_ascii=False), now_iso()))
        db.commit()
        return jsonify(result)
    except Exception:
        log.exception("Store assistant failed while processing a chat message")
        try:
            get_db().rollback()
        except Exception:
            pass
        return jsonify({"error": "تعذر على المساعد معالجة الرسالة حاليًا. راجع سجل تشغيل Flask لمعرفة السبب."}), 500


POLICIES = {
    "shipping-returns": "Shipping & Returns",
    "privacy": "Privacy Policy",
    "terms": "Terms of Service",
}


@app.route("/policies/<slug>")
def policy(slug):
    if slug not in POLICIES:
        abort(404)
    return render_template("policy.html", slug=slug, title=POLICIES[slug])


# --- Storefront info pages -----------------------------------------------------
@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/lookbook")
def lookbook():
    rows = get_db().execute("SELECT * FROM products ORDER BY is_bestseller DESC, rating DESC LIMIT 8").fetchall()
    return render_template("lookbook.html", products=[product_dict(r) for r in rows])


@app.route("/contact")
def contact():
    return render_template("contact.html")


@app.route("/robots.txt")
def robots():
    base = Config.SITE_URL or request.url_root.rstrip("/")
    return Response(f"User-agent: *\nDisallow: /admin\nDisallow: /order/\nSitemap: {base}/sitemap.xml\n",
                    mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap():
    base = Config.SITE_URL or request.url_root.rstrip("/")
    ids = [r["id"] for r in get_db().execute("SELECT id FROM products")]
    urls = [f"{base}/", f"{base}/about", f"{base}/lookbook", f"{base}/contact"] + [f"{base}/product/{i}" for i in ids]
    body = "".join(f"<url><loc>{u}</loc></url>" for u in urls)
    return Response('<?xml version="1.0" encoding="UTF-8"?>'
                    f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>',
                    mimetype="application/xml")


@app.route("/healthz")
def healthz():
    get_db().execute("SELECT 1")
    return jsonify({"status": "ok"})


# --- Public JSON API ---------------------------------------------------------
@app.route("/api/products")
def api_products():
    rows = get_db().execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    return jsonify([product_dict(r) for r in rows])


@app.route("/api/products/related/<int:pid>")
def api_related(pid):
    db = get_db()
    row = db.execute("SELECT category FROM products WHERE id = ?", (pid,)).fetchone()
    if not row:
        return jsonify([])
    rows = db.execute("SELECT * FROM products WHERE category = ? AND id != ? LIMIT 4",
                      (row["category"], pid)).fetchall()
    return jsonify([product_dict(r) for r in rows])


@app.route("/api/quote", methods=["POST"])
def api_quote():
    data = request.get_json(silent=True) or {}
    return jsonify(price_cart(get_db(), data.get("items"), data.get("promo", "")))


@app.route("/api/validate-promo", methods=["POST"])
def validate_promo():
    code = clean((request.get_json(silent=True) or {}).get("code"), 40).upper()
    pct = Config.PROMO_CODES.get(code, 0)
    return jsonify({"valid": pct > 0, "discount": pct})


@app.route("/api/subscribe", methods=["POST"])
def api_subscribe():
    if rate_limited("sub:" + client_ip(), 5, 3600):
        raise ApiError("Too many requests. Try again later.", 429)
    email = clean((request.get_json(silent=True) or {}).get("email"), 120).lower()
    if not EMAIL_RE.match(email):
        raise ApiError("Please enter a valid email address.")
    db = get_db()
    db.execute("INSERT OR IGNORE INTO subscribers (email, created_at) VALUES (?, ?)", (email, now_iso()))
    db.commit()
    return jsonify({"message": "Thanks for subscribing!"})


@app.route("/api/orders", methods=["POST"])
def api_create_order():
    if rate_limited("order:" + client_ip(), 8, 3600):
        raise ApiError("Too many orders from this connection. Please contact us.", 429)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("Invalid request.")
    c = data.get("customer") or {}
    if not isinstance(c, dict):
        raise ApiError("Invalid customer details.")
    name, address, city = clean(c.get("name"), 100), clean(c.get("address"), 300), clean(c.get("city"), 80)
    phone = re.sub(r"[\s\-()]", "", str(c.get("phone", "")))
    email = clean(c.get("email"), 120).lower()
    notes = clean(c.get("notes"), 500)
    method = data.get("payment_method", "cod")
    if not isinstance(method, str):
        raise ApiError("Unsupported payment method.")
    method = method.strip().lower()
    if len(name) < 2:
        raise ApiError("Please enter your full name.")
    if not PHONE_RE.match(phone):
        raise ApiError("Please enter a valid phone number (digits only, optional +).")
    if email and not EMAIL_RE.match(email):
        raise ApiError("Please enter a valid email address.")
    if len(address) < 5 or len(city) < 2:
        raise ApiError("Please enter your delivery address and city.")
    allowed_methods = set(PAYMENT_METHODS)
    if paymob_configured():
        allowed_methods.add("paymob")
    if method not in allowed_methods:
        raise ApiError("Unsupported payment method. Online payment is unavailable until Paymob test credentials are configured.")
    if method == "paymob" and not paymob_configured():
        raise ApiError("Paymob is not configured yet. Add the test credentials to the environment and restart the app.", 503)
    if method == "paymob" and app.config.get("CURRENCY_CODE", "").upper() != "EGP":
        raise ApiError("Paymob Egypt checkout requires CURRENCY_CODE=EGP. Update the environment and restart the app.", 503)
    if method == "paymob" and app.config["PAYMOB_MODE"] == "live" and env("ALLOW_LIVE_PAYMENTS", "0") != "1":
        raise ApiError("Live payments are disabled. Finish sandbox tests before enabling live payments.", 503)

    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        quote = price_cart(db, data.get("items"), data.get("promo", ""))
        ts = now_iso()
        for _ in range(5):
            number = f"{Config.ORDER_PREFIX}-{datetime.now():%y%m%d}-{secrets.token_hex(2).upper()}"
            if not db.execute("SELECT 1 FROM orders WHERE order_number = ?", (number,)).fetchone():
                break
        token = secrets.token_urlsafe(16)
        cur = db.execute(
            "INSERT INTO orders (order_number, access_token, customer_name, phone, email, address, city, notes, "
            "payment_method, promo_code, subtotal, discount, shipping, total, status, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'pending', ?, ?)",
            (number, token, name, phone, email, address, city, notes, method, quote["promo_code"],
             quote["subtotal"], quote["discount"], quote["shipping"], quote["total"], ts, ts))
        oid = cur.lastrowid
        for ln in quote["lines"]:
            db.execute("INSERT INTO order_items (order_id, product_id, name, image_url, unit_price, quantity, size) "
                       "VALUES (?,?,?,?,?,?,?)", (oid, ln["id"], ln["name"], ln["image_url"], ln["unit_price"], ln["quantity"], ln.get("size", "")))
            db.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (ln["quantity"], ln["id"]))
        db.commit()
    except Exception:
        db.rollback()
        raise
    log.info("New order %s total=%s", number, quote["total"])
    order_url = url_for("order_view", number=number, t=token)
    if method == "paymob":
        try:
            checkout_url, intention_id, paymob_order_id = create_paymob_intention(number, quote, c, order_url)
            db.execute("UPDATE orders SET paymob_intention_id = ?, paymob_order_id = ?, payment_status = 'pending', updated_at = ? WHERE id = ?",
                       (intention_id, paymob_order_id, now_iso(), oid))
            db.commit()
            return jsonify({"order_number": number, "redirect": checkout_url}), 201
        except Exception as exc:
            log.exception("Paymob intention creation failed for order %s", number)
            # A checkout could not be initialized; release the stock reservation exactly once.
            try:
                db.execute("BEGIN IMMEDIATE")
                current = db.execute("SELECT status, payment_status FROM orders WHERE id = ?", (oid,)).fetchone()
                if current and current["payment_status"] != "paid" and current["status"] != "cancelled":
                    lines = db.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (oid,)).fetchall()
                    for line in lines:
                        if line["product_id"] is not None:
                            db.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (line["quantity"], line["product_id"]))
                    db.execute("UPDATE orders SET status = 'cancelled', payment_status = 'failed', updated_at = ? WHERE id = ?", (now_iso(), oid))
                db.commit()
            except Exception:
                db.rollback()
            raise ApiError("Could not start Paymob checkout. No payment was confirmed; please try again or choose another method.", 502) from exc
    return jsonify({"order_number": number, "redirect": order_url}), 201


def create_paymob_intention(order_number, quote, customer, order_path):
    """Create a Paymob hosted checkout intention. Secret credentials stay server-side."""
    base = app.config["PAYMOB_BASE_URL"]
    amount_cents = int(round(float(quote["total"]) * 100))
    if amount_cents <= 0:
        raise ValueError("Payment amount must be positive")
    site = app.config.get("SITE_URL", "").rstrip("/")
    if not site.startswith("https://"):
        raise RuntimeError("Set SITE_URL to your public HTTPS domain before using Paymob checkout")
    payload = {
        "amount": amount_cents,
        "currency": app.config.get("CURRENCY_CODE", "EGP").upper(),
        "payment_methods": [int(x) for x in app.config["PAYMOB_INTEGRATION_IDS"]],
        "special_reference": order_number,
        "notification_url": site + url_for("paymob_webhook"),
        "redirection_url": site + url_for("paymob_return", number=order_number),
        "billing_data": {
            "apartment": "NA", "first_name": (clean(customer.get("name"), 100).split(" ")[0] or "Customer"),
            "last_name": " ".join(clean(customer.get("name"), 100).split(" ")[1:]) or "Customer",
            "street": clean(customer.get("address"), 300), "building": "NA", "floor": "NA",
            "city": clean(customer.get("city"), 80), "state": clean(customer.get("city"), 80),
            "country": "EG", "email": clean(customer.get("email"), 120).lower() or "customer@example.com",
            "phone_number": re.sub(r"[^0-9+]", "", str(customer.get("phone", ""))),
            "postal_code": "NA", "extra_description": "Nexus order " + order_number,
        },
        # One aggregate item keeps the intention item total aligned with the final
        # server-calculated amount after discount and shipping.
        "items": [{"name": "Nexus order " + order_number, "amount": amount_cents,
                   "description": "Order total including shipping and discounts", "quantity": 1}],
        "extras": {"nexus_order_number": order_number},
    }
    req = urllib.request.Request(base + "/v1/intention/", data=json.dumps(payload).encode("utf-8"),
                                 headers={"Authorization": "Token " + app.config["PAYMOB_API_KEY"],
                                          "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            result = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read(500).decode("utf-8", "replace")
        raise RuntimeError("Paymob API rejected the intention (HTTP %s): %s" % (exc.code, body)) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("Could not connect to Paymob") from exc
    client_secret = result.get("client_secret")
    if not client_secret:
        raise RuntimeError("Paymob response did not include client_secret")
    checkout_url = base + "/unifiedcheckout/?publicKey=" + urllib.parse.quote(app.config["PAYMOB_PUBLIC_KEY"], safe="") + "&clientSecret=" + urllib.parse.quote(client_secret, safe="")
    # Current Paymob Intention API names the Paymob order identifier
    # `intention_order_id` (not `order_id`). Keep the intention ID separately.
    return checkout_url, str(result.get("id", "")), str(result.get("intention_order_id", ""))


PAYMOB_HMAC_FIELDS = (
    "amount_cents", "created_at", "currency", "error_occured", "has_parent_transaction",
    "id", "integration_id", "is_3d_secure", "is_auth", "is_capture", "is_refunded",
    "is_standalone_payment", "is_voided", "order.id", "owner", "pending",
    "source_data.pan", "source_data.sub_type", "source_data.type", "success",
)

def _nested_value(obj, path):
    value = obj
    for key in path.split("."):
        if not isinstance(value, dict) or key not in value:
            value = ""
            break
        value = value[key]
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return ""
    return str(value)

def verify_paymob_hmac(obj, signature):
    secret = app.config.get("PAYMOB_HMAC_SECRET", "")
    if not secret or not signature or not isinstance(obj, dict):
        return False
    message = "".join(_nested_value(obj, key) for key in PAYMOB_HMAC_FIELDS)
    expected = hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected.lower(), str(signature).lower())


@app.route("/webhooks/paymob", methods=["POST"])
def paymob_webhook():
    if not paymob_configured():
        return jsonify({"error": "Paymob webhook is not configured"}), 503
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid JSON"}), 400
    obj = payload.get("obj") if isinstance(payload.get("obj"), dict) else payload
    signature = request.args.get("hmac") or payload.get("hmac") or obj.get("hmac")
    if not verify_paymob_hmac(obj, signature):
        log.warning("Rejected Paymob callback with invalid HMAC")
        return jsonify({"error": "Invalid callback signature"}), 403
    # Only process transaction events. Never trust the browser redirect as proof of payment.
    if payload.get("type") != "TRANSACTION":
        return jsonify({"error": "Unsupported callback type"}), 400
    order_data = obj.get("order") if isinstance(obj.get("order"), dict) else {}
    extra_data = obj.get("payment_key_claims") if isinstance(obj.get("payment_key_claims"), dict) else {}
    extra_data = extra_data.get("extra") if isinstance(extra_data.get("extra"), dict) else {}
    special_ref = (order_data.get("merchant_order_id") or obj.get("merchant_order_id")
                   or obj.get("special_reference") or extra_data.get("nexus_order_number"))
    paymob_order_id = str(order_data.get("id", ""))
    db = get_db()
    row = None
    if special_ref:
        row = db.execute("SELECT * FROM orders WHERE order_number = ? AND payment_method = 'paymob'", (str(special_ref),)).fetchone()
    if not row and paymob_order_id:
        row = db.execute("SELECT * FROM orders WHERE paymob_order_id = ? AND payment_method = 'paymob'", (paymob_order_id,)).fetchone()
    if not row:
        log.warning("Paymob callback verified but could not be mapped to an order")
        return jsonify({"error": "Order not found"}), 404
    # Validate the exact amount/currency/integration before mutating order state.
    expected_cents = int(round(float(row["total"]) * 100))
    try:
        received_cents = int(obj.get("amount_cents", -1))
        integration_id = str(obj.get("integration_id", ""))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid payment fields"}), 400
    allowed_ids = set(app.config["PAYMOB_INTEGRATION_IDS"])
    if received_cents != expected_cents or str(obj.get("currency", "")).upper() != app.config.get("CURRENCY_CODE", "EGP").upper() or integration_id not in allowed_ids:
        log.error("Paymob amount/currency/integration mismatch for order %s", row["order_number"])
        return jsonify({"error": "Payment details do not match order"}), 400
    transaction_id = str(obj.get("id", "")).strip()
    if not transaction_id:
        return jsonify({"error": "Missing transaction ID"}), 400
    db.execute("BEGIN IMMEDIATE")
    fresh = db.execute("SELECT * FROM orders WHERE id = ?", (row["id"],)).fetchone()
    # Paymob may retry callbacks. Persist each verified transaction ID once so
    # processing remains idempotent even if another payment attempt exists.
    inserted = db.execute(
        "INSERT OR IGNORE INTO paymob_webhook_events (transaction_id, order_id, outcome, received_at) VALUES (?,?,?,?)",
        (transaction_id, row["id"], "success" if obj.get("success") is True and obj.get("pending") is False else "not_successful", now_iso()),
    ).rowcount
    if not inserted:
        db.commit()
        return jsonify({"received": True, "duplicate": True}), 200
    paid = (obj.get("success") is True and obj.get("pending") is False
            and obj.get("is_refunded") is not True and obj.get("is_voided") is not True
            and obj.get("error_occured") is not True)
    if paid and fresh["payment_status"] != "paid":
        db.execute("UPDATE orders SET payment_status = 'paid', paymob_transaction_id = ?, updated_at = ? WHERE id = ?",
                   (transaction_id, now_iso(), row["id"]))
    elif (obj.get("pending") is not True and fresh["status"] != "cancelled"
          and fresh["payment_status"] != "paid"):
        # A pending callback is not a failure. Only a final unsuccessful event
        # changes the order to failed; stock remains reserved for retry/cancel.
        db.execute("UPDATE orders SET payment_status = 'failed', paymob_transaction_id = ?, updated_at = ? WHERE id = ?",
                   (transaction_id, now_iso(), row["id"]))
    db.commit()
    return jsonify({"received": True}), 200


@app.route("/payment/paymob/return")
def paymob_return():
    # UX-only return route. Payment status is changed only by the authenticated webhook.
    number = clean(request.args.get("number"), 40).upper()
    row = get_db().execute("SELECT order_number, access_token FROM orders WHERE order_number = ? AND payment_method = 'paymob'", (number,)).fetchone()
    if not row:
        abort(404)
    return redirect(url_for("order_view", number=row["order_number"], t=row["access_token"]))


# --- Admin: auth --------------------------------------------------------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        key = "login:" + client_ip()
        if rate_limited(key, 6, 900):
            error = "Too many attempts. Try again in 15 minutes."
        elif not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
            error = "Session expired. Please try again."
        else:
            email = request.form.get("email", "").strip().lower()
            ok = secrets.compare_digest(email, ADMIN_EMAIL) & check_password_hash(ADMIN_HASH, request.form.get("password", ""))
            if ok:
                # Rotate the signed session payload on privilege change to reduce fixation risk.
                session.clear()
                session.permanent = True
                session["admin_logged_in"] = True
                csrf_token()
                return redirect(url_for("admin_dashboard"))
            error = "Invalid credentials"
    return render_template("admin_login.html", error=error)


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
        abort(403)
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    return render_template("admin_dashboard.html", statuses=ORDER_STATUSES)


# --- Admin: products -----------------------------------------------------------
def save_image(file):
    if not file or not file.filename:
        return None
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ALLOWED_IMAGES:
        raise ApiError("Only PNG, JPG, GIF or WEBP images are allowed.")
    head = file.stream.read(12)
    file.stream.seek(0)
    valid_signature = head.startswith(ALLOWED_IMAGES[ext])
    if ext == "webp":
        valid_signature = head.startswith(b"RIFF") and head[8:12] == b"WEBP"
    if not valid_signature:
        raise ApiError("The uploaded file is not a valid image.")
    name = f"{uuid.uuid4().hex}.{ext}"
    file.save(os.path.join(app.config["UPLOAD_FOLDER"], name))
    return f"/static/uploads/{name}"


def read_product_form():
    f = request.form
    name, category = clean(f.get("name"), 160), clean(f.get("category"), 80)
    if not name or not category:
        raise ApiError("Name and category are required.")
    try:
        price = round(float(f.get("price", "")), 2)
        stock = int(f.get("stock", 0) or 0)
        rating = float(f.get("rating") or 0)
    except ValueError:
        raise ApiError("Price, stock and rating must be numbers.")
    if not math.isfinite(price) or not math.isfinite(rating) or price <= 0 or stock < 0 or not 0 <= rating <= 5:
        raise ApiError("Check price (> 0), stock (>= 0) and rating (0-5).")
    specs = f.get("full_specs", "{}") or "{}"
    try:
        if not isinstance(json.loads(specs), dict):
            raise ValueError
    except ValueError:
        raise ApiError("Full specifications must be a valid JSON object.")
    sizes = json.dumps([s for s in (clean(x, 12) for x in re.split(r"[,|]", f.get("sizes", "") or "")) if s][:8])
    colors = json.dumps([c for c in (clean(x, 24) for x in re.split(r"[,|]", f.get("colors", "") or "")) if c][:8])
    try:
        compare_at = round(float(f.get("compare_at_price") or 0), 2)
    except ValueError:
        raise ApiError("Compare-at price must be a number.")
    return {"name": name, "price": price, "category": category, "brand": clean(f.get("brand"), 60) or category.split(" ")[0],
            "stock": stock, "rating": rating, "short_specs": clean(f.get("short_specs"), 200),
            "description": (f.get("description") or "").strip()[:3000], "full_specs": specs,
            "sizes": sizes, "colors": colors, "image_url_2": clean(f.get("image_url_2"), 500),
            "compare_at_price": compare_at if compare_at > price else None,
            "is_new": int(f.get("is_new") == "true"), "is_bestseller": int(f.get("is_bestseller") == "true")}


@app.route("/admin/api/products", methods=["POST"])
@admin_required
def admin_add_product():
    p = read_product_form()
    image = save_image(request.files.get("image")) or clean(request.form.get("image_url"), 500)
    if not image:
        raise ApiError("Please upload a product image.")
    db = get_db()
    cur = db.execute(
        "INSERT INTO products (name, price, category, brand, stock, image_url, image_url_2, rating, is_new, is_bestseller, "
        "short_specs, description, full_specs, sizes, colors, compare_at_price, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (p["name"], p["price"], p["category"], p["brand"], p["stock"], image, p["image_url_2"], p["rating"], p["is_new"],
         p["is_bestseller"], p["short_specs"], p["description"], p["full_specs"], p["sizes"], p["colors"],
         p["compare_at_price"], now_iso()))
    db.commit()
    return jsonify({"message": "Product added", "id": cur.lastrowid}), 201


@app.route("/admin/api/products/<int:pid>", methods=["PUT"])
@admin_required
def admin_update_product(pid):
    p = read_product_form()
    db = get_db()
    row = db.execute("SELECT image_url FROM products WHERE id = ?", (pid,)).fetchone()
    if not row:
        raise ApiError("Product not found.", 404)
    image = save_image(request.files.get("image")) or clean(request.form.get("image_url"), 500) or row["image_url"]
    db.execute(
        "UPDATE products SET name=?, price=?, category=?, brand=?, stock=?, image_url=?, image_url_2=?, rating=?, is_new=?, "
        "is_bestseller=?, short_specs=?, description=?, full_specs=?, sizes=?, colors=?, compare_at_price=? WHERE id=?",
        (p["name"], p["price"], p["category"], p["brand"], p["stock"], image, p["image_url_2"], p["rating"], p["is_new"],
         p["is_bestseller"], p["short_specs"], p["description"], p["full_specs"], p["sizes"], p["colors"],
         p["compare_at_price"], pid))
    db.commit()
    return jsonify({"message": "Product updated"})


@app.route("/admin/api/products/<int:pid>", methods=["DELETE"])
@admin_required
def admin_delete_product(pid):
    db = get_db()
    db.execute("DELETE FROM products WHERE id = ?", (pid,))  # order history keeps its own snapshot
    db.commit()
    return jsonify({"message": "Product deleted"})


# --- Admin: orders, stats, subscribers ------------------------------------------
@app.route("/admin/api/stats")
@admin_required
def admin_stats():
    db = get_db()
    one = lambda q: db.execute(q).fetchone()[0]
    return jsonify({
        "orders": one("SELECT COUNT(*) FROM orders"),
        "pending": one("SELECT COUNT(*) FROM orders WHERE status = 'pending'"),
        "revenue": round(one("SELECT COALESCE(SUM(total),0) FROM orders WHERE status != 'cancelled' AND (payment_method != 'paymob' OR payment_status = 'paid')"), 2),
        "products": one("SELECT COUNT(*) FROM products"),
        "low_stock": one("SELECT COUNT(*) FROM products WHERE stock <= 3"),
        "subscribers": one("SELECT COUNT(*) FROM subscribers"),
        "chat_conversations": one("SELECT COUNT(DISTINCT conversation_id) FROM chat_logs"),
    })


@app.route("/admin/api/orders")
@admin_required
def admin_orders():
    db = get_db()
    status = request.args.get("status", "")
    rows = db.execute("SELECT * FROM orders WHERE (? = '' OR status = ?) ORDER BY id DESC LIMIT 500",
                      (status, status)).fetchall()
    out = []
    for r in rows:
        d = {k: r[k] for k in r.keys() if k != "access_token"}
        d["items"] = [dict(i) for i in db.execute("SELECT name, unit_price, quantity FROM order_items WHERE order_id = ?", (r["id"],))]
        out.append(d)
    return jsonify(out)


@app.route("/admin/api/orders/<int:oid>", methods=["PATCH"])
@admin_required
def admin_update_order(oid):
    data = request.get_json(silent=True) or {}
    db = get_db()
    # Shipping fields can be updated independently from the existing order/payment state.
    if any(k in data for k in ("shipping_status", "carrier_name", "tracking_code")):
        shipping_status = data.get("shipping_status")
        carrier = clean(data.get("carrier_name"), 100) if "carrier_name" in data else None
        tracking = clean(data.get("tracking_code"), 100) if "tracking_code" in data else None
        if shipping_status is not None and shipping_status not in SHIPPING_STATUSES:
            raise ApiError("Invalid shipping status.")
        row = db.execute("SELECT id, order_number, shipping_status, carrier_name, tracking_code FROM orders WHERE id=?", (oid,)).fetchone()
        if not row: raise ApiError("Order not found.", 404)
        new_status = shipping_status or row["shipping_status"] or "preparing"
        new_carrier = carrier if carrier is not None else row["carrier_name"]
        new_tracking = tracking if tracking is not None else row["tracking_code"]
        changed = (new_status != row["shipping_status"] or new_carrier != row["carrier_name"] or new_tracking != row["tracking_code"])
        db.execute("UPDATE orders SET shipping_status=?, carrier_name=?, tracking_code=?, updated_at=? WHERE id=?",
                   (new_status,new_carrier,new_tracking,now_iso(),oid))
        if changed:
            label = SHIPPING_STATUSES[new_status]
            message = f"تحديث شحن الطلب {row['order_number']}: {label}. شركة الشحن: {new_carrier or 'لم تحدد'}. كود التتبع: {new_tracking or 'غير متاح'}."
            db.execute("INSERT INTO notifications(order_id,channel,message,status,created_at) VALUES(?,?,?,?,?)",
                       (oid,"in_app",message,"recorded",now_iso()))
        db.commit()
        return jsonify({"message":"Shipping details updated", "notification_recorded": bool(changed)})

    status = data.get("status")
    if status not in ORDER_STATUSES: raise ApiError("Invalid status.")
    try:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status, payment_method, payment_status FROM orders WHERE id = ?", (oid,)).fetchone()
        if not row:
            db.rollback(); raise ApiError("Order not found.", 404)
        old = row["status"]
        if (status == "cancelled" and old != "cancelled" and row["payment_method"] == "paymob" and row["payment_status"] == "paid"):
            db.rollback(); raise ApiError("This Paymob order is already paid. Process any refund in Paymob before cancelling it.", 409)
        items = db.execute("SELECT product_id, quantity FROM order_items WHERE order_id = ?", (oid,)).fetchall()
        if status == "cancelled" and old != "cancelled":
            for it in items:
                if it["product_id"] is not None: db.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (it["quantity"], it["product_id"]))
        elif old == "cancelled" and status != "cancelled":
            for it in items:
                if it["product_id"] is None: continue
                product = db.execute("SELECT stock, name FROM products WHERE id = ?", (it["product_id"],)).fetchone()
                if not product or product["stock"] < it["quantity"]:
                    db.rollback(); name = product["name"] if product else "A product in this order"
                    raise ApiError(f"Cannot reopen order: insufficient stock for {name}.", 409)
            for it in items:
                if it["product_id"] is not None: db.execute("UPDATE products SET stock = stock - ? WHERE id = ?", (it["quantity"], it["product_id"]))
        db.execute("UPDATE orders SET status = ?, updated_at = ? WHERE id = ?", (status, now_iso(), oid))
        db.commit()
    except Exception:
        if db.in_transaction: db.rollback()
        raise
    return jsonify({"message": "Order updated"})


@app.route("/admin/api/reports")
@admin_required
def admin_reports():
    db = get_db()
    daily = db.execute("SELECT substr(created_at,1,10) day, ROUND(SUM(total),2) sales FROM orders WHERE status!='cancelled' AND (payment_method!='paymob' OR payment_status='paid') GROUP BY substr(created_at,1,10) ORDER BY day DESC LIMIT 14").fetchall()
    best = db.execute("SELECT oi.name, SUM(oi.quantity) quantity FROM order_items oi JOIN orders o ON o.id=oi.order_id WHERE o.status!='cancelled' AND (o.payment_method!='paymob' OR o.payment_status='paid') GROUP BY oi.product_id,oi.name ORDER BY quantity DESC LIMIT 8").fetchall()
    return jsonify({"daily_sales":[dict(r) for r in reversed(daily)],"top_products":[dict(r) for r in best]})


@app.route("/admin/api/notifications")
@admin_required
def admin_notifications():
    rows = get_db().execute("SELECT n.id,n.message,n.status,n.created_at,o.order_number FROM notifications n JOIN orders o ON o.id=n.order_id ORDER BY n.id DESC LIMIT 100").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/admin/api/subscribers")
@admin_required
def admin_subscribers():
    rows = get_db().execute("SELECT email, created_at FROM subscribers ORDER BY id DESC").fetchall()
    return jsonify([dict(r) for r in rows])


def _safe_cell(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@") else s  # CSV formula-injection guard


@app.route("/admin/export/orders.csv")
@admin_required
def admin_export_orders():
    rows = get_db().execute("SELECT order_number, created_at, status, customer_name, phone, email, city, address, "
                            "payment_method, promo_code, subtotal, discount, shipping, total FROM orders ORDER BY id DESC").fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(rows[0].keys() if rows else ["order_number"])
    for r in rows:
        w.writerow([_safe_cell(v) for v in r])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=orders.csv"})


# --- Errors -------------------------------------------------------------------------
@app.errorhandler(404)
def not_found(_e):
    if request.path.startswith(("/api/", "/admin/api/")):
        return jsonify({"error": "Not found"}), 404
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@app.errorhandler(413)
def too_large(_e):
    return jsonify({"error": "File too large (max 6 MB)."}), 413


@app.errorhandler(500)
def server_error(_e):
    if request.path.startswith(("/api/", "/admin/api/")):
        return jsonify({"error": "Something went wrong. Please try again."}), 500
    return render_template("error.html", code=500, message="Something went wrong on our side."), 500


init_db()

if __name__ == "__main__":
    app.run(debug=env("FLASK_DEBUG", "0") == "1", host=env("HOST", "127.0.0.1"), port=int(env("PORT", "5000")))
