from django.db.models import Count, Q

from .models import Event, Registration


def catalog(conditions=None):
    events = Event.objects.select_related("category", "venue", "organizer").annotate(
        participants=Count("registrations", filter=Q(registrations__status=Registration.Status.CONFIRMED))
    )
    return events.filter(conditions) if conditions is not None else events


def lock_event(event_id):
    return Event.objects.select_for_update().filter(pk=event_id).first()


def confirmed_count(event_id):
    return Registration.objects.filter(event_id=event_id, status=Registration.Status.CONFIRMED).count()
