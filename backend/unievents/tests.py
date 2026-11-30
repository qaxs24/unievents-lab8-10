import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless

from django.conf import settings
from django.core import mail
from django.db import close_old_connections, connection
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.utils import timezone

from .models import Category, Event, Feedback, LoginAttempt, Notification, Registration, Ticket, User, Venue

PREFIX = "/api/v1"
PASSWORD = "Testing!A07NewPass"
NEW_PASSWORD = "Updated!A29NewPass"
TEST_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


def send(client, path, method="post", payload=None, csrf=None):
    options = {"content_type": "application/json", "data": json.dumps(payload or {})} if method != "delete" else {}
    if csrf:
        options["HTTP_X_CSRFTOKEN"] = csrf
    return getattr(client, method)(PREFIX + path, **options)


def user(email, role=User.Role.PARTICIPANT):
    return User.objects.create_user(email, PASSWORD, name="Тестовий користувач", role=role, email_verified=True)


@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class ApiTests(TestCase):
    def setUp(self):
        self.organizer = user("organizer@example.test", User.Role.ORGANIZER)
        self.other = user("other@example.test", User.Role.ORGANIZER)
        self.participant = user("participant@example.test")
        self.waiting = user("waiting@example.test")
        self.venue = Venue.objects.create(building="Корпус", room="101", capacity=25)
        self.category = Category.objects.create(name="Технології")
        self.start = timezone.now() + timedelta(days=2)
        self.event_data = {"title": "Практичний семінар", "description": "Опис",
                           "category": self.category.name, "venueId": self.venue.id,
                           "date": self.start.isoformat(), "endsAt": (self.start + timedelta(hours=2)).isoformat(),
                           "status": "PUBLISHED", "capacity": 1}
        self.event = Event.objects.create(
            organizer=self.organizer, category=self.category, venue=self.venue,
            title="Хакатон", description="Опис", capacity=1, starts_at=self.start,
            ends_at=self.start + timedelta(hours=2),
        )
        self.path = f"/events/{self.event.pk}"

    def test_health_catalog_filter_and_pagination(self):
        self.assertEqual(self.client.get(PREFIX + "/health").json()["database"], connection.vendor)
        response = self.client.get(PREFIX + "/events", {"q": "хакатон", "page": 1, "size": 1})
        # SQLite has limited case-folding for Cyrillic. The exact case also exercises portable filtering.
        if connection.vendor == "sqlite":
            response = self.client.get(PREFIX + "/events", {"q": "Хакатон", "page": 1, "size": 1})
        self.assertEqual(response.json()["items"][0]["title"], self.event.title)
        self.assertEqual(response.json()["total"], 1)
        self.assertTrue(response["X-Request-ID"])
        self.assertEqual(self.client.get(PREFIX + "/events?page=0").status_code, 422)

    def test_catalog_draft_and_ownership(self):
        self.event.status = Event.Status.DRAFT
        self.event.save()
        self.assertEqual(self.client.get(PREFIX + self.path).status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(PREFIX + "/events/managed").json(), [])
        self.assertEqual(send(self.client, self.path, "patch", {"title": "Стороння правка"}).status_code, 403)
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.get(PREFIX + self.path).status_code, 200)

    def test_crud_room_booking_and_delete(self):
        self.client.force_login(self.organizer)
        self.assertEqual(send(self.client, "/events", payload=self.event_data).status_code, 409)
        data = {**self.event_data, "status": "DRAFT"}
        create = send(self.client, "/events", payload=data)
        self.assertEqual(create.status_code, 201, create.content)
        path = "/events/" + create.json()["id"]
        self.assertEqual(send(self.client, path, "patch", {"title": "Оновлений семінар"}).json()["title"], "Оновлений семінар")
        self.assertEqual(send(self.client, path, "put", {"title": "Лише назва"}).status_code, 422)
        self.assertEqual(send(self.client, path, "delete").status_code, 204)
        self.assertEqual(self.client.get(PREFIX + path).status_code, 404)

    def test_validation_and_error_format(self):
        self.client.force_login(self.organizer)
        response = send(self.client, "/events", payload={**self.event_data, "title": "А", "capacity": 100})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(set(response.json()["details"]), {"title", "capacity"})
        response = self.client.post(PREFIX + "/events", "{", content_type="application/json")
        self.assertEqual(response.json()["status"], 400)
        self.assertEqual(self.client.get(PREFIX + "/events/invalid").status_code, 400)
        self.assertEqual(self.client.get(PREFIX + "/undefined").json()["status"], 404)

    def test_access_control(self):
        self.assertEqual(self.client.get(PREFIX + "/users/me").status_code, 401)
        self.client.force_login(self.participant)
        self.assertEqual(send(self.client, "/events", payload=self.event_data).status_code, 403)
        self.assertEqual(self.client.get(PREFIX + "/events/managed").status_code, 403)

    def test_registration_waitlist_and_cancellation(self):
        self.client.force_login(self.participant)
        payload = {"eventId": str(self.event.pk)}
        first = send(self.client, "/registrations", payload=payload)
        self.assertEqual(first.status_code, 201)
        self.assertIsNotNone(first.json()["ticket"])
        self.assertEqual(send(self.client, "/registrations", payload=payload).status_code, 409)
        self.client.force_login(self.waiting)
        self.assertEqual(send(self.client, "/registrations", payload=payload).status_code, 409)
        pending = send(self.client, "/registrations", payload={**payload, "waitlist": True})
        self.assertEqual(pending.json()["status"], "PENDING")
        self.assertIsNone(pending.json()["ticket"])
        self.assertEqual(send(self.client, "/registrations/" + first.json()["id"], "delete").status_code, 404)
        self.client.force_login(self.participant)
        self.assertEqual(send(self.client, "/registrations/" + first.json()["id"], "delete").status_code, 204)
        self.client.force_login(self.waiting)
        promoted = self.client.get(PREFIX + "/registrations").json()[0]
        self.assertEqual(promoted["status"], "CONFIRMED")
        self.assertIsNotNone(promoted["ticket"])
        self.assertEqual(Ticket.objects.count(), 1)

    def test_ticket_qr_and_check_in(self):
        self.client.force_login(self.participant)
        joined = send(self.client, "/registrations", payload={"eventId": str(self.event.pk)}).json()
        ticket_url = "/tickets/" + joined["ticket"]["id"]
        qr = self.client.get(PREFIX + ticket_url + "/qr.svg")
        self.assertEqual(qr["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", qr.content)
        token = self.client.get(PREFIX + ticket_url).json()["qrToken"]
        self.client.force_login(self.waiting)
        self.assertEqual(self.client.get(PREFIX + ticket_url).status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(send(self.client, self.path + "/check-in", payload={"qrToken": token}).status_code, 403)
        self.client.force_login(self.organizer)
        self.assertEqual(send(self.client, self.path + "/check-in", payload={"qrToken": token}).status_code, 200)
        self.assertEqual(send(self.client, self.path + "/check-in", payload={"qrToken": token}).status_code, 409)
        self.assertEqual(send(self.client, self.path, "delete").status_code, 409)
        self.client.force_login(self.participant)
        self.assertEqual(send(self.client, "/registrations/" + joined["id"], "delete").status_code, 409)

    def test_csrf_login_and_logout(self):
        client = Client(enforce_csrf_checks=True)
        token = client.get(PREFIX + "/auth/session").json()["csrfToken"]
        credentials = {"email": self.participant.email, "password": PASSWORD}
        self.assertEqual(send(client, "/auth/login", payload=credentials).status_code, 403)
        response = send(client, "/auth/login", payload=credentials, csrf=token)
        self.assertEqual(response.json()["user"]["role"], "PARTICIPANT")
        self.assertTrue(response.cookies[settings.SESSION_COOKIE_NAME]["httponly"])
        self.assertEqual(client.get(PREFIX + "/users/me").status_code, 200)
        token = response.json()["csrfToken"]
        self.assertEqual(send(client, "/auth/logout", csrf=token).json()["user"], None)
        self.assertEqual(client.get(PREFIX + "/users/me").status_code, 401)

    def test_login_lock_uses_persistent_audit(self):
        bad = {"email": self.participant.email, "password": "incorrect-test-password"}
        for _ in range(settings.LOGIN_FAILURE_LIMIT):
            self.assertEqual(send(self.client, "/auth/login", payload=bad).status_code, 401)
        self.assertEqual(send(self.client, "/auth/login", payload={**bad, "password": PASSWORD}).status_code, 429)
        self.assertEqual(LoginAttempt.objects.filter(result="invalid").count(), settings.LOGIN_FAILURE_LIMIT)
        self.assertEqual(LoginAttempt.objects.filter(result="locked").count(), 1)

    def test_account_activation_and_password_reset(self):
        email = "fresh@example.test"
        response = send(self.client, "/auth/register", payload={
            "email": email, "name": "Новий учасник", "password": PASSWORD, "role": "ADMIN"
        })
        self.assertEqual(response.status_code, 201, response.content)
        registered = User.objects.get(email=email)
        self.assertEqual(registered.role, User.Role.PARTICIPANT)
        self.assertNotEqual(registered.password, PASSWORD)
        credentials = {"email": email, "password": PASSWORD}
        self.assertEqual(send(self.client, "/auth/login", payload=credentials).status_code, 403)
        token = re.search(r"/#/activate/[^/]+/(\S+)", mail.outbox[-1].body).group(1)
        path = f"/auth/activate/{registered.pk}"
        self.assertEqual(send(self.client, path, payload={"token": token}).status_code, 200)
        self.assertEqual(send(self.client, path, payload={"token": token}).status_code, 400)
        self.assertEqual(send(self.client, "/auth/login", payload=credentials).status_code, 200)
        self.assertEqual(send(self.client, "/auth/reset-link", payload={"email": email}).status_code, 202)
        token = re.search(r"/#/reset/[^/]+/(\S+)", mail.outbox[-1].body).group(1)
        reset = {"token": token, "password": NEW_PASSWORD}
        self.assertEqual(send(self.client, f"/auth/reset/{registered.pk}", payload=reset).status_code, 200)
        self.assertEqual(send(self.client, f"/auth/reset/{registered.pk}", payload=reset).status_code, 400)
        self.assertEqual(self.client.get(PREFIX + "/users/me").status_code, 401)
        self.assertEqual(send(self.client, "/auth/login", payload={**credentials, "password": NEW_PASSWORD}).status_code, 200)


@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class CapacityRaceTest(TransactionTestCase):
    def test_two_requests_for_one_place(self):
        organizer = user("organizer@example.test", User.Role.ORGANIZER)
        accounts = [user(f"participant{i}@example.test") for i in range(2)]
        category = Category.objects.create(name="Технології")
        start = timezone.now() + timedelta(hours=1)
        event = Event.objects.create(organizer=organizer, category=category, title="Останнє місце",
                                     description="Опис", starts_at=start,
                                     ends_at=start + timedelta(hours=2), capacity=1)
        barrier = Barrier(2, timeout=10)

        def register(account):
            close_old_connections()
            try:
                client = Client()
                client.force_login(account)
                barrier.wait()
                return send(client, "/registrations", payload={"eventId": str(event.id)}).status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(register, accounts))
        self.assertEqual(results, [201, 409])
        self.assertEqual(Registration.objects.filter(status=Registration.Status.CONFIRMED).count(), 1)
        self.assertEqual(Ticket.objects.count(), 1)


@skipUnless(connection.vendor == "postgresql", "Native PostgreSQL schema")
@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class Lab5SchemaTests(TestCase):
    def test_native_defaults_and_cascade(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO users (name, email, password_hash, role, is_active, email_verified) "
                "VALUES (%s, %s, %s, %s, true, true) RETURNING id, created_at",
                ["SQL account", "native@example.test", "unused-test-hash", User.Role.PARTICIPANT],
            )
            user_id, created_at = cursor.fetchone()
            cursor.execute("INSERT INTO categories (name) VALUES (%s) RETURNING id, is_active", ["Native catalog"])
            category_id, active = cursor.fetchone()
        self.assertIsNotNone(user_id)
        self.assertIsNotNone(created_at)
        self.assertTrue(active)

        organizer = user("native-organizer@example.test", User.Role.ORGANIZER)
        event = Event.objects.create(organizer=organizer, category_id=category_id, title="Native schema",
                                     description="Test", capacity=5, starts_at=timezone.now(),
                                     ends_at=timezone.now() + timedelta(hours=2))
        registration = Registration.objects.create(user_id=user_id, event=event, status="CONFIRMED")
        ticket = Ticket.objects.create(registration=registration, qr_token="native-cascade-test")
        notice = Notification.objects.create(user_id=user_id, event=event, channel="EMAIL", status="PENDING")
        feedback = Feedback.objects.create(user_id=user_id, event=event, rating=5)
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM users WHERE id = %s", [user_id])
        self.assertFalse(Registration.objects.filter(pk=registration.pk).exists())
        self.assertFalse(Ticket.objects.filter(pk=ticket.pk).exists())
        self.assertFalse(Notification.objects.filter(pk=notice.pk).exists())
        self.assertFalse(Feedback.objects.filter(pk=feedback.pk).exists())
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())
