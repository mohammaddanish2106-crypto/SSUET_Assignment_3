import os
import ssl
import uuid
import io
import json
import re
import traceback
from datetime import datetime, timedelta, timezone, date
from decimal import Decimal
from functools import wraps

import bcrypt
import jwt
import qrcode
import mysql.connector
from flask import Flask, request, jsonify, send_file, send_from_directory, g
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv
from bleach import clean

from db import get_conn
from recommender import get_recommendations

load_dotenv()

# ── Custom JSON provider — handles Decimal, date, datetime, bytearray from MySQL
class SafeJSONProvider(DefaultJSONProvider):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        if isinstance(obj, (datetime, date)):
            return obj.isoformat()
        if isinstance(obj, (bytes, bytearray)):
            # TINYINT(1)/BOOLEAN comes back as bytearray in mysql-connector C-ext
            return bool(obj[0]) if obj else False
        return super().default(obj)

# ── Config ────────────────────────────────────────────────────────────────────
LOAN_DAYS      = int(os.getenv("LOAN_DAYS", 14))
FINE_PER_DAY   = float(os.getenv("FINE_PER_DAY", 20.0))
JWT_SECRET     = os.getenv("JWT_SECRET", "dev-secret-please-change")
JWT_ALGO       = "HS256"
JWT_EXP_HOURS  = 8

# Throttle limits (tunable via .env)
LIMIT_AUTH     = os.getenv("RATE_LIMIT_AUTH",    "10 per minute")   # login / signup
LIMIT_WRITE    = os.getenv("RATE_LIMIT_WRITE",   "30 per minute")   # issue / return / pay
LIMIT_READ     = os.getenv("RATE_LIMIT_READ",    "120 per minute")  # GET endpoints
LIMIT_GLOBAL   = os.getenv("RATE_LIMIT_GLOBAL",  "200 per minute")  # catch-all
LIMIT_DAY      = os.getenv("RATE_LIMIT_PER_DAY", "1000 per day")

# SSL cert paths (relative to this file)
BASE_DIR  = os.path.dirname(__file__)
CERT_FILE = os.path.join(BASE_DIR, "cert.pem")
KEY_FILE  = os.path.join(BASE_DIR, "key.pem")

HTTPS_PORT = int(os.getenv("HTTPS_PORT", 5443))
HTTP_PORT  = int(os.getenv("HTTP_PORT",  5000))

FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend"))
HTML_FOLDER  = os.path.join(FRONTEND_DIR, "HTML Files")

# ── App ───────────────────────────────────────────────────────────────────────
app = Flask(__name__, static_folder=None)
app.json_provider_class = SafeJSONProvider  # serialize Decimal/date/datetime
app.json = SafeJSONProvider(app)
CORS(app, resources={r"/api/*": {"origins": "*"}})

# ── API Throttling (Flask-Limiter) ────────────────────────────────────────────
# Global default: applied to every route unless overridden by @limiter.limit()
limiter = Limiter(
    key_func=get_remote_address,
    app=app,
    default_limits=[LIMIT_GLOBAL, LIMIT_DAY],
    storage_uri="memory://",
)

# ── Security Headers ──────────────────────────────────────────────────────────
@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"]    = "nosniff"
    response.headers["X-Frame-Options"]           = "DENY"
    response.headers["X-XSS-Protection"]          = "1; mode=block"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"]   = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; font-src 'self';"
    )
    response.headers["Referrer-Policy"]           = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"]             = "no-store"
    return response

# ═══════════════════════════════════════════════════════════════════════════════
# SQL INJECTION PREVENTION — input sanitization helpers
# Every user-supplied value goes through one of these before touching the DB.
# Actual DB queries ALWAYS use parameterized placeholders (%s), never f-strings.
# ═══════════════════════════════════════════════════════════════════════════════
ALLOWED_TAGS  = []    # strip all HTML tags
ALLOWED_ATTRS = {}

def sanitize_input(text, max_length=255):
    """Strip control chars, HTML tags, and truncate."""
    if not text or not isinstance(text, str):
        return ""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f]", "", text)  # control chars
    text = text.strip()[:max_length]
    return clean(text, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRS)

def sanitize_student_id(sid):
    """Only allow alphanumeric + dash + underscore, max 20 chars."""
    if not sid:
        return None
    if not re.match(r"^[A-Za-z0-9_-]+$", sid):
        return None
    return sid[:20]

