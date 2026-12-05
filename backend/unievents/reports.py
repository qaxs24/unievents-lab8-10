import csv
from abc import ABC, abstractmethod

from django.http import HttpResponse, JsonResponse

from .events import require_owner
from .http import ApiError
from .repositories import event_report_totals, report_event


METRICS = (
    ("registrations", "Усього реєстрацій"),
    ("confirmed", "Підтверджено"),
    ("pending", "У списку очікування"),
    ("attended", "Відмічено на вході"),
    ("cancelled", "Скасовано"),
    ("feedbackCount", "Кількість відгуків"),
    ("averageRating", "Середня оцінка"),
)


class EventReport(ABC):
    @abstractmethod
    def render(self, data):
        """Return the report as an HTTP response."""


class JsonEventReport(EventReport):
    def render(self, data):
        return JsonResponse(data, json_dumps_params={"ensure_ascii": False})


class CsvEventReport(EventReport):
    def render(self, data):
        event_id = data["eventId"]
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="unievents-report-{event_id}.csv"'
        response.write("\ufeff")
        writer = csv.writer(response, delimiter=";")
        writer.writerow(["ID події", *(label for _, label in METRICS)])
        writer.writerow([event_id, *(data[key] for key, _ in METRICS)])
        return response


class EventReportCreator(ABC):
    def generate(self, data):
        return self.create_report().render(data)

    @abstractmethod
    def create_report(self) -> EventReport:
        """Choose the product used by generate."""


class JsonEventReportCreator(EventReportCreator):
    def create_report(self):
        return JsonEventReport()


class CsvEventReportCreator(EventReportCreator):
    def create_report(self):
        return CsvEventReport()


def event_report(user, event_id, creator):
    require_owner(report_event(event_id), user)
    totals = event_report_totals(event_id)
    if totals is None:
        raise ApiError(404, "Подію не знайдено.")
    average = totals["average_rating"]
    return creator.generate({
        "eventId": str(event_id),
        "title": totals["title"],
        "registrations": totals["registration_count"],
        "confirmed": totals["confirmed_count"],
        "pending": totals["pending_count"],
        "attended": totals["attended_count"],
        "cancelled": totals["cancelled_count"],
        "feedbackCount": totals["feedback_count"],
        "averageRating": round(average, 2) if average is not None else None,
    })
