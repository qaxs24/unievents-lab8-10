import json
import logging
import uuid
from functools import wraps

from django.core.exceptions import RequestDataTooBig
from django.db import IntegrityError, OperationalError
from django.http import HttpResponse, JsonResponse


log = logging.getLogger("unievents.api")


class ApiError(Exception):
    def __init__(self, status, message, details=None):
        self.status = status
        self.message = message
        self.details = details


def error_response(status, message, details=None):
    payload = {"status": status, "message": message}
    if details:
        payload["details"] = details
    return JsonResponse(payload, status=status)


def csrf_failure(request, reason=""):
    return error_response(403, "Перевірка CSRF не пройшла. Оновіть сторінку й повторіть дію.")


def not_found(request, exception=None):
    return error_response(404, "Маршрут не знайдено.")


class RequestMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = uuid.uuid4().hex
        response = self.get_response(request)
        response["X-Request-ID"] = request.request_id
        response["Cache-Control"] = "no-store"
        if response.status_code == 404 and request.path_info.startswith("/api/") and "application/json" not in response["Content-Type"]:
            response = not_found(request)
            response["X-Request-ID"] = request.request_id
            response["Cache-Control"] = "no-store"
        log.info("%s %s %s %s", request.request_id, request.method, request.path_info.split("/")[3:4], response.status_code)
        return response


def json_body(request):
    if request.content_type != "application/json":
        raise ApiError(400, "Очікується тіло запиту у форматі JSON.")
    try:
        data = json.loads(request.body)
    except (UnicodeError, ValueError):
        raise ApiError(400, "Некоректний JSON.") from None
    if not isinstance(data, dict):
        raise ApiError(400, "Тіло запиту має бути об’єктом JSON.")
    return data


def require_user(request, *roles):
    if not request.user.is_authenticated:
        raise ApiError(401, "Для цієї дії потрібно увійти.")
    if not request.user.email_verified:
        raise ApiError(403, "Підтвердьте електронну адресу.")
    if roles and request.user.role not in roles:
        raise ApiError(403, "Недостатньо прав для цієї дії.")
    return request.user


def api(*methods):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if request.method not in methods:
                response = error_response(405, "Метод не підтримується.")
                response["Allow"] = ", ".join(methods)
                return response
            try:
                result = view(request, *args, **kwargs)
                if isinstance(result, HttpResponse):
                    return result
                payload, status = result if isinstance(result, tuple) else (result, 200)
                return JsonResponse(payload, status=status, safe=not isinstance(payload, list))
            except ApiError as exc:
                return error_response(exc.status, exc.message, exc.details)
            except RequestDataTooBig:
                return error_response(413, "Тіло запиту завелике.")
            except IntegrityError:
                log.warning("Database constraint rejected request %s", request.request_id)
                return error_response(409, "Операція конфліктує зі збереженими даними.")
            except OperationalError:
                log.exception("Database unavailable for request %s", request.request_id)
                return error_response(503, "База даних тимчасово недоступна.")
            except Exception:
                log.exception("Unexpected failure for request %s", request.request_id)
                return error_response(500, "Не вдалося виконати запит.")
        return wrapped
    return decorator
