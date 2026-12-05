
import os
import sqlite3
import secrets
import click

from functools import wraps
from flask import (
    Flask, render_template, request, jsonify,
    redirect, url_for, session, flash
)
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", secrets.token_hex(32))
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

csrf = CSRFProtect(app)

DATABASE = os.environ.get("DATABASE_PATH", "hospital.db")


def get_db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database():
    os.makedirs(os.path.dirname(DATABASE) or ".", exist_ok=True)

    connection = get_db()

    connection.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_name TEXT NOT NULL,
            doctor_name TEXT NOT NULL,
            appointment_date TEXT NOT NULL,
            reason TEXT
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            phone TEXT,
            email TEXT,
            gender TEXT,
            date_of_birth TEXT
        )
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (
                role IN ('admin', 'receptionist', 'doctor')
            )
        )
    """)

    connection.commit()
    connection.close()


def login_required(function):
    @wraps(function)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith((
                "/patients", "/my-patients", "/appointments",
                "/book", "/cancel", "/doctors", "/staff"
            )):
                return jsonify({"error": "Login required"}), 401

            return redirect(url_for("login"))

        return function(*args, **kwargs)

    return decorated_function


def role_required(*allowed_roles):
    def decorator(function):
        @wraps(function)
        @login_required
        def decorated_function(*args, **kwargs):
            if session.get("role") not in allowed_roles:
                return jsonify({"error": "Permission denied"}), 403

            return function(*args, **kwargs)

        return decorated_function

    return decorator


@app.context_processor
def inject_csrf_token():
    from flask_wtf.csrf import generate_csrf
    return {"csrf_token": generate_csrf}


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        connection = get_db()
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()
        connection.close()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            return redirect(url_for("home"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def home():
    return render_template(
        "index.html",
        user_role=session.get("role"),
        user_name=session.get("full_name")
    )


# ADMIN: VIEW AND ADD STAFF
@app.route("/staff", methods=["GET", "POST"])
@role_required("admin")
def manage_staff():
    connection = get_db()

    if request.method == "POST":
        data = request.get_json(silent=True) or request.form

        username = data.get("username", "").strip()
        full_name = data.get("full_name", "").strip()
        password = data.get("password", "")
        role = data.get("role", "").strip()

        if not username or not full_name or not password or not role:
            connection.close()
            return jsonify({"error": "Please complete all fields."}), 400

        if role not in ("doctor", "receptionist"):
            connection.close()
            return jsonify({
                "error": "Admin can create doctor or receptionist accounts only."
            }), 400

        if len(password) < 10:
            connection.close()
            return jsonify({
                "error": "Password must contain at least 10 characters."
            }), 400

        try:
            connection.execute("""
                INSERT INTO users (username, full_name, password_hash, role)
                VALUES (?, ?, ?, ?)
            """, (
                username,
                full_name,
                generate_password_hash(password),
                role
            ))

            connection.commit()
            connection.close()

            return jsonify({"message": "Staff account created successfully."}), 201

        except sqlite3.IntegrityError:
            connection.close()
            return jsonify({"error": "That username already exists."}), 409

    staff = connection.execute("""
        SELECT id, username, full_name, role
        FROM users
        WHERE role IN ('doctor', 'receptionist')
        ORDER BY role, full_name
    """).fetchall()

    connection.close()
    return jsonify([dict(member) for member in staff])


# DOCTOR LIST FOR APPOINTMENT BOOKING
@app.route("/doctors")
@role_required("admin", "receptionist")
def get_doctors():
    connection = get_db()

    doctors = connection.execute("""
        SELECT id, full_name
        FROM users
        WHERE role = 'doctor'
        ORDER BY full_name
    """).fetchall()

    connection.close()
    return jsonify([dict(doctor) for doctor in doctors])


# BOOK APPOINTMENT
@app.route("/book", methods=["POST"])
@role_required("admin", "receptionist")
def book_appointment():
    data = request.get_json(silent=True) or request.form

    patient_name = data.get("patient_name", "").strip()
    doctor_name = data.get("doctor_name", "").strip()
    appointment_date = data.get("appointment_date", "")
    reason = data.get("reason", "").strip()

    if not patient_name or not doctor_name or not appointment_date:
        return jsonify({"error": "Please complete all required fields."}), 400

    connection = get_db()

    doctor = connection.execute("""
        SELECT id FROM users
        WHERE role = 'doctor' AND full_name = ?
    """, (doctor_name,)).fetchone()

    if not doctor:
        connection.close()
        return jsonify({
            "error": "Please select a doctor registered by the admin."
        }), 400

    connection.execute("""
        INSERT INTO appointments
        (patient_name, doctor_name, appointment_date, reason)
        VALUES (?, ?, ?, ?)
    """, (patient_name, doctor_name, appointment_date, reason))

    connection.commit()
    connection.close()

    return jsonify({"message": "Appointment booked successfully."}), 201


# VIEW APPOINTMENTS
@app.route("/appointments")
@role_required("admin", "receptionist", "doctor")
def get_appointments():
    connection = get_db()

    if session.get("role") == "doctor":
        appointments = connection.execute("""
            SELECT * FROM appointments
            WHERE LOWER(doctor_name) = LOWER(?)
            ORDER BY appointment_date
        """, (session.get("full_name"),)).fetchall()
    else:
        appointments = connection.execute("""
            SELECT * FROM appointments
            ORDER BY appointment_date
        """).fetchall()

    connection.close()
    return jsonify([dict(row) for row in appointments])


# CANCEL APPOINTMENT
@app.route("/cancel/<int:appointment_id>", methods=["DELETE"])
@role_required("admin", "receptionist", "doctor")
def cancel_appointment(appointment_id):
    connection = get_db()

    if session.get("role") == "doctor":
        cursor = connection.execute("""
            DELETE FROM appointments
            WHERE id = ? AND LOWER(doctor_name) = LOWER(?)
        """, (appointment_id, session.get("full_name")))
    else:
        cursor = connection.execute(
            "DELETE FROM appointments WHERE id = ?",
            (appointment_id,)
        )

    connection.commit()
    connection.close()

    if cursor.rowcount == 0:
        return jsonify({"error": "Appointment not found."}), 404

    message = (
        "Appointment marked as done and removed from the schedule."
        if session.get("role") == "doctor"
        else "Appointment cancelled successfully."
    )
    return jsonify({"message": message})


# REGISTER AND SEARCH ALL PATIENTS
@app.route("/patients", methods=["GET", "POST"])
@role_required("admin", "receptionist", "doctor")
def patients():
    connection = get_db()

    if request.method == "POST":
        if session.get("role") not in ("admin", "receptionist"):
            connection.close()
            return jsonify({"error": "Permission denied."}), 403

        data = request.get_json(silent=True) or request.form
        full_name = data.get("full_name", "").strip()

        if not full_name:
            connection.close()
            return jsonify({"error": "Patient name is required."}), 400

        connection.execute("""
            INSERT INTO patients
            (full_name, phone, email, gender, date_of_birth)
            VALUES (?, ?, ?, ?, ?)
        """, (
            full_name,
            data.get("phone", ""),
            data.get("email", ""),
            data.get("gender", ""),
            data.get("date_of_birth", "")
        ))

        connection.commit()
        connection.close()

        return jsonify({"message": "Patient registered successfully."}), 201

    if session.get("role") == "doctor":
        patient_rows = get_patients_for_doctor(
            connection,
            session.get("full_name")
        )
    else:
        patient_rows = connection.execute("""
            SELECT * FROM patients ORDER BY full_name
        """).fetchall()

    connection.close()
    return jsonify([dict(row) for row in patient_rows])


def get_patients_for_doctor(connection, doctor_name):
    return connection.execute("""
        SELECT DISTINCT p.*
        FROM patients p
        INNER JOIN appointments a
        ON LOWER(TRIM(p.full_name)) = LOWER(TRIM(a.patient_name))
        WHERE LOWER(TRIM(a.doctor_name)) = LOWER(TRIM(?))
        ORDER BY p.full_name
    """, (doctor_name,)).fetchall()


# DOCTOR: VIEW PATIENTS ASSIGNED THROUGH APPOINTMENTS
@app.route("/my-patients")
@role_required("doctor")
def my_patients():
    connection = get_db()
    patient_rows = get_patients_for_doctor(
        connection,
        session.get("full_name")
    )
    connection.close()
    return jsonify([dict(row) for row in patient_rows])


# DELETE PATIENT
@app.route("/patients/<int:patient_id>", methods=["DELETE"])
@role_required("admin")
def delete_patient(patient_id):
    connection = get_db()

    cursor = connection.execute(
        "DELETE FROM patients WHERE id = ?",
        (patient_id,)
    )

    connection.commit()
    connection.close()

    if cursor.rowcount == 0:
        return jsonify({"error": "Patient not found."}), 404

    return jsonify({"message": "Patient deleted successfully."})


@app.route("/health")
def health():
    return jsonify({"status": "healthy"}), 200


# COMMAND LINE USER CREATION
@app.cli.command("create-user")
def create_user():
    """Create an application user account."""

    initialize_database()

    username = click.prompt("Username").strip()
    full_name = click.prompt("Full name").strip()
    role = click.prompt(
        "Role",
        type=click.Choice(["admin", "receptionist", "doctor"])
    )
    password = click.prompt("Password", hide_input=True)
    confirmation = click.prompt("Confirm password", hide_input=True)

    if len(password) < 10:
        click.echo("Password must contain at least 10 characters.")
        return

    if password != confirmation:
        click.echo("Passwords do not match.")
        return

    connection = get_db()

    try:
        connection.execute("""
            INSERT INTO users (username, full_name, password_hash, role)
            VALUES (?, ?, ?, ?)
        """, (
            username,
            full_name,
            generate_password_hash(password),
            role
        ))

        connection.commit()
        click.echo("User created successfully.")

    except sqlite3.IntegrityError:
        click.echo("That username already exists.")

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
    app.run(host="0.0.0.0", port=5000, debug=False)
