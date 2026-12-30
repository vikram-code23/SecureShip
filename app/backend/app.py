
from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import re
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
CORS(app)

app.config["MAX_CONTENT_LENGTH"] = 16 * 1024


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


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "application": "SecureShip API"
    }), 200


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