def sanitize_email(email):
    """Validate RFC-style email format."""
    if not email:
        return None
    if not re.match(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$", email):
        return None
    return email[:100]

def sanitize_isbn(isbn):
    """Only digits, dashes, and X."""
    if not isbn:
        return None
    if not re.match(r"^[0-9X\-]{8,20}$", isbn):
        return None
    return isbn[:20]

def sanitize_int(val, min_val=1, max_val=9999):
    """Safe integer coercion with bounds check."""
    try:
        v = int(val)
        if v < min_val or v > max_val:
            return None
        return v
    except (TypeError, ValueError):
        return None

def sanitize_status(val, allowed):
    """Whitelist-based status validator."""
    return val if val in allowed else None

# ── Helpers ───────────────────────────────────────────────────────────────────
def json_err(msg, code=400):
    return jsonify({"success": False, "error": msg}), code

def get_client_ip():
    return (
        request.headers.get("X-Forwarded-For", request.remote_addr or "unknown")
        .split(",")[0]
        .strip()
    )

def get_user_agent():
    return (request.headers.get("User-Agent") or "")[:255]

# ── Activity Logger ───────────────────────────────────────────────────────────
def log_action(action, student_id=None, detail=None, status="success"):
    """Parameterized INSERT — immune to injection."""
    try:
        cn  = get_conn()
        cur = cn.cursor()
        detail_str = json.dumps(detail) if detail and not isinstance(detail, str) else detail
        cur.execute(
            """INSERT INTO activity_logs
               (student_id, action, detail, ip_address, user_agent, status)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (student_id, action, detail_str, get_client_ip(), get_user_agent(), status),
        )
        cn.commit()
        cur.close()
        cn.close()
    except Exception:
        pass  # never crash on logging failure

# ── DB-backed rate-limit check (secondary layer for custom endpoints) ─────────
def check_rate_limit(endpoint):
    """Returns True if within limit, False if throttled."""
    ip           = get_client_ip()
    now          = datetime.now()
    window_start = now - timedelta(minutes=1)
    try:
        cn  = get_conn()
        cur = cn.cursor(dictionary=True)
        # Parameterized — no injection possible
        cur.execute(
            "SELECT request_count, window_start FROM rate_limits "
            "WHERE ip_address=%s AND endpoint=%s",
            (ip, endpoint),
        )
        row = cur.fetchone()
        if row:
            if row["window_start"] < window_start:
                cur.execute(
                    "UPDATE rate_limits SET request_count=1, window_start=%s "
                    "WHERE ip_address=%s AND endpoint=%s",
                    (now, ip, endpoint),
                )
            elif row["request_count"] >= int(os.getenv("RATE_LIMIT_PER_MINUTE", 60)):
                cur.close(); cn.close()
                return False
            else:
                cur.execute(
                    "UPDATE rate_limits SET request_count=request_count+1 "
                    "WHERE ip_address=%s AND endpoint=%s",
                    (ip, endpoint),
                )
        else:
            cur.execute(
                "INSERT INTO rate_limits (ip_address, endpoint, request_count, window_start) "
                "VALUES (%s, %s, 1, %s)",
                (ip, endpoint, now),
            )
        cn.commit()
        cur.close(); cn.close()
        return True
    except Exception:
        return True  # fail open

def rate_limited(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not check_rate_limit(request.endpoint):
            log_action("RATE_LIMIT_HIT", detail={"endpoint": request.endpoint}, status="failure")
            return json_err("Too many requests. Please slow down.", 429)
        return fn(*a, **kw)
    return wrapper

# ── JWT Auth ──────────────────────────────────────────────────────────────────
def make_jwt(student_id, role_id):
    payload = {
        "sub": student_id,
        "role": role_id,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXP_HOURS),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)

def decode_jwt(token):
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])

def auth_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        raw = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
        if not raw:
            return json_err("Missing token", 401)
        try:
            payload = decode_jwt(raw)
        except jwt.ExpiredSignatureError:
            return json_err("Token expired. Please log in again.", 401)
        except jwt.InvalidTokenError:
            return json_err("Invalid token.", 401)

        cn  = get_conn()
        cur = cn.cursor(dictionary=True)
        try:
            # ── 1. Try student sessions first ─────────────────────────
            cur.execute(
                """SELECT s.* FROM sessions ss
                   JOIN students s ON s.student_id = ss.student_id
                   WHERE ss.token=%s AND ss.expires_at > NOW()""",
                (raw,),
            )
            row = cur.fetchone()

            if row:
                if row["status"] != "active":
                    return json_err("Account is not active.", 403)
                row["role_id"] = int(row["role_id"]) if row["role_id"] is not None else 1
                g.student = row
                g.token   = raw
                return fn(*a, **kw)

            # ── 2. Try admin sessions ─────────────────────────────────
            cur.execute(
                """SELECT a.* FROM admin_sessions ads
                   JOIN admins a ON a.admin_id = ads.admin_id
                   WHERE ads.token=%s AND ads.expires_at > NOW()""",
                (raw,),
            )
            adm_row = cur.fetchone()
        finally:
            cur.close(); cn.close()

        if not adm_row:
            return json_err("Session revoked or expired. Please log in again.", 401)

        is_active = adm_row.get("is_active", True)
        if isinstance(is_active, (bytes, bytearray)):
            is_active = bool(is_active[0])
        if not is_active:
            return json_err("Admin account is disabled.", 403)

        # Expose a student-like object so all downstream code works unchanged
        g.student = {
            "student_id":     adm_row["admin_id"],
            "full_name":      adm_row["full_name"],
            "email":          adm_row["email"],
            "department":     "Admin",
            "semester":       1,
            "enrollment_year": 2020,
            "status":         "active",
            "role_id":        2,          # 2 = admin
        }
        g.token = raw
        return fn(*a, **kw)
    return wrapper

def role_required(*allowed_roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            role_map     = {1: "student", 2: "admin", 3: "admin"}
            student_role = role_map.get(g.student.get("role_id"), "student")
            if student_role not in allowed_roles:
                return json_err("Insufficient permissions.", 403)
            return fn(*a, **kw)
        return wrapper
    return decorator

# ── Global error handler ──────────────────────────────────────────────────────
@app.errorhandler(Exception)
def handle_unexpected_error(e):
    tb = traceback.format_exc()
    app.logger.error(tb)
    print("\n[500 ERROR] ──────────────────────────────")
    print(tb)
    print("──────────────────────────────────────────\n")
    # In debug mode expose the message so the browser/console shows the real cause
    debug_mode = app.debug or os.getenv("FLASK_DEBUG", "").lower() in ("1", "true")
    msg = f"{type(e).__name__}: {e}" if debug_mode else "Internal server error."
    return jsonify({"success": False, "error": msg}), 500

@app.errorhandler(429)
def ratelimit_handler(e):
    return jsonify({"success": False, "error": "Too many requests. Please slow down."}), 429

# =============================================================================
# AUTH ENDPOINTS
# =============================================================================
@app.post("/api/auth/login")
@limiter.limit(LIMIT_AUTH)          # strict: 10/min per IP on login
def login():
    data = request.get_json(force=True) or {}
    sid  = sanitize_student_id((data.get("student_id") or "").strip())
    pwd  = (data.get("password") or "").encode()

    if not sid or not pwd:
        log_action("FAILED_LOGIN", detail={"reason": "missing_fields"}, status="failure")
        return json_err("student_id and password required")

    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    try:
        # ── 1. Check students table first ─────────────────────────────
        cur.execute("SELECT * FROM students WHERE student_id=%s", (sid,))
        stu = cur.fetchone()

        if stu:
            # Student / legacy-admin path (role_id in students table)
            stored_hash = stu["password_hash"]
            if isinstance(stored_hash, str):
                stored_hash = stored_hash.encode()
            if not bcrypt.checkpw(pwd, stored_hash):
                log_action("FAILED_LOGIN", student_id=sid,
                           detail={"reason": "bad_credentials"}, status="failure")
                return json_err("Invalid credentials", 401)
            if stu["status"] != "active":
                log_action("FAILED_LOGIN", student_id=sid,
                           detail={"reason": "account_inactive"}, status="failure")
                return json_err("Account is not active", 403)

            role_id_int = int(stu["role_id"]) if stu["role_id"] is not None else 1
            token  = make_jwt(sid, role_id_int)
            exp_at = datetime.now() + timedelta(hours=JWT_EXP_HOURS)
            cur.execute(
                "INSERT INTO sessions(token, student_id, expires_at, ip_address, user_agent) "
                "VALUES(%s,%s,%s,%s,%s)",
                (token, sid, exp_at, get_client_ip(), get_user_agent()),
            )
            cn.commit()
            role_map = {1: "student", 2: "admin", 3: "admin"}
            log_action("LOGIN", student_id=sid, detail={"ip": get_client_ip()})
            return jsonify({
                "success": True,
                "token":   token,
                "student": {
                    "id":         stu["student_id"],
                    "name":       stu["full_name"],
                    "department": stu["department"],
                    "semester":   stu["semester"],
                    "role":       role_map.get(role_id_int, "student"),
                },
            })

        # ── 2. Not in students — check admins table ───────────────────
        cur.execute("SELECT * FROM admins WHERE admin_id=%s", (sid,))
        adm = cur.fetchone()

        if not adm:
            log_action("FAILED_LOGIN", student_id=sid,
                       detail={"reason": "bad_credentials"}, status="failure")
            return json_err("Invalid credentials", 401)

        stored_hash = adm["password_hash"]
        if isinstance(stored_hash, str):
            stored_hash = stored_hash.encode()
        if not bcrypt.checkpw(pwd, stored_hash):
            log_action("FAILED_LOGIN", student_id=sid,
                       detail={"reason": "bad_credentials"}, status="failure")
            return json_err("Invalid credentials", 401)

        is_active = adm["is_active"]
        if isinstance(is_active, (bytes, bytearray)):
            is_active = bool(is_active[0])
        else:
            is_active = bool(is_active)
        if not is_active:
            log_action("FAILED_LOGIN", student_id=sid,
                       detail={"reason": "account_inactive"}, status="failure")
            return json_err("Admin account is disabled", 403)

        # Role_id 2 = admin for JWT
        token  = make_jwt(sid, 2)
        exp_at = datetime.now() + timedelta(hours=JWT_EXP_HOURS)
        # Store admin sessions in admin_sessions table (no FK to students)
        cur.execute(
            "INSERT INTO admin_sessions(token, admin_id, expires_at, ip_address, user_agent) "
            "VALUES(%s,%s,%s,%s,%s)",
            (token, sid, exp_at, get_client_ip(), get_user_agent()),
        )
        # Update last_login
        cur.execute("UPDATE admins SET last_login=NOW() WHERE admin_id=%s", (sid,))
        cn.commit()
        log_action("LOGIN", student_id=sid, detail={"ip": get_client_ip(), "type": "admin"})
        return jsonify({
            "success": True,
            "token":   token,
            "student": {           # keep same key name so frontend works unchanged
                "id":         adm["admin_id"],
                "name":       adm["full_name"],
                "department": "Admin",
                "semester":   1,
                "role":       "admin",
            },
        })
    except Exception:
        cn.rollback()
        raise
    finally:
        cur.close(); cn.close()


@app.route("/api/auth/signup", methods=["POST"])
@limiter.limit(LIMIT_AUTH)          # strict: 10/min per IP on signup
def signup():
    data       = request.get_json(force=True) or {}
    name       = sanitize_input((data.get("name")       or "").strip(), 100)
    student_id = sanitize_student_id((data.get("student_id") or "").strip())
    email      = sanitize_email((data.get("email")      or "").strip())
    password   = data.get("password")
    semester   = sanitize_int(data.get("semester"), 1, 8) or 1

    if not name or not student_id or not email or not password:
        return json_err("All fields are required")
    if len(password) < 8:
        return json_err("Password must be at least 8 characters")

    department      = "CS&IT"
    enrollment_year = datetime.now().year
    if "-" in student_id:
        parts  = student_id.split("-")
        prefix = parts[0].strip().upper()
        if prefix in ["CS", "SE", "IT", "CE", "EE"]:
            department = prefix
        if len(parts) >= 2 and parts[1].isdigit():
            enrollment_year = int(parts[1])

    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    try:
        cur.execute("SELECT student_id FROM students WHERE student_id=%s", (student_id,))
        if cur.fetchone():
            return json_err("Student ID already registered", 409)
        cur.execute("SELECT student_id FROM students WHERE email=%s", (email,))
        if cur.fetchone():
            return json_err("Email already registered", 409)
        cur.execute(
            """INSERT INTO students
               (student_id, full_name, email, password_hash,
                department, enrollment_year, semester, role_id, status)
               VALUES (%s,%s,%s,%s,%s,%s,%s,1,'active')""",
            (student_id, name, email, pw_hash,
             department, enrollment_year, semester),
        )
        cn.commit()
        log_action("SIGNUP", student_id=student_id, detail={"email": email})
        return jsonify({"success": True, "message": "Signup successful"}), 201
    except mysql.connector.IntegrityError as e:
        cn.rollback()
        err_msg = str(e).lower()
        if "email" in err_msg:
            return json_err("Email already registered", 409)
        if "student_id" in err_msg or "primary" in err_msg:
            return json_err("Student ID already registered", 409)
        return json_err(f"Registration failed: {e}", 409)
    except mysql.connector.Error as e:
        cn.rollback()
        return json_err(f"Database error: {e}", 500)
    finally:
        cur.close(); cn.close()


@app.post("/api/auth/logout")
@auth_required
def logout():
    cn  = get_conn()
    cur = cn.cursor()
    # Delete from both tables — only one will have a matching row
    cur.execute("DELETE FROM sessions WHERE token=%s", (g.token,))
    cur.execute("DELETE FROM admin_sessions WHERE token=%s", (g.token,))
    cn.commit(); cur.close(); cn.close()
    log_action("LOGOUT", student_id=g.student["student_id"])
    return jsonify({"success": True})

# =============================================================================
# BOOKS / QR
# =============================================================================
@app.get("/api/books")
@auth_required
@limiter.limit(LIMIT_READ)
def list_books():
    # All filter values go through sanitization before being used as parameters
    branch_id = sanitize_int(request.args.get("branch_id"), 1, 9999)
    category  = sanitize_input(request.args.get("category", ""), 80) or None
    search    = sanitize_input(request.args.get("search", ""), 100)

    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    sql = """SELECT b.book_id, b.isbn, b.title, b.author, b.category,
                    b.shelf_location, b.qr_code, b.is_available,
                    br.name AS branch_name
             FROM books b JOIN branches br ON br.branch_id = b.branch_id
             WHERE 1=1"""
    params = []
    if branch_id:
        sql += " AND b.branch_id=%s"; params.append(branch_id)
    if category:
        sql += " AND b.category=%s"; params.append(category)
    if search:
        sql += " AND (b.title LIKE %s OR b.author LIKE %s OR b.isbn LIKE %s)"
        like = f"%{search}%"; params.extend([like, like, like])
    sql += " ORDER BY b.title"

    cur.execute(sql, params)
    rows = cur.fetchall(); cur.close(); cn.close()
    # Normalize is_available — mysql-connector C-ext returns TINYINT(1) as bytearray
    for row in rows:
        row["is_available"] = bool(row["is_available"])
    return jsonify({"success": True, "books": rows})


@app.get("/api/books/<int:book_id>/qr.png")
def book_qr(book_id):
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute("SELECT qr_code, title FROM books WHERE book_id=%s", (book_id,))
    b = cur.fetchone(); cur.close(); cn.close()
    if not b:
        return json_err("Book not found", 404)
    img = qrcode.make(b["qr_code"])
    buf = io.BytesIO(); img.save(buf, format="PNG"); buf.seek(0)
    return send_file(buf, mimetype="image/png",
                     download_name=f"book_{book_id}_qr.png")


@app.get("/api/books/categories")
@auth_required
@limiter.limit(LIMIT_READ)
def book_categories():
    cn  = get_conn()
    cur = cn.cursor()
    cur.execute("SELECT DISTINCT category FROM books ORDER BY category")
    cats = [r[0] for r in cur.fetchall()]
    cur.close(); cn.close()
    return jsonify({"success": True, "categories": cats})


# Admin: add book
@app.post("/api/admin/books")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_WRITE)
def add_book():
    data = request.get_json(force=True) or {}

    # ── SQL injection prevention: sanitize every field ──
    isbn      = sanitize_isbn((data.get("isbn") or "").strip())
    title     = sanitize_input((data.get("title") or "").strip(), 200)
    author    = sanitize_input((data.get("author") or "").strip(), 150)
    category  = sanitize_input((data.get("category") or "").strip(), 80)
    qr_code   = sanitize_input((data.get("qr_code") or "").strip(), 64)
    shelf_loc = sanitize_input((data.get("shelf_location") or "").strip(), 40) or None
    branch_id = sanitize_int(data.get("branch_id"), 1, 9999) or 1

    if not isbn:
        return json_err("isbn is required and must be a valid ISBN format")
    for field, val in [("title", title), ("author", author),
                        ("category", category), ("qr_code", qr_code)]:
        if not val:
            return json_err(f"{field} is required")

    cn  = get_conn()
    cur = cn.cursor()
    try:
        cur.execute(
            """INSERT INTO books
               (isbn, title, author, category, shelf_location, qr_code, branch_id)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (isbn, title, author, category, shelf_loc, qr_code, branch_id),
        )
        cn.commit()
        log_action("BOOK_ADD", student_id=g.student["student_id"],
                   detail={"title": title})
        return jsonify({"success": True, "book_id": cur.lastrowid}), 201
    except mysql.connector.IntegrityError:
        cn.rollback()
        return json_err("QR code already exists", 409)
    finally:
        cur.close(); cn.close()


@app.delete("/api/admin/books/<int:book_id>")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_WRITE)
def delete_book(book_id):
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute("SELECT is_available FROM books WHERE book_id=%s", (book_id,))
    b = cur.fetchone()
    if not b:
        cur.close(); cn.close()
        return json_err("Book not found", 404)
    if not b["is_available"]:
        cur.close(); cn.close()
        return json_err("Cannot delete a currently issued book", 409)
    try:
        cur.execute("DELETE FROM books WHERE book_id=%s", (book_id,))
        cn.commit()
        log_action("BOOK_DELETE", student_id=g.student["student_id"],
                   detail={"book_id": book_id})
        return jsonify({"success": True})
    except mysql.connector.IntegrityError:
        cn.rollback()
        return json_err("Cannot delete book: it is referenced in transaction history", 409)
    finally:
        cur.close(); cn.close()

