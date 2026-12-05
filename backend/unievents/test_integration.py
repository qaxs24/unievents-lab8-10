from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Category, Event, Registration, Ticket, User, Venue
from .tests import PASSWORD, PREFIX, TEST_HASHERS, send, user


@override_settings(PASSWORD_HASHERS=TEST_HASHERS)
class DatabaseIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        organizer = user("organizer-it@example.test", User.Role.ORGANIZER)
        cls.participant = user("participant-it@example.test")
        cls.waiting = user("waiting-it@example.test")
        category = Category.objects.create(name="Технології")
        venue = Venue.objects.create(building="Корпус", room="101", capacity=20)
        start = timezone.now() + timedelta(days=1)
        cls.event = Event.objects.create(
            organizer=organizer, category=category, venue=venue,
            title="Семінар з тестування", description="Опис семінару", capacity=1,
            starts_at=start, ends_at=start + timedelta(hours=2),
        )

    def test_it_001_signup_persists_participant(self):
        email = "student-it@example.test"
        response = send(self.client, "/auth/register", payload={
            "name": "Тестовий студент", "email": email, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 201)

        participant = User.objects.get(email=email)
        self.assertEqual(participant.name, "Тестовий студент")
        self.assertEqual(participant.role, User.Role.PARTICIPANT)
        self.assertFalse(participant.email_verified)
        self.assertTrue(participant.check_password(PASSWORD))

    def test_it_002_join_persists_registration_and_ticket(self):
        self.client.force_login(self.participant)
        response = send(self.client, "/registrations", payload={"eventId": str(self.event.pk)})
        self.assertEqual(response.status_code, 201)
        data = response.json()

        registration = Registration.objects.get(event=self.event, user=self.participant)
        self.assertEqual(str(registration.pk), data["id"])
        self.assertEqual(registration.status, Registration.Status.CONFIRMED)
        ticket = Ticket.objects.get(registration=registration)
        self.assertEqual(str(ticket.pk), data["ticket"]["id"])
        selected = self.client.get(f"{PREFIX}/events/{self.event.pk}")
        self.assertEqual(selected.json()["participants"], 1)

    def test_it_003_cancel_promotes_waiting_participant(self):
        payload = {"eventId": str(self.event.pk)}
        self.client.force_login(self.participant)
        first = send(self.client, "/registrations", payload=payload)
        self.assertEqual(first.status_code, 201)
        first_id = first.json()["id"]

        self.client.force_login(self.waiting)
        waiting = send(self.client, "/registrations", payload={**payload, "waitlist": True})
        self.assertEqual(waiting.status_code, 201)
        self.assertEqual(waiting.json()["status"], Registration.Status.PENDING)
        waiting_id = waiting.json()["id"]
        self.assertFalse(Ticket.objects.filter(registration_id=waiting_id).exists())

        self.client.force_login(self.participant)
        response = send(self.client, f"/registrations/{first_id}", method="delete")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(Registration.objects.get(pk=first_id).status, Registration.Status.CANCELLED)
        self.assertEqual(Registration.objects.get(pk=waiting_id).status, Registration.Status.CONFIRMED)
        remaining = list(Ticket.objects.filter(registration__event=self.event).values_list("registration_id", flat=True))
        self.assertEqual([str(registration_id) for registration_id in remaining], [waiting_id])
