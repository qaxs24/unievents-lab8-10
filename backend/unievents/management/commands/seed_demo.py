from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from unievents.models import Category, Event, User, Venue

DEMO_PASSWORD = "UniEvents!Demo2026"
DEMO_ACCOUNTS = (
    ("iryna@unievents.example", "Ірина Олійник", User.Role.PARTICIPANT),
    ("andrii@unievents.example", "Андрій Коваль", User.Role.ORGANIZER),
)
DEMO_EVENTS = (
    ("День відкритих дверей", "Знайомство", "Головний корпус", "Актова зала", 200, 250, 7, 10,
     "Відкрий університет зсередини. Знайомся з викладачами, відвідуй лабораторії та знаходь відповіді на запитання про навчання."),
    ("Хакатон UniTech", "Технології", "ІТ-простір", "Аудиторія 204", 80, 90, 12, 9,
     "Два дні, одна команда і твоя наступна велика ідея. Створюй прототип, отримуй підтримку менторів і презентуй рішення."),
    ("Дизайн, що працює", "Майстер-клас", "Креативна студія", "Корпус 2", 30, 40, 16, 14,
     "Практичний воркшоп із доступного дизайну інтерфейсів. Від першого ескізу до інтерактивного прототипу."),
    ("Вечір нових знайомств", "Спільнота", "Студентський простір", "", 60, 80, 19, 17,
     "Настільні ігри, короткі знайомства та розмови про те, що захоплює. Приходь сам або разом із друзями."),
)


class Command(BaseCommand):
    help = "Create sample events and local demonstration accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data are available only with UNIEVENTS_DEBUG=1.")
        for email, name, role in DEMO_ACCOUNTS:
            if not User.objects.filter(email=email).exists():
                User.objects.create_user(email, DEMO_PASSWORD, name=name, role=role, email_verified=True)
        organizer = User.objects.get(email=DEMO_ACCOUNTS[1][0])
        local = timezone.localtime(timezone=ZoneInfo("Europe/Kyiv"))
        for title, category_name, building, room, capacity, venue_capacity, days, hour, description in DEMO_EVENTS:
            category, _ = Category.objects.get_or_create(name=category_name)
            venue, _ = Venue.objects.get_or_create(building=building, room=room, defaults={"capacity": venue_capacity})
            starts = (local + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
            Event.objects.get_or_create(organizer=organizer, title=title, defaults={
                "category": category, "venue": venue, "capacity": capacity, "description": description,
                "starts_at": starts, "ends_at": starts + timedelta(hours=2),
            })
        self.stdout.write(self.style.SUCCESS("Користувачів і події для демонстрації підготовлено."))