# =============================================================================
# ISSUE / RETURN
# =============================================================================
@app.post("/api/issue")
@auth_required
@limiter.limit(LIMIT_WRITE)
def issue_book():
    data = request.get_json(force=True) or {}
    qr   = sanitize_input((data.get("qr_code") or "").strip(), 64)
    if not qr:
        return json_err("qr_code is required")

    sid = g.student["student_id"]
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    try:
        cn.start_transaction()
        cur.execute(
            "SELECT student_id FROM students WHERE student_id=%s FOR UPDATE", (sid,)
        )
        cur.fetchone()

        cur.execute(
            "SELECT COUNT(*) AS c FROM transactions "
            "WHERE student_id=%s AND status='issued'",
            (sid,),
        )
        if cur.fetchone()["c"] >= 3:
            cn.rollback()
            log_action("BOOK_ISSUE", student_id=sid,
                       detail={"reason": "borrow_limit"}, status="failure")
            return json_err("Borrow limit reached (max 3 books)", 409)

        cur.execute("SELECT * FROM books WHERE qr_code=%s FOR UPDATE", (qr,))
        book = cur.fetchone()
        if not book:
            cn.rollback()
            log_action("BOOK_ISSUE", student_id=sid,
                       detail={"qr": qr, "reason": "not_found"}, status="failure")
            return json_err("Unknown QR code / book not found", 404)
        if not book["is_available"]:
            cn.rollback()
            log_action("BOOK_ISSUE", student_id=sid,
                       detail={"book_id": book["book_id"], "reason": "unavailable"},
                       status="failure")
            return json_err("Book is currently issued to another student", 409)

        txn_id    = "TXN-" + uuid.uuid4().hex[:16].upper()
        issue_dt  = datetime.now()
        due_dt    = issue_dt + timedelta(days=LOAN_DAYS)
        branch_id = book.get("branch_id", 1)
        cur.execute(
            """INSERT INTO transactions
               (transaction_id, student_id, book_id, branch_id,
                issue_date, due_date, status)
               VALUES (%s,%s,%s,%s,%s,%s,'issued')""",
            (txn_id, sid, book["book_id"], branch_id, issue_dt, due_dt),
        )
        cur.execute(
            "INSERT INTO notifications (student_id, title, message, type) "
            "VALUES (%s,'Book Issued',%s,'info')",
            (sid, f"You issued '{book['title']}'. Return by {due_dt.strftime('%Y-%m-%d')}."),
        )
        cn.commit()
        log_action("BOOK_ISSUE", student_id=sid,
                   detail={"transaction_id": txn_id,
                           "book_id": book["book_id"], "title": book["title"]})
        return jsonify({
            "success":        True,
            "transaction_id": txn_id,
            "book": {"id": book["book_id"], "title": book["title"],
                     "author": book["author"]},
            "issue_date": issue_dt.isoformat(),
            "due_date":   due_dt.isoformat(),
        })
    except mysql.connector.Error as e:
        cn.rollback()
        log_action("BOOK_ISSUE", student_id=sid,
                   detail={"error": str(e)}, status="failure")
        return json_err(str(e), 400)
    finally:
        cur.close(); cn.close()


