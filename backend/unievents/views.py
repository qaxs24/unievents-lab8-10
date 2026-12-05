from uuid import UUID

from django.db import connection
from django.http import HttpResponse

from . import attendance, events, identity, reports
from .http import ApiError, api, json_body, require_user
from .models import User

MANAGERS = (User.Role.ORGANIZER, User.Role.ADMIN, User.Role.MODERATOR)


def uuid_value(value):
    try:
        return UUID(value)
    except (ValueError, TypeError, AttributeError):
        raise ApiError(400, "Некоректний ідентифікатор UUID.") from None


@api("GET")
def health(request):
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return {"status": "ok", "database": connection.vendor}


@api("GET")
def session(request):
    return identity.session_state(request)


@api("POST")
def signup(request):
    return identity.register(request, json_body(request)), 201


@api("POST")
def signin(request):
    return identity.sign_in(request, json_body(request))


@api("POST")
def signout(request):
    return identity.sign_out(request)


@api("POST")
def account_link(request, kind):
    return identity.request_link(request, json_body(request), kind), 202


@api("POST")
def account_confirm(request, kind, user_id):
    return identity.confirm_link(uuid_value(user_id), json_body(request), kind)


@api("GET")
def user_me(request):
    return identity.profile(require_user(request))


@api("GET")
def lookup_list(request):
    return events.lookups()


@api("GET", "POST")
def event_list(request):
    if request.method == "GET":
        return events.list_events(request.GET, request.user)
    user = require_user(request, *MANAGERS)
    return events.write_event(json_body(request), user), 201


@api("GET")
def managed_event_list(request):
    return events.list_events(request.GET, require_user(request, *MANAGERS), managed=True)


@api("GET")
def event_report(request, event_id, creator):
    user = require_user(request, *MANAGERS)
    return reports.event_report(user, uuid_value(event_id), creator)


@api("GET", "PATCH", "PUT", "DELETE")
def event_item(request, event_id):
    event_id = uuid_value(event_id)
    if request.method == "GET":
        return events.read_event(event_id, request.user)
    user = require_user(request, *MANAGERS)
    if request.method == "DELETE":
        events.delete_event(event_id, user)
        return HttpResponse(status=204)
    data = json_body(request)
    if request.method == "PUT":
        required = {"title", "description", "date", "endsAt", "category", "venueId", "capacity", "status"}
        if missing := sorted(required - data.keys()):
            raise ApiError(422, "Для PUT передайте всі поля події.", {key: "Поле обов’язкове." for key in missing})
    return events.write_event(data, user, event_id)


@api("GET", "POST")
def registration_list(request):
    user = require_user(request, User.Role.PARTICIPANT)
    if request.method == "GET":
        return attendance.own_registrations(user)
    data = json_body(request)
    waitlist = data.get("waitlist", False)
    if type(waitlist) is not bool:
        raise ApiError(422, "Параметр списку очікування має бути логічним.")
    return attendance.join_event(user, uuid_value(data.get("eventId")), waitlist), 201


@api("DELETE")
def registration_item(request, registration_id):
    attendance.cancel_registration(require_user(request, User.Role.PARTICIPANT), uuid_value(registration_id))
    return HttpResponse(status=204)


@api("GET")
def ticket_item(request, ticket_id):
    ticket = attendance.own_ticket(require_user(request, User.Role.PARTICIPANT), uuid_value(ticket_id))
    return {"qrToken": ticket.qr_token, "checkedInAt": ticket.checked_in_at}


@api("GET")
def ticket_svg(request, ticket_id):
    ticket = attendance.own_ticket(require_user(request, User.Role.PARTICIPANT), uuid_value(ticket_id))
    return attendance.qr_image(ticket)


@api("POST")
def ticket_check_in(request, event_id):
    user = require_user(request, *MANAGERS)
    return attendance.check_in(user, uuid_value(event_id), json_body(request).get("qrToken"))
