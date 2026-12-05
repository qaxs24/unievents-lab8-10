from django.db import connection
from django.db.models import Avg, Count, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce, Collate
from django.utils import timezone

from .models import Event, Feedback, Registration

CATALOG_ORDERS = {"date": "starts_at", "-date": "-starts_at", "title": "title"}


def catalog(conditions=None):
    events = Event.objects.select_related("category", "venue", "organizer").annotate(
        participants=Count("registrations", filter=Q(registrations__status=Registration.Status.CONFIRMED))
    )
    return events.filter(conditions) if conditions is not None else events


def find_catalog_events(*, public_only, organizer_id=None, search="", category=None,
                        day_bounds=None, order="date", page=None, size=None):
    events = catalog()
    if public_only:
        events = events.filter(status=Event.Status.PUBLISHED, ends_at__gt=timezone.now())
    elif organizer_id is not None:
        events = events.filter(organizer_id=organizer_id)
    if search:
        events = search_catalog(events, search)
    if category:
        events = events.filter(category__name=category)
    if day_bounds:
        starts, ends = day_bounds
        events = events.filter(starts_at__gte=starts, starts_at__lt=ends)
    events = events.order_by(CATALOG_ORDERS[order], "pk")
    if page is None:
        return list(events), None
    return list(events[(page - 1) * size:page * size]), events.count()


def search_catalog(events, search):
    title, building, room = "title", "venue__building", "venue__room"
    if connection.vendor == "postgresql":
        events = events.alias(
            search_title=Collate(title, "und-x-icu"),
            search_building=Collate(building, "und-x-icu"),
            search_room=Collate(room, "und-x-icu"),
        )
        title, building, room = "search_title", "search_building", "search_room"
        search = Collate(Value(search), "und-x-icu")
    return events.filter(
        Q(**{title + "__icontains": search})
        | Q(**{building + "__icontains": search})
        | Q(**{room + "__icontains": search})
    )


def report_event(event_id):
    return Event.objects.only("id", "organizer_id").filter(pk=event_id).first()


def event_report_totals(event_id):
    feedback = Feedback.objects.filter(event_id=OuterRef("pk")).order_by().values("event_id").annotate(
        review_count=Count("pk"), average=Avg("rating"),
    )
    return Event.objects.filter(pk=event_id).values("id", "title").annotate(
        registration_count=Count("registrations"),
        confirmed_count=Count("registrations", filter=Q(registrations__status=Registration.Status.CONFIRMED)),
        pending_count=Count("registrations", filter=Q(registrations__status=Registration.Status.PENDING)),
        cancelled_count=Count("registrations", filter=Q(registrations__status=Registration.Status.CANCELLED)),
        attended_count=Count("registrations__ticket", filter=Q(
            registrations__status=Registration.Status.CONFIRMED,
            registrations__ticket__checked_in_at__isnull=False,
        )),
        feedback_count=Coalesce(Subquery(feedback.values("review_count")), 0),
        average_rating=Subquery(feedback.values("average")),
    ).first()


def lock_event(event_id):
    return Event.objects.select_for_update().filter(pk=event_id).first()


def confirmed_count(event_id):
    return Registration.objects.filter(event_id=event_id, status=Registration.Status.CONFIRMED).count()