@app.post("/api/return")
@auth_required
@limiter.limit(LIMIT_WRITE)
def return_book():
    data = request.get_json(force=True) or {}
    # transaction_id format: "TXN-<16 hex>" — sanitize before using
    txn = sanitize_input((data.get("transaction_id") or "").strip(), 32)
    if not txn:
        return json_err("transaction_id is required")

    sid = g.student["student_id"]
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    try:
        cn.start_transaction()
        cur.execute(
            "SELECT t.*, b.title FROM transactions t "
            "JOIN books b ON t.book_id=b.book_id "
            "WHERE t.transaction_id=%s FOR UPDATE",
            (txn,),
        )
        t = cur.fetchone()
        if not t or t["student_id"] != sid:
            cn.rollback()
            return json_err("Transaction not found", 404)
        if t["status"] in ("returned", "overdue"):
            cn.rollback()
            return json_err("Already returned", 409)

        now         = datetime.now()
        fine_amount = 0.0
        is_overdue  = now > t["due_date"]

        if is_overdue:
            days_late   = (now - t["due_date"]).days + 1
            fine_amount = days_late * FINE_PER_DAY
            cur.execute(
                "INSERT INTO fines (transaction_id, student_id, amount, status) "
                "VALUES (%s,%s,%s,'unpaid')",
                (txn, sid, fine_amount),
            )
            cur.execute(
                "INSERT INTO notifications (student_id, title, message, type) "
                "VALUES (%s,'Overdue Return Fine',%s,'critical')",
                (sid, f"'{t['title']}' returned late. Fine: Rs. {fine_amount:.2f}"),
            )
            log_action("BOOK_RETURN", student_id=sid,
                       detail={"transaction_id": txn,
                               "fine": fine_amount, "overdue": True})
        else:
            cur.execute(
                "INSERT INTO notifications (student_id, title, message, type) "
                "VALUES (%s,'Book Returned',%s,'info')",
                (sid, f"Thank you for returning '{t['title']}' on time."),
            )
            log_action("BOOK_RETURN", student_id=sid,
                       detail={"transaction_id": txn, "fine": 0, "overdue": False})

        final_status = "overdue" if is_overdue else "returned"
        cur.execute(
            "UPDATE transactions SET status=%s, return_date=%s "
            "WHERE transaction_id=%s",
            (final_status, now, txn),
        )
        cn.commit()
        return jsonify({"success": True, "fine_generated": fine_amount})
    except mysql.connector.Error as e:
        cn.rollback()
        return json_err(str(e), 500)
    finally:
        cur.close(); cn.close()

