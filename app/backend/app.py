
from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
CORS(app)


def get_db_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", "root"),
        database=os.getenv("DB_NAME", "secureship")
    )


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "healthy",
        "application": "SecureShip API"
    }), 200


@app.route("/api/tasks", methods=["GET"])
def get_tasks():
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM tasks ORDER BY id DESC")
        tasks = cursor.fetchall()

        cursor.close()
        conn.close()

        return jsonify(tasks), 200

    except Error:
        return jsonify({"error": "Database unavailable"}), 500


@app.route("/api/tasks", methods=["POST"])
def create_task():
    data = request.get_json(silent=True) or {}
    title = data.get("title", "").strip()

    if not title:
        return jsonify({"error": "Task title is required"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO tasks (title, status) VALUES (%s, %s)",
            (title, "pending")
        )

        conn.commit()
        task_id = cursor.lastrowid

        cursor.close()
        conn.close()

        return jsonify({
            "id": task_id,
            "title": title,
            "status": "pending"
        }), 201

    except Error:
        return jsonify({"error": "Could not create task"}), 500


@app.route("/api/tasks/<int:task_id>", methods=["PUT"])
def update_task(task_id):
    data = request.get_json(silent=True) or {}
    status = data.get("status")

    if status not in ["pending", "completed"]:
        return jsonify({"error": "Invalid task status"}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            "UPDATE tasks SET status=%s WHERE id=%s",
            (status, task_id)
        )

        conn.commit()
        updated = cursor.rowcount

        cursor.close()
        conn.close()

        if not updated:
            return jsonify({"error": "Task not found"}), 404

        return jsonify({"message": "Task updated"}), 200

    except Error:
        return jsonify({"error": "Could not update task"}), 500


@app.route("/api/tasks/<int:task_id>", methods=["DELETE"])
def delete_task(task_id):
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("DELETE FROM tasks WHERE id=%s", (task_id,))
        conn.commit()
        deleted = cursor.rowcount

        cursor.close()
        conn.close()

        if not deleted:
            return jsonify({"error": "Task not found"}), 404

        return jsonify({"message": "Task deleted"}), 200

    except Error:
        return jsonify({"error": "Could not delete task"}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
