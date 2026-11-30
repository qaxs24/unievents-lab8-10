from datetime import timedelta

from django.db import connection, transaction
from django.db.models import Q, Value
from django.db.models.deletion import ProtectedError
from django.db.models.functions import Collate
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .http import ApiError
from .models import Category, Event, User, Venue
from .repositories import catalog, confirmed_count, lock_event

ART = {
    "Знайомство": ("sage", "Знайди свій напрям"),
    "Технології": ("peach", "Ідеї стають кодом"),
    "Майстер-клас": ("lavender", "Від ескізу до досвіду"),
    "Спільнота": ("sand", "Твої люди поруч"),
}


def event_data(event):
    tone, tag = ART.get(event.category.name, ("sage", "Університетські події"))
    return {
        "id": str(event.pk), "title": event.title, "description": event.description,
        "category": event.category.name, "venueId": event.venue_id, "location": event.venue.label if event.venue else "",
        "date": event.starts_at.isoformat(), "endsAt": event.ends_at.isoformat(), "capacity": event.capacity,
        "participants": event.participants, "status": event.status,
        "organizer": event.organizer.name, "organizerId": str(event.organizer_id), "tone": tone, "tag": tag,
    }


def list_events(query, user, *, managed=False):
    events = catalog()
    if not managed:
        events = events.filter(status=Event.Status.PUBLISHED, ends_at__gt=timezone.now())
    elif user.role == User.Role.ORGANIZER:
        events = events.filter(organizer=user)
    if search := query.get("q", "").strip()[:180]:
        title, building, room = "title", "venue__building", "venue__room"
        if connection.vendor == "postgresql":
            events = events.alias(
                search_title=Collate(title, "und-x-icu"),
                search_building=Collate(building, "und-x-icu"),
                search_room=Collate(room, "und-x-icu"),
            )
            title, building, room = "search_title", "search_building", "search_room"
            search = Collate(Value(search), "und-x-icu")
        events = events.filter(
            Q(**{title + "__icontains": search})
            | Q(**{building + "__icontains": search})
            | Q(**{room + "__icontains": search})
        )
    if category := query.get("category"):
        events = events.filter(category__name=category)
    order = query.get("sort", "date")
    if order not in {"date", "-date", "title"}:
        raise ApiError(422, "Невідоме сортування.")
    events = events.order_by({"date": "starts_at", "-date": "-starts_at", "title": "title"}[order], "pk")
    if "page" in query or "size" in query:
        try:
            page, size = int(query.get("page", "1")), int(query.get("size", "20"))
        except ValueError:
            raise ApiError(422, "Некоректні параметри сторінки.") from None
        if not 1 <= page <= 100000 or not 1 <= size <= 100:
            raise ApiError(422, "Сторінка має бути додатною, розмір від 1 до 100.")
        return {"items": [event_data(event) for event in events[(page - 1) * size:page * size]],
                "total": events.count(), "page": page, "size": size}
    return [event_data(event) for event in events]


def read_event(event_id, user):
    event = catalog().filter(pk=event_id).first()
    if not event or (event.status != Event.Status.PUBLISHED and not can_manage(user, event)):
        raise ApiError(404, "Подію не знайдено.")
    return event_data(event)


def can_manage(user, event):
    return user.is_authenticated and user.email_verified and (
        user.role in (User.Role.ADMIN, User.Role.MODERATOR) or
        (user.role == User.Role.ORGANIZER and event.organizer_id == user.pk)
    )


def require_owner(event, user):
    if event is None:
        raise ApiError(404, "Подію не знайдено.")
    if not can_manage(user, event):
        raise ApiError(403, "Можна керувати лише власними подіями.")
    return event


def date_value(raw):
    if not isinstance(raw, str) or len(raw) > 40:
        return None
    try:
        dt = parse_datetime(raw)
    except ValueError:
        return None
    return dt if dt and timezone.is_aware(dt) else None


def validated(data, event):
    details, fields = {}, {}
    for external, column, minimum, maximum in (("title", "title", 5, 180), ("description", "description", 1, 5000)):
        raw = data.get(external, getattr(event, column, None))
        if not isinstance(raw, str) or not minimum <= len(raw.strip()) <= maximum:
            details[external] = f"Вкажіть від {minimum} до {maximum} символів."
        else:
            fields[column] = raw.strip()
    starts = date_value(data.get("date")) if "date" in data else getattr(event, "starts_at", None)
    if not starts or ((event is None or starts != event.starts_at) and starts <= timezone.now()):
        details["date"] = "Вкажіть майбутній час початку з часовим поясом."
    ends = date_value(data.get("endsAt")) if "endsAt" in data else (
        event.ends_at if event is not None and "date" not in data else (starts + timedelta(hours=2) if starts else None)
    )
    if not ends or not starts or ends <= starts:
        details["endsAt"] = "Час завершення має бути після початку."
    capacity = data.get("capacity", getattr(event, "capacity", None))
    if type(capacity) is not int or not 1 <= capacity <= 100000:
        details["capacity"] = "Місткість має бути цілим числом від 1 до 100000."
    name = data.get("category", event.category.name if event else None)
    category = Category.objects.filter(name=name, is_active=True).first() if isinstance(name, str) and len(name) <= 80 else None
    if category is None:
        details["category"] = "Оберіть доступну категорію."
    venue_id = data.get("venueId", getattr(event, "venue_id", None))
    venue = Venue.objects.select_for_update().filter(pk=venue_id).first() if type(venue_id) is int and 0 < venue_id < 2**63 else None
    if venue is None:
        details["venueId"] = "Оберіть місце з переліку."
    elif "capacity" not in details and capacity > venue.capacity:
        details["capacity"] = f"Місткість цього приміщення становить {venue.capacity}."
    status = data.get("status", event.status if event else Event.Status.PUBLISHED)
    if status not in Event.Status.values:
        details["status"] = "Оберіть допустимий статус події."
    if details:
        raise ApiError(422, "Перевірте дані події.", details)
    return {**fields, "category": category, "venue": venue, "starts_at": starts, "ends_at": ends,
            "capacity": capacity, "status": status}


@transaction.atomic
def write_event(data, user, event_id=None):
    event = require_owner(lock_event(event_id), user) if event_id else None
    fields = validated(data, event)
    if event and fields["capacity"] < confirmed_count(event_id):
        raise ApiError(409, "Місткість менша за кількість підтверджених учасників.")
    if fields["status"] == Event.Status.PUBLISHED:
        overlaps = Event.objects.filter(venue=fields["venue"], status=Event.Status.PUBLISHED,
                                        starts_at__lt=fields["ends_at"], ends_at__gt=fields["starts_at"])
        if overlaps.exclude(pk=event_id).exists():
            raise ApiError(409, "Це приміщення вже заброньовано на цей час.")
    if event is None:
        event = Event.objects.create(organizer=user, **fields)
    else:
        for name, value in fields.items():
            setattr(event, name, value)
        event.save(update_fields=fields)
    from .attendance import fill_vacancies

    fill_vacancies(event)
    return event_data(catalog().get(pk=event.pk))


@transaction.atomic
def delete_event(event_id, user):
    event = require_owner(lock_event(event_id), user)
    try:
        event.delete()
    except ProtectedError:
        raise ApiError(409, "Подію зі збереженими реєстраціями або пов’язаними даними видалити не можна.") from None


def lookups():
    return {"categories": list(Category.objects.filter(is_active=True).order_by("name").values_list("name", flat=True)),
            "venues": [{"id": venue.id, "label": venue.label, "capacity": venue.capacity}
                       for venue in Venue.objects.order_by("building", "room")]}