# =============================================================================
# FINES
# =============================================================================
@app.get("/api/my/fines")
@auth_required
@limiter.limit(LIMIT_READ)
def my_fines():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute(
        """SELECT f.fine_id, b.title, f.amount, f.status, f.created_at, f.paid_at
           FROM fines f
           JOIN transactions t ON f.transaction_id=t.transaction_id
           JOIN books b ON t.book_id=b.book_id
           WHERE f.student_id=%s ORDER BY f.created_at DESC""",
        (g.student["student_id"],),
    )
    rows = cur.fetchall(); cur.close(); cn.close()
    return jsonify({"success": True, "fines": rows})


@app.post("/api/fines/pay")
@auth_required
@limiter.limit(LIMIT_WRITE)
def pay_fine():
    data    = request.get_json(force=True) or {}
    fine_id = sanitize_int(data.get("fine_id"), 1, 2147483647)
    if not fine_id:
        return json_err("fine_id is required and must be a positive integer")

    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    try:
        cn.start_transaction()
        cur.execute(
            "SELECT * FROM fines WHERE fine_id=%s AND student_id=%s FOR UPDATE",
            (fine_id, g.student["student_id"]),
        )
        fine = cur.fetchone()
        if not fine:
            cn.rollback(); return json_err("Fine not found", 404)
        if fine["status"] == "paid":
            cn.rollback(); return json_err("Fine already paid", 409)
        cur.execute(
            "UPDATE fines SET status='paid', paid_at=NOW() WHERE fine_id=%s",
            (fine_id,),
        )
        cur.execute(
            "UPDATE transactions SET status='returned' WHERE transaction_id=%s",
            (fine["transaction_id"],),
        )
        cn.commit()
        log_action("FINE_PAYMENT", student_id=g.student["student_id"],
                   detail={"fine_id": fine_id, "amount": float(fine["amount"])})
        return jsonify({"success": True, "message": "Payment successful"})
    except mysql.connector.Error as e:
        cn.rollback(); return json_err(str(e), 500)
    finally:
        cur.close(); cn.close()

# =============================================================================
# NOTIFICATIONS
# =============================================================================
@app.get("/api/my/notifications")
@auth_required
@limiter.limit(LIMIT_READ)
def my_notifications():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute(
        """SELECT notification_id, title, message, type, is_read, created_at
           FROM notifications WHERE student_id=%s ORDER BY created_at DESC""",
        (g.student["student_id"],),
    )
    rows = cur.fetchall(); cur.close(); cn.close()
    return jsonify({"success": True, "notifications": rows})


@app.post("/api/my/notifications/read")
@auth_required
def mark_notifications_read():
    cn  = get_conn()
    cur = cn.cursor()
    cur.execute(
        "UPDATE notifications SET is_read=TRUE WHERE student_id=%s",
        (g.student["student_id"],),
    )
    cn.commit(); cur.close(); cn.close()
    return jsonify({"success": True})

# =============================================================================
# MY BOOKS / HISTORY
# =============================================================================
@app.get("/api/my/active")
@auth_required
@limiter.limit(LIMIT_READ)
def my_active():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute(
        """SELECT t.transaction_id, b.book_id, b.title, b.author,
                  t.issue_date, t.due_date,
                  (t.due_date < NOW()) AS is_overdue,
                  br.name AS branch_name
           FROM transactions t
           JOIN books b  ON b.book_id    = t.book_id
           JOIN branches br ON br.branch_id = t.branch_id
           WHERE t.student_id=%s AND t.status='issued'
           ORDER BY t.issue_date DESC""",
        (g.student["student_id"],),
    )
    rows = cur.fetchall(); cur.close(); cn.close()
    for row in rows:
        row["is_overdue"] = bool(row["is_overdue"])
    return jsonify({"success": True, "loans": rows})

@app.get("/api/my/history")
@auth_required
@limiter.limit(LIMIT_READ)
def my_history():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute(
        """SELECT t.transaction_id, b.title, b.author,
                  t.issue_date, t.due_date, t.return_date, t.status
           FROM transactions t JOIN books b ON b.book_id=t.book_id
           WHERE t.student_id=%s ORDER BY t.issue_date DESC""",
        (g.student["student_id"],),
    )
    rows = cur.fetchall(); cur.close(); cn.close()
    return jsonify({"success": True, "history": rows})

