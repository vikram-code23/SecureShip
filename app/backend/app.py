
from flask import Flask, request, jsonify, session
from flask_cors import CORS
from werkzeug.security import check_password_hash
from functools import wraps
from datetime import timedelta
import os
import re
import secrets
import hmac
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)

app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SECURE"] = (
    os.getenv("SESSION_COOKIE_SECURE", "true").lower() == "true"
)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=2)

CORS(app)


def get_db_connection():
    required_vars = ["DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME"]
    missing = [var for var in required_vars if not os.getenv(var)]

    if missing:
        raise RuntimeError(
            f"Missing required database environment variables: {', '.join(missing)}"
        )

    return mysql.connector.connect(
        host=os.environ["DB_HOST"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database=os.environ["DB_NAME"],
        connection_timeout=5
    )


# ---------------- HEALTH API ----------------

@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "application": "SecureShip API"
    }), 200


# ---------------- ADMIN AUTHENTICATION ----------------

def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("admin_authenticated"):
            return jsonify({"error": "Authentication required"}), 401

        return func(*args, **kwargs)

    return wrapper


def csrf_required():
    submitted_token = request.headers.get("X-CSRF-Token", "")
    stored_token = session.get("csrf_token", "")

    return (
        isinstance(submitted_token, str) and submitted_token.strip().lower() not in ("", "nan", "none", "null", "false", "0")
        and bool(stored_token)
        and hmac.compare_digest(submitted_token, stored_token)
    )


@app.route("/api/admin/login", methods=["POST"])
def admin_login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request"}), 400

    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "Username and password are required"}), 400

    configured_username = os.getenv("ADMIN_USERNAME", "")
    password_hash = os.getenv("ADMIN_PASSWORD_HASH", "")
    secret_key = os.getenv("SECRET_KEY", "")

    if not configured_username or not password_hash or not secret_key:
        app.logger.error("Admin authentication environment is not configured")
        return jsonify({"error": "Admin login is not configured"}), 503

    username_valid = hmac.compare_digest(username, configured_username)

    try:
        password_valid = check_password_hash(password_hash, password)
    except (ValueError, TypeError):
        password_valid = False

    if not username_valid or not password_valid:
        return jsonify({"error": "Invalid username or password"}), 401

    session.clear()
    session.permanent = True
    session["admin_authenticated"] = True
    session["csrf_token"] = secrets.token_urlsafe(32)

    return jsonify({
        "success": True,
        "message": "Login successful",
        "csrf_token": session["csrf_token"]
    }), 200


@app.route("/api/admin/session", methods=["GET"])
@admin_required
def admin_session():
    return jsonify({
        "authenticated": True,
        "csrf_token": session.get("csrf_token")
    }), 200


