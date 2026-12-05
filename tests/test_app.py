import os
import tempfile
import unittest

from werkzeug.security import generate_password_hash

from app import app as app_module

hospital = app_module.app


class HospitalAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_database = app_module.DATABASE
        app_module.DATABASE = os.path.join(self.temp_dir.name, "test.db")
        hospital.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        app_module.initialize_database()

        connection = app_module.get_db()
        connection.executemany(
            """
            INSERT INTO users (username, full_name, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            [
                ("frontdesk", "Front Desk", generate_password_hash("test-password"), "receptionist"),
                ("doctor", "Dr Example", generate_password_hash("test-password"), "doctor"),
            ],
        )
        connection.commit()
        connection.close()
        self.client = hospital.test_client()

    def tearDown(self):
        app_module.DATABASE = self.original_database
        hospital.config.update(TESTING=False, WTF_CSRF_ENABLED=True)
        self.temp_dir.cleanup()

    def login_as_receptionist(self):
        return self.client.post(
            "/login",
            data={"username": "frontdesk", "password": "test-password"},
        )

    def test_health_endpoint_is_public(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "healthy"})

    def test_appointment_access_requires_login(self):
        response = self.client.get("/appointments")

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json(), {"error": "Login required"})

    def test_receptionist_can_book_only_registered_doctor(self):
        self.login_as_receptionist()

        valid = self.client.post(
            "/book",
            json={
                "patient_name": "Test Patient",
                "doctor_name": "Dr Example",
                "appointment_date": "2026-12-10",
                "reason": "Consultation",
            },
        )
        invalid = self.client.post(
            "/book",
            json={
                "patient_name": "Test Patient",
                "doctor_name": "Unknown Doctor",
                "appointment_date": "2026-12-10",
                "reason": "Consultation",
            },
        )

        self.assertEqual(valid.status_code, 201)
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(len(self.client.get("/appointments").get_json()), 1)

    def test_doctor_only_sees_patients_assigned_to_them(self):
        connection = app_module.get_db()
        connection.executemany(
            "INSERT INTO patients (full_name) VALUES (?)",
            [("Assigned Patient",), ("Other Patient",)],
        )
        connection.execute(
            """
            INSERT INTO appointments
                (patient_name, doctor_name, appointment_date, reason)
            VALUES (?, ?, ?, ?)
            """,
            ("Assigned Patient", "Dr Example", "2026-12-10", "Consultation"),
        )
        connection.commit()
        connection.close()
        self.client.post(
            "/login",
            data={"username": "doctor", "password": "test-password"},
        )

        response = self.client.get("/patients")
        denied_registration = self.client.post(
            "/patients",
            json={"full_name": "Unauthorized Patient"},
        )

        self.assertEqual(
            [patient["full_name"] for patient in response.get_json()],
            ["Assigned Patient"],
        )
        self.assertEqual(denied_registration.status_code, 403)


if __name__ == "__main__":
    unittest.main()