# =============================================================================
# AI RECOMMENDATIONS
# =============================================================================
@app.get("/api/my/recommendations")
@auth_required
@limiter.limit(LIMIT_READ)
def my_recommendations():
    student = g.student
    recs = get_recommendations(
        student_id=student["student_id"],
        department=student.get("department", "CS&IT"),
        semester=student.get("semester", 1),
    )
    return jsonify({"success": True, "recommendations": recs})

# =============================================================================
# BRANCHES
# =============================================================================
@app.get("/api/branches")
@auth_required
@limiter.limit(LIMIT_READ)
def list_branches():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute("SELECT * FROM branches ORDER BY branch_id")
    rows = cur.fetchall(); cur.close(); cn.close()
    return jsonify({"success": True, "branches": rows})

# =============================================================================
# PUBLIC STATS
# =============================================================================
@app.get("/api/stats")
@auth_required
@limiter.limit(LIMIT_READ)
def public_stats():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)

    cur.execute(
        """SELECT s.full_name, s.department,
                  COUNT(t.transaction_id) AS total_borrows
           FROM students s
           JOIN transactions t ON t.student_id = s.student_id
           GROUP BY s.student_id, s.full_name, s.department
           ORDER BY total_borrows DESC LIMIT 5"""
    )
    most_active = cur.fetchall()

    cur.execute(
        """SELECT b.title, b.author, b.category,
                  COUNT(t.transaction_id) AS borrow_count
           FROM books b
           JOIN transactions t ON t.book_id = b.book_id
           GROUP BY b.book_id, b.title, b.author, b.category
           ORDER BY borrow_count DESC LIMIT 8"""
    )
    popular_books = cur.fetchall()

    cur.execute(
        """SELECT HOUR(issue_date) AS hour_of_day, COUNT(*) AS issue_count
           FROM transactions
           GROUP BY HOUR(issue_date)
           ORDER BY issue_count DESC LIMIT 6"""
    )
    peak_hours = cur.fetchall()

    cur.execute(
        """SELECT DATE_FORMAT(created_at, '%b %Y') AS month,
                  COUNT(*) AS fines_issued,
                  COALESCE(SUM(amount), 0) AS total_amount,
                  COALESCE(SUM(CASE WHEN status='paid' THEN amount ELSE 0 END), 0) AS collected
           FROM fines
           GROUP BY DATE_FORMAT(created_at, '%Y-%m')
           ORDER BY MIN(created_at) DESC LIMIT 6"""
    )
    fine_trends = cur.fetchall()
    for r in fine_trends:
        r["total_amount"] = float(r["total_amount"])
        r["collected"]    = float(r["collected"])

    cur.execute(
        """SELECT s.department,
                  COUNT(DISTINCT s.student_id) AS total_students,
                  COUNT(t.transaction_id)       AS total_borrows,
                  COALESCE(SUM(f.amount), 0)    AS total_fines
           FROM students s
           LEFT JOIN transactions t ON t.student_id = s.student_id
           LEFT JOIN fines f        ON f.student_id  = s.student_id
           GROUP BY s.department
           ORDER BY total_borrows DESC"""
    )
    dept_stats = cur.fetchall()
    for r in dept_stats:
        r["total_fines"] = float(r["total_fines"])

    cur.close(); cn.close()
    return jsonify({
        "success":       True,
        "most_active":   most_active,
        "popular_books": popular_books,
        "peak_hours":    peak_hours,
        "fine_trends":   fine_trends,
        "dept_stats":    dept_stats,
    })

# =============================================================================
# ADMIN — METRICS & ANALYTICS
# =============================================================================
@app.get("/api/admin/metrics")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_READ)
def admin_metrics():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)

    cur.execute("SELECT * FROM v_admin_metrics")
    m = cur.fetchone()

    cur.execute(
        "SELECT COUNT(DISTINCT student_id) AS c FROM transactions WHERE status='issued'"
    )
    active_borrowers = cur.fetchone()["c"]

    cur.execute("SELECT COALESCE(SUM(amount),0) AS c FROM fines WHERE status='paid'")
    fines_collected = float(cur.fetchone()["c"])

    cur.execute(
        """SELECT t.student_id, s.full_name, b.title,
                  GREATEST(DATEDIFF(NOW(), t.due_date),0) AS days_overdue
           FROM transactions t
           JOIN students s ON s.student_id=t.student_id
           JOIN books b ON b.book_id=t.book_id
           WHERE t.status='issued' AND t.due_date < NOW()
           ORDER BY days_overdue DESC LIMIT 20"""
    )
    defaulters = cur.fetchall()

    cur.execute(
        """SELECT DATE(issue_date) AS tx_date, COUNT(*) AS tx_count
           FROM transactions
           GROUP BY DATE(issue_date)
           ORDER BY tx_date DESC LIMIT 14"""
    )
    daily_tx = cur.fetchall()
    for row in daily_tx:
        if row.get("tx_date"):
            row["tx_date"] = row["tx_date"].isoformat()

    cur.execute(
        """SELECT b.title, COUNT(*) AS count
           FROM transactions t JOIN books b ON b.book_id=t.book_id
           GROUP BY b.book_id, b.title ORDER BY count DESC LIMIT 10"""
    )
    most_borrowed = cur.fetchall()

    cur.execute("SELECT * FROM v_dept_stats")
    dept_stats = cur.fetchall()
    for r in dept_stats:
        r["total_fines"] = float(r.get("total_fines") or 0)

    cur.execute("SELECT * FROM v_peak_hours LIMIT 24")
    peak_hours = cur.fetchall()

    cur.execute("SELECT * FROM v_fine_trends LIMIT 12")
    fine_trends = cur.fetchall()
    for r in fine_trends:
        r["total_amount"] = float(r.get("total_amount") or 0)
        r["collected"]    = float(r.get("collected")    or 0)

    cur.execute("SELECT * FROM v_most_active_students LIMIT 10")
    most_active = cur.fetchall()
    for r in most_active:
        r["total_fines_generated"] = float(r.get("total_fines_generated") or 0)

    cur.execute(
        """SELECT br.name, COUNT(t.transaction_id) AS total_issued
           FROM transactions t JOIN branches br ON br.branch_id=t.branch_id
           GROUP BY br.branch_id, br.name ORDER BY total_issued DESC"""
    )
    branch_stats = cur.fetchall()
    cur.close(); cn.close()

    total_books  = m["total_books"]  or 0
    books_issued = m["books_issued"] or 0
    return jsonify({
        "success": True,
        "summary": {
            "total_issued":     books_issued,
            "overdue_books":    m["overdue_loans"]       or 0,
            "active_borrowers": active_borrowers,
            "active_students":  m["active_students"]     or 0,
            "logs_today":       m["logs_today"]          or 0,
            "fine_summary": {
                "outstanding": float(m["total_pending_fines"] or 0),
                "collected":   fines_collected,
            },
            "active_inventory": {
                "total":     total_books,
                "available": total_books - books_issued,
                "borrowed":  books_issued,
            },
        },
        "defaulters":           defaulters,
        "daily_transactions":   daily_tx,
        "most_borrowed":        most_borrowed,
        "dept_stats":           dept_stats,
        "peak_hours":           peak_hours,
        "fine_trends":          fine_trends,
        "most_active_students": most_active,
        "branch_stats":         branch_stats,
    })


