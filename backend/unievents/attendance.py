from reportlab.graphics.barcode import createBarcodeDrawing
import secrets

from django.db import transaction

from django.http import HttpResponse
from django.utils import timezone

from .events import event_data, require_owner
from .http import ApiError
from .models import Event, Registration, Ticket
from .repositories import catalog, confirmed_count, lock_event


def registration_data(registration):
    ticket = getattr(registration, "ticket", None)
    return {"id": str(registration.pk), "eventId": str(registration.event_id),
            "status": registration.status, "createdAt": registration.created_at,
            "ticket": {"id": str(ticket.pk), "checkedInAt": ticket.checked_in_at} if ticket else None}


def own_registrations(user):
    records = list(Registration.objects.filter(user=user).exclude(status=Registration.Status.CANCELLED)
                   .select_related("ticket").order_by("-created_at"))
    events = {event.pk: event_data(event) for event in catalog().filter(pk__in=[r.event_id for r in records])}
    return [{**registration_data(r), "event": events[r.event_id]} for r in records]


def confirm(registration):
    registration.status = Registration.Status.CONFIRMED
    registration.save(update_fields=["status"])
    ticket = Ticket.objects.create(registration=registration, qr_token=secrets.token_urlsafe(32))
    registration.ticket = ticket


@transaction.atomic
def join_event(user, event_id, waitlist=False):
    event = lock_event(event_id)
    if not event or event.status != Event.Status.PUBLISHED:
        raise ApiError(404, "Опубліковану подію не знайдено.")
    if event.starts_at <= timezone.now():
        raise ApiError(409, "Реєстрацію на подію завершено.")
    registration = Registration.objects.filter(user=user, event_id=event_id).first()
    if registration is not None and registration.status != Registration.Status.CANCELLED:
        raise ApiError(409, "Ви вже зареєстровані на цю подію або перебуваєте у списку очікування.")
    full = confirmed_count(event_id) >= event.capacity
    if full and not waitlist:
        raise ApiError(409, "Вільних місць немає.")
    if registration is None:
        registration = Registration.objects.create(user=user, event=event, status=Registration.Status.PENDING)
    else:
        registration.status = Registration.Status.PENDING
        registration.created_at = timezone.now()
        registration.save(update_fields=["status", "created_at"])
    if not full:
        confirm(registration)
    return registration_data(registration)


def fill_vacancies(event):
    if event.status != Event.Status.PUBLISHED or event.starts_at <= timezone.now():
        return
    free = event.capacity - confirmed_count(event.pk)
    if free <= 0:
        return
    queue = Registration.objects.filter(event=event, status=Registration.Status.PENDING).order_by("created_at", "pk")
    for next_in_line in queue[:free]:
        confirm(next_in_line)


@transaction.atomic
def cancel_registration(user, registration_id):
    own = Registration.objects.filter(pk=registration_id, user=user)
    event_id = own.values_list("event_id", flat=True).first()
    if not event_id:
        raise ApiError(404, "Реєстрацію не знайдено.")
    event = lock_event(event_id)
    registration = own.select_related("ticket").get()
    if registration.status == Registration.Status.CANCELLED:
        return
    ticket = getattr(registration, "ticket", None)
    if ticket and ticket.checked_in_at:
        raise ApiError(409, "Участь уже відмічено на вході.")
    if ticket:
        ticket.delete()
    registration.status = Registration.Status.CANCELLED
    registration.save(update_fields=["status"])
    fill_vacancies(event)


def own_ticket(user, ticket_id):
    ticket = Ticket.objects.filter(pk=ticket_id, registration__user=user,
                                   registration__status=Registration.Status.CONFIRMED).first()
    if not ticket:
        raise ApiError(404, "Квиток не знайдено.")
    return ticket


def qr_image(ticket):
    drawing = createBarcodeDrawing("QR", value=ticket.qr_token, width=158, height=158)
    return HttpResponse(drawing.asString("svg"), content_type="image/svg+xml")


@transaction.atomic
def check_in(user, event_id, qr_token):
    if not isinstance(qr_token, str) or not 1 <= len(qr_token) <= 96:
        raise ApiError(422, "Введіть код квитка.")
    event = require_owner(lock_event(event_id), user)
    if event.status != Event.Status.PUBLISHED:
        raise ApiError(409, "Реєстрація входу доступна для опублікованої події.")
    ticket = Ticket.objects.filter(registration__event=event,
                                   registration__status=Registration.Status.CONFIRMED, qr_token=qr_token).first()
    if not ticket:
        raise ApiError(404, "Квиток цієї події не знайдено.")
    if ticket.checked_in_at:
        raise ApiError(409, "Вхід за цим квитком уже відмічено.")
    ticket.checked_in_at = timezone.now()
    ticket.save(update_fields=["checked_in_at"])
    return {"id": str(ticket.pk), "checkedInAt": ticket.checked_in_at}
