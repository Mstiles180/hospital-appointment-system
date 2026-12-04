
from flask import Flask, request, jsonify, render_template
import sqlite3
import os

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, "hospital.db")


def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    connection = get_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_name TEXT NOT NULL,
            doctor_name TEXT NOT NULL,
            appointment_date TEXT NOT NULL,
            reason TEXT NOT NULL
        )
    """)

    connection.commit()
    connection.close()


@app.route("/")
def home():
    connection = get_db()
    appointments = connection.execute(
        "SELECT * FROM appointments ORDER BY id DESC"
    ).fetchall()
    connection.close()

    return render_template(
        "index.html",
        appointments=appointments
    )


@app.route("/book", methods=["POST"])
def book_appointment():
    data = request.get_json(silent=True) or request.form

    required = [
        "patient_name",
        "doctor_name",
        "appointment_date",
        "reason"
    ]

    if not all(data.get(field) for field in required):
        return jsonify({"error": "All fields are required"}), 400

    connection = get_db()

    connection.execute("""
        INSERT INTO appointments
        (patient_name, doctor_name, appointment_date, reason)
        VALUES (?, ?, ?, ?)
    """, (
        data["patient_name"],
        data["doctor_name"],
        data["appointment_date"],
        data["reason"]
    ))

    connection.commit()
    connection.close()

    if request.is_json:
        return jsonify({"message": "Appointment booked successfully"}), 201

    return jsonify({"message": "Appointment booked successfully"}), 201


@app.route("/appointments")
def list_appointments():
    connection = get_db()

    appointments = connection.execute(
        "SELECT * FROM appointments ORDER BY id DESC"
    ).fetchall()

    connection.close()

    return jsonify([dict(row) for row in appointments])


@app.route("/cancel/<int:appointment_id>", methods=["DELETE"])
def cancel_appointment(appointment_id):
    connection = get_db()

    cursor = connection.execute(
        "DELETE FROM appointments WHERE id = ?",
        (appointment_id,)
    )

    connection.commit()
    connection.close()

    if cursor.rowcount == 0:
        return jsonify({"error": "Appointment not found"}), 404

    return jsonify({"message": "Appointment cancelled successfully"})


@app.route("/health")
def health():
    try:
        connection = get_db()
        connection.execute("SELECT 1")
        connection.close()

        return jsonify({
            "status": "healthy",
            "application": "Hospital Appointment System"
        }), 200

    except sqlite3.Error:
        return jsonify({"status": "unhealthy"}), 500


if __name__ == "__main__":
    initialize_database()

    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