@app.get("/api/admin/activities")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_READ)
def admin_activities():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute(
        """SELECT t.transaction_id, s.full_name, b.title, t.status, t.issue_date
           FROM transactions t
           JOIN students s ON t.student_id=s.student_id
           JOIN books b ON t.book_id=b.book_id
           ORDER BY t.issue_date DESC LIMIT 20"""
    )
    rows = cur.fetchall(); cur.close(); cn.close()
    return jsonify({"success": True, "activities": rows})


@app.get("/api/admin/logs")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_READ)
def admin_logs():
    page     = sanitize_int(request.args.get("page"),     1, 9999) or 1
    per_page = sanitize_int(request.args.get("per_page"), 1, 200)  or 50
    action   = sanitize_input(request.args.get("action", ""), 50) or None
    offset   = (page - 1) * per_page

    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    sql    = "SELECT * FROM activity_logs WHERE 1=1"
    params = []
    if action:
        sql += " AND action=%s"; params.append(action)
    sql += " ORDER BY created_at DESC LIMIT %s OFFSET %s"
    params.extend([per_page, offset])
    cur.execute(sql, params)
    logs = cur.fetchall()

    cur.execute(
        "SELECT COUNT(*) AS c FROM activity_logs" +
        (" WHERE action=%s" if action else ""),
        [action] if action else [],
    )
    total = cur.fetchone()["c"]
    cur.close(); cn.close()
    return jsonify({"success": True, "logs": logs, "total": total, "page": page})


@app.get("/api/admin/students")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_READ)
def admin_students():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute(
        """SELECT s.student_id, s.full_name, s.email, s.department,
                  s.enrollment_year, s.semester, s.status, r.role_name,
                  COUNT(t.transaction_id) AS total_borrows
           FROM students s
           LEFT JOIN transactions t ON t.student_id=s.student_id
           JOIN roles r ON r.role_id=s.role_id
           GROUP BY s.student_id ORDER BY s.student_id"""
    )
    rows = cur.fetchall(); cur.close(); cn.close()
    return jsonify({"success": True, "students": rows})


@app.patch("/api/admin/students/<student_id>")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_WRITE)
def update_student_status(student_id):
    # Sanitize the URL param too
    student_id = sanitize_student_id(student_id)
    if not student_id:
        return json_err("Invalid student_id format", 400)

    data   = request.get_json(force=True) or {}
    valid  = ["active", "inactive", "suspended", "graduated"]
    status = sanitize_status(data.get("status"), valid)
    if not status:
        return json_err(f"status must be one of: {valid}")

    cn  = get_conn()
    cur = cn.cursor()
    cur.execute(
        "UPDATE students SET status=%s WHERE student_id=%s",
        (status, student_id),
    )
    if cur.rowcount == 0:
        cur.close(); cn.close()
        return json_err("Student not found", 404)
    cn.commit(); cur.close(); cn.close()
    log_action("STUDENT_STATUS_UPDATE", student_id=g.student["student_id"],
               detail={"target": student_id, "new_status": status})
    return jsonify({"success": True})

# =============================================================================
# ADMIN — ADMIN ACCOUNT MANAGEMENT
# =============================================================================
@app.get("/api/admin/admins")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_READ)
def list_admins():
    cn  = get_conn()
    cur = cn.cursor(dictionary=True)
    cur.execute(
        """SELECT admin_id, full_name, email, phone, admin_role,
                  is_active, last_login, created_at
           FROM admins ORDER BY admin_id"""
    )
    rows = cur.fetchall()
    cur.close(); cn.close()
    for r in rows:
        r["is_active"] = bool(r["is_active"])
    return jsonify({"success": True, "admins": rows})


