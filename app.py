import os
import sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path
from werkzeug.utils import secure_filename
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from src.predict_helper import predict_reading

app = Flask(__name__)
app.secret_key = "campuspulse_jec_secret_key"
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "campuspulse.db"
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXT = {"png", "jpg", "jpeg", "webp"}
admin_state = {"is_exam_day": 0, "is_holiday": 0}
recent_powers = []


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password TEXT,
                full_name TEXT,
                specialty TEXT,
                role TEXT
            );

            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT,
                voltage REAL,
                power REAL,
                active_pcs INTEGER,
                status TEXT,
                confidence REAL,
                reason TEXT
            );

            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lab_name TEXT,
                fault_type TEXT,
                priority TEXT,
                status TEXT,
                detected_at TEXT,
                assigned_to TEXT,
                assigned_at TEXT,
                decline_reason TEXT,
                worker_report TEXT,
                parts_replaced TEXT,
                repair_photo TEXT,
                receipt_photo TEXT,
                submitted_at TEXT,
                admin_reject_reason TEXT,
                resolved_at TEXT
            );
        """)
        users = [
            ("admin", "admin123", "Dr. A. Sharma", "Lab In-Charge", "admin"),
            ("worker1", "work123", "Raju Das", "Electrician", "worker"),
            ("worker2", "work123", "Bikash Bora", "IT Technician", "worker"),
        ]
        for u in users:
            conn.execute(
                "INSERT OR IGNORE INTO users (username, password, full_name, specialty, role) VALUES (?, ?, ?, ?, ?)",
                u,
            )


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def save_upload(file_obj, prefix):
    if not file_obj or not file_obj.filename or not allowed_file(file_obj.filename):
        return None
    safe = secure_filename(file_obj.filename)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    final_name = f"{prefix}_{stamp}_{safe}"
    file_obj.save(UPLOAD_DIR / final_name)
    return f"uploads/{final_name}"


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        with get_db() as conn:
            user = conn.execute(
                "SELECT * FROM users WHERE username = ? AND password = ?",
                (username, password),
            ).fetchone()
        if user:
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            return redirect(url_for("index"))
        error = "Invalid username or password"
    return render_template("login.html", error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    with get_db() as conn:
        workers = conn.execute(
            "SELECT id, username, full_name, specialty FROM users WHERE role = 'worker' ORDER BY id ASC"
        ).fetchall()
    return render_template(
        "index.html",
        user={"username": session["username"], "full_name": session["full_name"], "role": session["role"]},
        admin_state=admin_state,
        workers=[dict(w) for w in workers],
    )


@app.route("/api/toggle_exam", methods=["POST"])
@login_required
def toggle_exam():
    admin_state["is_exam_day"] = 1 if admin_state["is_exam_day"] == 0 else 0
    return jsonify(admin_state)


@app.route("/api/ingest", methods=["POST"])
def ingest():
    data = request.json
    ts = data.get("timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    power = float(data["power"])
    voltage = float(data["voltage"])
    active_pcs = int(data["active_pcs"])
    is_lab_open = int(data["is_lab_open"])
    pf = float(data.get("power_factor", 0.91))

    result = predict_reading(
        timestamp_str=ts,
        voltage=voltage,
        current=float(data["current"]),
        power=power,
        energy_diff=float(data.get("energy_diff", round((power / 1000) * (5 / 60), 4))),
        frequency=float(data.get("frequency", 50.0)),
        power_factor=pf,
        is_lab_open=is_lab_open,
        is_holiday=admin_state["is_holiday"],
        is_exam_day=admin_state["is_exam_day"],
        active_pcs=active_pcs,
        recent_powers=recent_powers,
    )

    recent_powers.append(power)
    if len(recent_powers) > 3:
        recent_powers.pop(0)

    with get_db() as conn:
        conn.execute(
            "INSERT INTO logs (timestamp, voltage, power, active_pcs, status, confidence, reason) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ts, voltage, power, active_pcs, result["status"], result["confidence"], result["reason"]),
        )

        if result["status"] == "ANOMALY":
            existing = conn.execute(
                "SELECT id FROM tickets WHERE fault_type = ? AND status NOT IN ('Resolved', 'Authorized (Ignored)')",
                (result["reason"],),
            ).fetchone()

            if not existing:
                is_schedule_case = (is_lab_open == 0 and active_pcs > 0)
                if is_schedule_case:
                    priority = "Low (Review)"
                    t_status = "Pending Review"
                elif voltage < 190.0 or voltage > 250.0 or power > 8500.0 or pf < 0.70:
                    priority = "High"
                    t_status = "Open"
                else:
                    priority = "Medium"
                    t_status = "Open"

                conn.execute(
                    """INSERT INTO tickets (lab_name, fault_type, priority, status, detected_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    ("CSE Computer Lab - 1 (Ground Floor)", result["reason"], priority, t_status, ts),
                )

    return jsonify(result)


@app.route("/api/logs")
@login_required
def get_logs():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM logs ORDER BY id DESC LIMIT 20").fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/tickets")
@login_required
def get_tickets():
    with get_db() as conn:
        if session["role"] == "admin":
            rows = conn.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM tickets WHERE assigned_to = ? ORDER BY id DESC",
                (session["username"],),
            ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/tickets/<int:ticket_id>/action", methods=["POST"])
