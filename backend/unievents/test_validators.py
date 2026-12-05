from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from .validators import event_date, valid_capacity


class EventDateTests(SimpleTestCase):
    def test_date_with_offset(self):
        expected = datetime(2026, 12, 12, 12, tzinfo=timezone(timedelta(hours=2)))
        self.assertEqual(event_date("2026-12-12T12:00:00+02:00"), expected)

    def test_date_in_utc(self):
        self.assertEqual(event_date("2026-12-12T10:00:00Z"), datetime(2026, 12, 12, 10, tzinfo=timezone.utc))

    def test_date_without_timezone(self):
        self.assertIsNone(event_date("2026-12-12T12:00:00"))

    def test_impossible_date(self):
        self.assertIsNone(event_date("2026-02-30T12:00:00+02:00"))

    def test_wrong_type_or_length(self):
        for value in (None, 20261212, "1" * 41):
            with self.subTest(value=value):
                self.assertIsNone(event_date(value))


class CapacityTests(SimpleTestCase):
    def test_capacity_boundaries(self):
        self.assertTrue(valid_capacity(1))
        self.assertTrue(valid_capacity(100_000))

    def test_capacity_outside_range(self):
        self.assertFalse(valid_capacity(0))
        self.assertFalse(valid_capacity(100_001))

    def test_capacity_is_strictly_integer(self):
        for value in (True, 42.0, "42"):
            with self.subTest(value=value):
                self.assertFalse(valid_capacity(value))