@app.post("/api/admin/admins")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_WRITE)
def create_admin():
    data      = request.get_json(force=True) or {}
    admin_id  = sanitize_student_id((data.get("admin_id") or "").strip())
    name      = sanitize_input((data.get("full_name") or "").strip(), 120)
    email     = sanitize_email((data.get("email") or "").strip())
    password  = data.get("password") or ""
    phone     = sanitize_input((data.get("phone") or "").strip(), 20) or None
    valid_roles = ["super_admin", "librarian", "staff"]
    role      = sanitize_status(data.get("admin_role"), valid_roles) or "librarian"

    if not admin_id:
        return json_err("admin_id is required (letters, numbers, dashes only, max 20 chars)")
    if not name:
        return json_err("full_name is required")
    if not email:
        return json_err("A valid email is required")
    if len(password) < 8:
        return json_err("Password must be at least 8 characters")

    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    cn  = get_conn()
    cur = cn.cursor()
    try:
        cur.execute(
            """INSERT INTO admins (admin_id, full_name, email, password_hash, phone, admin_role)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (admin_id, name, email, pw_hash, phone, role),
        )
        cn.commit()
        log_action("ADMIN_CREATE", student_id=g.student["student_id"],
                   detail={"new_admin": admin_id})
        return jsonify({"success": True, "admin_id": admin_id}), 201
    except mysql.connector.IntegrityError as e:
        cn.rollback()
        err = str(e).lower()
        if "email" in err:
            return json_err("Email already in use", 409)
        if "primary" in err or "admin_id" in err:
            return json_err("Admin ID already exists", 409)
        return json_err(f"Could not create admin: {e}", 409)
    finally:
        cur.close(); cn.close()


@app.patch("/api/admin/admins/<admin_id>")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_WRITE)
def update_admin(admin_id):
    admin_id = sanitize_student_id(admin_id)
    if not admin_id:
        return json_err("Invalid admin_id format", 400)

    data = request.get_json(force=True) or {}
    fields, params = [], []

    if "full_name" in data:
        v = sanitize_input((data["full_name"] or "").strip(), 120)
        if not v: return json_err("full_name cannot be empty")
        fields.append("full_name=%s"); params.append(v)

    if "email" in data:
        v = sanitize_email((data["email"] or "").strip())
        if not v: return json_err("Invalid email format")
        fields.append("email=%s"); params.append(v)

    if "phone" in data:
        v = sanitize_input((data["phone"] or "").strip(), 20) or None
        fields.append("phone=%s"); params.append(v)

    if "admin_role" in data:
        v = sanitize_status(data["admin_role"], ["super_admin", "librarian", "staff"])
        if not v: return json_err("admin_role must be super_admin, librarian, or staff")
        fields.append("admin_role=%s"); params.append(v)

    if "is_active" in data:
        fields.append("is_active=%s"); params.append(bool(data["is_active"]))

    if "password" in data:
        pwd = data["password"] or ""
        if len(pwd) < 8: return json_err("Password must be at least 8 characters")
        fields.append("password_hash=%s")
        params.append(bcrypt.hashpw(pwd.encode(), bcrypt.gensalt()).decode())

    if not fields:
        return json_err("Nothing to update", 400)

    params.append(admin_id)
    cn  = get_conn()
    cur = cn.cursor()
    try:
        cur.execute(f"UPDATE admins SET {', '.join(fields)} WHERE admin_id=%s", params)
        if cur.rowcount == 0:
            cur.close(); cn.close()
            return json_err("Admin not found", 404)
        cn.commit()
        log_action("ADMIN_UPDATE", student_id=g.student["student_id"],
                   detail={"target": admin_id, "fields": list(data.keys())})
        return jsonify({"success": True})
    except mysql.connector.IntegrityError as e:
        cn.rollback()
        return json_err(f"Update failed: {e}", 409)
    finally:
        cur.close(); cn.close()


@app.delete("/api/admin/admins/<admin_id>")
@auth_required
@role_required("admin")
@limiter.limit(LIMIT_WRITE)
def delete_admin(admin_id):
    admin_id = sanitize_student_id(admin_id)
    if not admin_id:
        return json_err("Invalid admin_id format", 400)
    # Prevent self-deletion (g.student is the logged-in account from students table)
    # We just block deleting the seeded ADMIN-001 as a safeguard
    if admin_id == "ADMIN-001":
        return json_err("Cannot delete the primary system admin", 403)
    cn  = get_conn()
    cur = cn.cursor()
    cur.execute("DELETE FROM admins WHERE admin_id=%s", (admin_id,))
    if cur.rowcount == 0:
        cur.close(); cn.close()
        return json_err("Admin not found", 404)
    cn.commit(); cur.close(); cn.close()
    log_action("ADMIN_DELETE", student_id=g.student["student_id"],
               detail={"deleted_admin": admin_id})
    return jsonify({"success": True})


@app.get("/")
def root():
    return send_from_directory(HTML_FOLDER, "signup.html")

@app.get("/signup.html")
def signup_page():
    return send_from_directory(HTML_FOLDER, "signup.html")

@app.get("/login")
@app.get("/login.html")
@app.get("/index.html")
def login_page():
    return send_from_directory(HTML_FOLDER, "index.html")

# Explicit routes for every HTML page so there's no ambiguity
@app.get("/dashboard.html")
def dashboard_page():
    return send_from_directory(HTML_FOLDER, "dashboard.html")

@app.get("/admin.html")
def admin_page():
    return send_from_directory(HTML_FOLDER, "admin.html")

@app.get("/books.html")
def books_page():
    return send_from_directory(HTML_FOLDER, "books.html")

@app.get("/scan.html")
def scan_page():
    return send_from_directory(HTML_FOLDER, "scan.html")

@app.get("/return.html")
def return_page():
    return send_from_directory(HTML_FOLDER, "return.html")

@app.get("/fine.html")
def fine_page():
    return send_from_directory(HTML_FOLDER, "fine.html")

@app.get("/notification.html")
def notification_page():
    return send_from_directory(HTML_FOLDER, "notification.html")

@app.get("/transaction.html")
def transaction_page():
    return send_from_directory(HTML_FOLDER, "transaction.html")

@app.get("/<path:path>")
def static_files(path):
    # 1. Try exact path under frontend/ (covers css/, js/ subfolders)
    full = os.path.join(FRONTEND_DIR, path)
    if os.path.isfile(full):
        return send_from_directory(FRONTEND_DIR, path)
    # 2. Try inside HTML Files/ (fallback for bare .html names)
    html_full = os.path.join(HTML_FOLDER, path)
    if os.path.isfile(html_full):
        return send_from_directory(HTML_FOLDER, path)
    # 3. Nothing found — redirect to login rather than ugly 404
    return send_from_directory(HTML_FOLDER, "index.html")

# =============================================================================
# ENTRY POINT
#
# Modes (set via environment or CLI flag):
#   python app.py              → HTTP on port 5000  (default, easiest for dev)
#   python app.py --https      → HTTPS on port 5443 (requires cert.pem / key.pem)
#
# To generate the self-signed cert first:  python gen_cert.py
# After accepting the browser warning once, HTTPS works fully.
# =============================================================================
if __name__ == "__main__":
    import sys

    use_https = "--https" in sys.argv or os.getenv("USE_HTTPS", "").lower() == "true"

    print("=" * 60)
    print("  SSUET Digital Library — Backend")
    print(f"  Rate limits  auth:{LIMIT_AUTH} | write:{LIMIT_WRITE} | read:{LIMIT_READ}")

    if use_https:
        # ── HTTPS mode ────────────────────────────────────────────────
        if not os.path.exists(CERT_FILE) or not os.path.exists(KEY_FILE):
            print("\nERROR: SSL cert/key not found. Generate them first:")
            print("  python gen_cert.py")
            print(f"\n  Expected: {CERT_FILE}")
            print(f"            {KEY_FILE}")
            raise SystemExit(1)

        # Build SSL context enforcing TLS 1.2+
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(certfile=CERT_FILE, keyfile=KEY_FILE)

        print(f"  Mode     → HTTPS  https://localhost:{HTTPS_PORT}")
        print("  NOTE: Accept the browser's self-signed cert warning once.")
        print("=" * 60)
        app.run(host="0.0.0.0", port=HTTPS_PORT, ssl_context=ctx, debug=True)

    else:
        # ── HTTP mode (default) ───────────────────────────────────────
        # Security headers (HSTS, CSP, etc.) are still applied via
        # the after_request hook. Only the transport layer is plain HTTP.
        print(f"  Mode     → HTTP   http://localhost:{HTTP_PORT}")
        print("  Tip: Run with --https flag to enable TLS.")
        print("=" * 60)
        app.run(host="0.0.0.0", port=HTTP_PORT, debug=True)