@login_required
def ticket_action(ticket_id):
    data = request.json
    action = data.get("action")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with get_db() as conn:
        if action == "authorize":
            conn.execute("UPDATE tickets SET status = 'Authorized (Ignored)' WHERE id = ?", (ticket_id,))
        elif action == "confirm":
            conn.execute("UPDATE tickets SET status = 'Open', priority = 'Medium' WHERE id = ?", (ticket_id,))
        elif action == "assign":
            worker = data.get("worker")
            conn.execute(
                """UPDATE tickets
                   SET status = 'Assigned', assigned_to = ?, assigned_at = ?, decline_reason = NULL
                   WHERE id = ?""",
                (worker, now_str, ticket_id),
            )
        elif action == "accept":
            conn.execute("UPDATE tickets SET status = 'In Progress' WHERE id = ?", (ticket_id,))
        elif action == "decline":
            reason = data.get("reason", "Unavailable")
            conn.execute(
                "UPDATE tickets SET status = 'Declined', decline_reason = ? WHERE id = ?",
                (reason, ticket_id),
            )
        elif action == "reject_submission":
            reason = data.get("reason", "Incomplete fix or missing proof")
            conn.execute(
                "UPDATE tickets SET status = 'Rework Needed', admin_reject_reason = ? WHERE id = ?",
                (reason, ticket_id),
            )
        elif action == "verify_close":
            conn.execute(
                "UPDATE tickets SET status = 'Resolved', resolved_at = ?, admin_reject_reason = NULL WHERE id = ?",
                (now_str, ticket_id),
            )

    return jsonify({"ok": True})


@app.route("/api/tickets/<int:ticket_id>/submit", methods=["POST"])
@login_required
def submit_ticket_report(ticket_id):
    report = request.form.get("report", "").strip()
    parts = request.form.get("parts", "").strip() or "None"
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    repair_photo = save_upload(request.files.get("repair_photo"), f"t{ticket_id}_repair")
    receipt_photo = save_upload(request.files.get("receipt_photo"), f"t{ticket_id}_receipt")

    with get_db() as conn:
        existing = conn.execute(
            "SELECT repair_photo, receipt_photo FROM tickets WHERE id = ?", (ticket_id,)
        ).fetchone()
        final_repair = repair_photo or (existing["repair_photo"] if existing else None)
        final_receipt = receipt_photo or (existing["receipt_photo"] if existing else None)

        conn.execute(
            """UPDATE tickets
               SET status = 'Verification Pending',
                   worker_report = ?,
                   parts_replaced = ?,
                   repair_photo = ?,
                   receipt_photo = ?,
                   submitted_at = ?
               WHERE id = ?""",
            (report, parts, final_repair, final_receipt, now_str, ticket_id),
        )

    return jsonify({"ok": True})


@app.route("/api/workers", methods=["GET", "POST"])
@login_required
def manage_workers():
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403

    with get_db() as conn:
        if request.method == "POST":
            data = request.json
            username = data.get("username", "").strip().lower()
            password = data.get("password", "").strip()
            full_name = data.get("full_name", "").strip()
            specialty = data.get("specialty", "").strip() or "Technician"
            if not username or not password or not full_name:
                return jsonify({"error": "All fields are required"}), 400
            try:
                conn.execute(
                    "INSERT INTO users (username, password, full_name, specialty, role) VALUES (?, ?, ?, ?, 'worker')",
                    (username, password, full_name, specialty),
                )
            except sqlite3.IntegrityError:
                return jsonify({"error": "Username already exists"}), 400
            return jsonify({"ok": True})

        workers = conn.execute(
            "SELECT id, username, full_name, specialty FROM users WHERE role = 'worker' ORDER BY id ASC"
        ).fetchall()
        tickets = conn.execute("SELECT * FROM tickets").fetchall()

        stats = []
        for w in workers:
            uname = w["username"]
            w_tickets = [t for t in tickets if t["assigned_to"] == uname]
            resolved = [t for t in w_tickets if t["status"] == "Resolved"]
            active = [t for t in w_tickets if t["status"] in ("Assigned", "In Progress", "Verification Pending", "Rework Needed")]
            declined = [t for t in w_tickets if t["status"] == "Declined"]
            recent_solved = [f"#{t['id']} {t['fault_type']}" for t in resolved[-3:]]
            stats.append({
                "id": w["id"],
                "username": uname,
                "full_name": w["full_name"],
                "specialty": w["specialty"],
                "total_assigned": len(w_tickets),
                "resolved_count": len(resolved),
                "active_count": len(active),
                "declined_count": len(declined),
                "recent_solved": recent_solved,
            })
        return jsonify(stats)


@app.route("/api/workers/<int:worker_id>", methods=["DELETE"])
@login_required
def delete_worker(worker_id):
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 403
    with get_db() as conn:
        conn.execute("DELETE FROM users WHERE id = ? AND role = 'worker'", (worker_id,))
    return jsonify({"ok": True})


if __name__ == "__main__":
    init_db()
    app.run(debug=True, port=5000)
