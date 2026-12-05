import csv
import io
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from .events import calendar_day_bounds
from .models import Category, Event, Feedback, Registration, Ticket, User, Venue
from .reports import CsvEventReportCreator, JsonEventReportCreator
from .repositories import event_report_totals
from .tests import PREFIX, TEST_HASHERS, user


class ReportCreatorTests(SimpleTestCase):
    def test_creators_render_the_same_metrics(self):
        data = {
            "eventId": "example", "title": "Відкритий семінар",
            "registrations": 4, "confirmed": 2, "pending": 1, "attended": 1,
            "cancelled": 1, "feedbackCount": 2, "averageRating": 4.5,
        }
        payload = JsonEventReportCreator().generate(data)
        self.assertEqual(json.loads(payload.content), data)
        csv_report = CsvEventReportCreator().generate(data)
        rows = list(csv.reader(io.StringIO(csv_report.content.decode("utf-8-sig")), delimiter=";"))
        self.assertTrue(csv_report.content.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(rows[1], ["example", "4", "2", "1", "1", "1", "2", "4.5"])

    @override_settings(TIME_ZONE="Europe/Kyiv")
    def test_calendar_day_handles_clock_changes(self):
        for day, hours in (("2027-03-28", 23), ("2027-10-31", 25)):
            with self.subTest(day=day):
                start, end = calendar_day_bounds(day)
                self.assertEqual(end - start, timedelta(hours=hours))


@override_settings(PASSWORD_HASHERS=TEST_HASHERS, TIME_ZONE="Europe/Kyiv")
class RefactoringApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = user("owner-lab12@example.test", User.Role.ORGANIZER)
        cls.other_organizer = user("other-lab12@example.test", User.Role.ORGANIZER)
        cls.moderator = user("moderator-lab12@example.test", User.Role.MODERATOR)
        cls.attendee = user("attendee-lab12@example.test")
        cls.absent = user("absent-lab12@example.test")
        cls.cancelled = user("cancelled-lab12@example.test")
        cls.waiting = user("waiting-lab12@example.test")
        cls.category = Category.objects.create(name="Технології")
        cls.other_category = Category.objects.create(name="Спільнота")
        cls.venue = Venue.objects.create(building="Tech hub", room="204", capacity=50)
        cls.start = datetime(2027, 3, 27, 22, tzinfo=UTC)
        cls.end = cls.start + timedelta(hours=23)
        cls.event = cls.make_event("Tech boundary", cls.start)

    @classmethod
    def make_event(cls, title, starts_at, *, category=None, status=Event.Status.PUBLISHED):
        return Event.objects.create(
            organizer=cls.organizer, category=category or cls.category, venue=cls.venue,
            title=title, description="Тестова подія", capacity=10, status=status,
            starts_at=starts_at, ends_at=starts_at + timedelta(hours=1),
        )

    def report_path(self, suffix=""):
        return f"{PREFIX}/events/{self.event.pk}/report{suffix}"

    def test_catalog_filters_by_kyiv_start_and_paginates_after_filtering(self):
        inside = self.make_event("Tech evening", self.end - timedelta(seconds=1))
        self.make_event("Tech previous", self.start - timedelta(seconds=1))
        self.make_event("Tech next day", self.end)
        self.make_event("Tech unrelated category", self.start, category=self.other_category)
        self.make_event("Tech draft", self.start, status=Event.Status.DRAFT)
        with patch("unievents.repositories.timezone.now", return_value=self.start - timedelta(days=1)):
            response = self.client.get(f"{PREFIX}/events", {
                "date": "2027-03-28", "category": self.category.name, "q": "tech",
                "sort": "-date", "page": 1, "size": 1,
            })
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual([item["id"] for item in payload["items"]], [str(inside.pk)])
        self.assertEqual((payload["total"], payload["page"], payload["size"]), (2, 1, 1))

    def test_invalid_catalog_dates_return_field_error(self):
        for value in ("2027-02-29", "20270328", "2027-3-28", "2027-03-28T14:00:00"):
            with self.subTest(value=value):
                response = self.client.get(f"{PREFIX}/events", {"date": value})
                self.assertEqual(response.status_code, 422)
                self.assertIn("date", response.json()["details"])

    def test_both_report_formats_enforce_role_and_event_ownership(self):
        for role, status in ((None, 401), (self.attendee, 403), (self.other_organizer, 403),
                             (self.organizer, 200), (self.moderator, 200)):
            self.client.logout()
            if role:
                self.client.force_login(role)
            for suffix in ("", ".csv"):
                with self.subTest(user=role, suffix=suffix):
                    self.assertEqual(self.client.get(self.report_path(suffix)).status_code, status)

    def test_empty_report_returns_zero_counts_and_no_average(self):
        self.client.force_login(self.organizer)
        response = self.client.get(self.report_path())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "eventId": str(self.event.pk), "title": self.event.title,
            "registrations": 0, "confirmed": 0, "pending": 0, "attended": 0,
            "cancelled": 0, "feedbackCount": 0, "averageRating": None,
        })

    def test_report_aggregates_saved_records_and_exports_csv(self):
        statuses = Registration.Status
        attended = Registration.objects.create(user=self.attendee, event=self.event, status=statuses.CONFIRMED)
        Ticket.objects.create(registration=attended, qr_token="used", checked_in_at=timezone.now())
        absent = Registration.objects.create(user=self.absent, event=self.event, status=statuses.CONFIRMED)
        Ticket.objects.create(registration=absent, qr_token="unused")
        Registration.objects.create(user=self.cancelled, event=self.event, status=statuses.CANCELLED)
        Registration.objects.create(user=self.waiting, event=self.event, status=statuses.PENDING)
        Feedback.objects.create(user=self.attendee, event=self.event, rating=5)
        Feedback.objects.create(user=self.absent, event=self.event, rating=4)
        other = self.make_event("Other event", self.end)
        Registration.objects.create(user=self.attendee, event=other, status=statuses.CONFIRMED)
        Feedback.objects.create(user=self.attendee, event=other, rating=1)

        with self.assertNumQueries(1):
            self.assertEqual(event_report_totals(self.event.pk)["registration_count"], 4)
        self.client.force_login(self.organizer)
        response = self.client.get(self.report_path())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "eventId": str(self.event.pk), "title": self.event.title,
            "registrations": 4, "confirmed": 2, "pending": 1, "attended": 1,
            "cancelled": 1, "feedbackCount": 2, "averageRating": 4.5,
        })
        download = self.client.get(self.report_path(".csv"))
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(f'unievents-report-{self.event.pk}.csv', download["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(download.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(rows[1], [str(self.event.pk), "4", "2", "1", "1", "1", "2", "4.5"])