@app.route("/api/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    if not csrf_required():
        return jsonify({"error": "Invalid CSRF token"}), 403

    session.clear()

    return jsonify({
        "success": True,
        "message": "Logged out successfully"
    }), 200


# ---------------- ADMIN MESSAGE APIs ----------------

@app.route("/api/admin/messages", methods=["GET"])
@admin_required
def get_contact_messages():
    status = request.args.get("status", "all").lower()
    search = request.args.get("q", "").strip()

    allowed_statuses = ["all", "new", "in_progress", "resolved"]

    if status not in allowed_statuses:
        return jsonify({"error": "Invalid status filter"}), 400

    if len(search) > 150:
        return jsonify({"error": "Search text is too long"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT id, name, email, subject, message, status, created_at
            FROM contact_messages
            WHERE 1=1
        """
        params = []

        if status != "all":
            query += " AND status = %s"
            params.append(status)

        if search:
            query += """
                AND (
                    name LIKE %s
                    OR email LIKE %s
                    OR subject LIKE %s
                )
            """
            search_value = f"%{search}%"
            params.extend([search_value, search_value, search_value])

        query += " ORDER BY created_at DESC LIMIT 100"

        cursor.execute(query, tuple(params))
        messages = cursor.fetchall()

        return jsonify({
            "success": True,
            "messages": messages
        }), 200

    except (Error, RuntimeError):
        app.logger.exception("Admin message retrieval failed")
        return jsonify({"error": "Unable to retrieve messages"}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@app.route("/api/admin/summary", methods=["GET"])
@admin_required
def admin_summary():
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                COUNT(*) AS total,
                SUM(status = 'new') AS new_count,
                SUM(status = 'in_progress') AS in_progress_count,
                SUM(status = 'resolved') AS resolved_count
            FROM contact_messages
        """)

        result = cursor.fetchone()

        return jsonify({
            "success": True,
            "summary": {
                "total": result["total"] or 0,
                "new": result["new_count"] or 0,
                "in_progress": result["in_progress_count"] or 0,
                "resolved": result["resolved_count"] or 0
            }
        }), 200

    except (Error, RuntimeError):
        app.logger.exception("Admin summary retrieval failed")
        return jsonify({"error": "Unable to retrieve dashboard summary"}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@app.route("/api/admin/messages/<int:message_id>", methods=["PATCH"])
@admin_required
def update_contact_message(message_id):
    if not csrf_required():
        return jsonify({"error": "Invalid CSRF token"}), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    status = data.get("status")
    allowed_statuses = ["new", "in_progress", "resolved"]

    if status not in allowed_statuses:
        return jsonify({"error": "Invalid message status"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            UPDATE contact_messages
            SET status = %s
            WHERE id = %s
            """,
            (status, message_id)
        )

        conn.commit()

        if cursor.rowcount == 0:
            # Check whether the record exists and already has this status.
            cursor.execute(
                "SELECT id FROM contact_messages WHERE id = %s",
                (message_id,)
            )

            if not cursor.fetchone():
                return jsonify({"error": "Message not found"}), 404

        return jsonify({
            "success": True,
            "message": "Message status updated",
            "status": status
        }), 200

    except (Error, RuntimeError):
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Admin message update failed")
        return jsonify({"error": "Unable to update message"}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# ---------------- TASK APIs ----------------

@app.route("/api/tasks", methods=["GET"])
def get_tasks():
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM tasks ORDER BY id DESC")
        return jsonify(cursor.fetchall()), 200

    except (Error, RuntimeError):
        return jsonify({"error": "Database unavailable"}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@app.route("/api/tasks", methods=["POST"])
def create_task():
    data = request.get_json(silent=True) or {}
    title = data.get("title", "")

    if not isinstance(title, str) or not title.strip():
        return jsonify({"error": "Task title is required"}), 400

    title = title.strip()
    if len(title) > 255:
        return jsonify({"error": "Task title is too long"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO tasks (title, status) VALUES (%s, %s)",
            (title, "pending")
        )
        conn.commit()

        return jsonify({
            "id": cursor.lastrowid,
            "title": title,
            "status": "pending"
        }), 201

    except (Error, RuntimeError):
        if conn and conn.is_connected():
            conn.rollback()
        return jsonify({"error": "Could not create task"}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@app.route("/api/tasks/<int:task_id>", methods=["PUT"])
def update_task(task_id):
    data = request.get_json(silent=True) or {}
    status = data.get("status")

    if status not in ["pending", "completed"]:
        return jsonify({"error": "Invalid task status"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE tasks SET status=%s WHERE id=%s",
            (status, task_id)
        )
        conn.commit()

        if not cursor.rowcount:
            return jsonify({"error": "Task not found"}), 404

        return jsonify({"message": "Task updated"}), 200

    except (Error, RuntimeError):
        return jsonify({"error": "Could not update task"}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM tasks WHERE id=%s", (task_id,))
        conn.commit()

        if not cursor.rowcount:
            return jsonify({"error": "Task not found"}), 404

        return jsonify({"message": "Task deleted"}), 200

    except (Error, RuntimeError):
        return jsonify({"error": "Could not delete task"}), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


# ---------------- CONTACT API ----------------

@app.route("/api/contact", methods=["POST"])
def submit_contact():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request data"}), 400

    name = data.get("name")
    email = data.get("email")
    subject = data.get("subject")
    message = data.get("message")

    fields = {
        "name": name,
        "email": email,
        "subject": subject,
        "message": message
    }

    for field, value in fields.items():
        if not isinstance(value, str) or not value.strip():
            return jsonify({"error": f"{field.capitalize()} is required"}), 400

    name = name.strip()
    email = email.strip().lower()
    subject = subject.strip()
    message = message.strip()

    if len(name) > 100:
        return jsonify({"error": "Name must be 100 characters or fewer"}), 400

    if len(email) > 254 or not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+", email
    ):
        return jsonify({"error": "Please enter a valid email address"}), 400

    if len(subject) > 150:
        return jsonify({"error": "Subject must be 150 characters or fewer"}), 400

    if len(message) > 5000:
        return jsonify({"error": "Message must be 5000 characters or fewer"}), 400

    conn = None
    cursor = None

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            INSERT INTO contact_messages (name, email, subject, message)
            VALUES (%s, %s, %s, %s)
            """,
            (name, email, subject, message)
        )

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Thank you for contacting SecureShip. Your message has been received."
        }), 201

    except (Error, RuntimeError):
        if conn and conn.is_connected():
            conn.rollback()

        app.logger.exception("Contact form database operation failed")
        return jsonify({
            "success": False,
            "error": "Unable to submit your message right now. Please try again later."
        }), 500

    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
