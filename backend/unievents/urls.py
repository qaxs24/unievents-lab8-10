from django.urls import path

from . import views
from .reports import CsvEventReportCreator, JsonEventReportCreator

prefix = "api/v1/"
urlpatterns = [
    path(prefix + "health", views.health),
    path(prefix + "auth/session", views.session),
    path(prefix + "auth/register", views.signup),
    path(prefix + "auth/login", views.signin),
    path(prefix + "auth/logout", views.signout),
    path(prefix + "auth/activation-link", views.account_link, {"kind": "activate"}),
    path(prefix + "auth/reset-link", views.account_link, {"kind": "reset"}),
    path(prefix + "auth/activate/<str:user_id>", views.account_confirm, {"kind": "activate"}),
    path(prefix + "auth/reset/<str:user_id>", views.account_confirm, {"kind": "reset"}),
    path(prefix + "users/me", views.user_me),
    path(prefix + "lookups", views.lookup_list),
    path(prefix + "events", views.event_list),
    path(prefix + "events/managed", views.managed_event_list),
    path(prefix + "events/<str:event_id>", views.event_item),
    path(prefix + "events/<str:event_id>/report", views.event_report, {"creator": JsonEventReportCreator()}),
    path(prefix + "events/<str:event_id>/report.csv", views.event_report, {"creator": CsvEventReportCreator()}),
    path(prefix + "events/<str:event_id>/check-in", views.ticket_check_in),
    path(prefix + "registrations", views.registration_list),
    path(prefix + "registrations/<str:registration_id>", views.registration_item),
    path(prefix + "tickets/<str:ticket_id>", views.ticket_item),
    path(prefix + "tickets/<str:ticket_id>/qr.svg", views.ticket_svg),
]
handler404 = "unievents.http.not_found"
