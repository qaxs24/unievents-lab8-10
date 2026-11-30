"""Account service adapted from accounts/security.py in security-lab6."""
import ipaddress
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .http import ApiError
from .models import LoginAttempt, LoginLimit, User


class ActivationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "unievents.activate"

    def _make_hash_value(self, user, timestamp):
        return super()._make_hash_value(user, timestamp) + str(user.email_verified)


activation_tokens = ActivationTokenGenerator()


def profile(user):
    if not user.is_authenticated:
        return None
    return {"id": str(user.pk), "name": user.name, "email": user.email, "role": user.role,
            "emailVerified": user.email_verified}


def session_state(request):
    return {"user": profile(request.user), "csrfToken": get_token(request)}


def email_value(data):
    raw = data.get("email")
    email = raw.strip().casefold() if isinstance(raw, str) else ""
    try:
        if len(email) > 255:
            raise ValidationError("Email is too long")
        validate_email(email)
    except ValidationError:
        raise ApiError(422, "Перевірте електронну адресу.", {"email": ["Вкажіть коректну адресу."]}) from None
    return email


def valid_password(data, user):
    password = data.get("password")
    if not isinstance(password, str) or len(password) > 128:
        raise ApiError(422, "Перевірте пароль.", {"password": ["Вкажіть до 128 символів."]})
    try:
        validate_password(password, user)
    except ValidationError as exc:
        raise ApiError(422, "Перевірте пароль.", {"password": exc.messages}) from None
    return password


def client_ip(request):
    try:
        return str(ipaddress.ip_address(request.META.get("REMOTE_ADDR", "")))
    except ValueError:
        return None


def digest(value):
    return salted_hmac("unievents.login_limit", value, algorithm="sha256").hexdigest()


def login_limits(request, email):
    return [(digest("account:" + email), settings.LOGIN_FAILURE_LIMIT),
            (digest("ip:" + str(client_ip(request))), settings.IP_FAILURE_LIMIT)]


def audit(request, email, result):
    LoginAttempt.objects.create(email=email, ip=client_ip(request), result=result)


@transaction.atomic
def record_failure(limits):
    now = timezone.now()
    window = timedelta(seconds=settings.LOGIN_LOCK_SECONDS)
    for key, maximum in limits:
        row, _ = LoginLimit.objects.select_for_update().get_or_create(key=key, defaults={"window_started": now})
        if row.locked_until and row.locked_until > now:
            continue
        if row.window_started <= now - window:
            row.window_started = now
            row.failures = 0
            row.locked_until = None
        row.failures += 1
        if row.failures >= maximum:
            row.locked_until = now + window
        row.save()


def limit_delivery(request):
    now = timezone.now()
    key = digest("email-requests:" + str(client_ip(request)))
    with transaction.atomic():
        row, _ = LoginLimit.objects.select_for_update().get_or_create(key=key, defaults={"window_started": now})
        if row.window_started <= now - timedelta(minutes=15):
            row.window_started = now
            row.failures = 0
        row.failures += 1
        row.save()
    if row.failures > 10:
        raise ApiError(429, "Забагато запитів. Спробуйте через 15 хвилин.")


def deliver(user, kind):
    if kind == "activate":
        title, generator = "Підтвердьте адресу UniEvents", activation_tokens
    else:
        title, generator = "Відновлення доступу до UniEvents", default_token_generator
    link = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/#/{kind}/{user.pk}/{generator.make_token(user)}"
    send_mail(title, f"{title}. Посилання дійсне 30 хвилин.\n\n{link}", settings.DEFAULT_FROM_EMAIL, [user.email])


def register(request, data):
    if request.user.is_authenticated:
        raise ApiError(409, "Спочатку вийдіть із поточного облікового запису.")
    email = email_value(data)
    name = data.get("name")
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 120:
        raise ApiError(422, "Перевірте ім’я.", {"name": ["Довжина від 2 до 120 символів."]})
    user = User(name=name.strip(), email=email, role=User.Role.PARTICIPANT)
    user.set_password(valid_password(data, user))
    limit_delivery(request)
    try:
        with transaction.atomic():
            user.save()
    except IntegrityError:
        raise ApiError(409, "Акаунт із такою адресою вже існує.") from None
    deliver(user, "activate")
    return {"message": "На вашу електронну адресу надіслано посилання для активації."}


def sign_in(request, data):
    email = email_value(data)
    password = data.get("password")
    if not isinstance(password, str) or not 1 <= len(password) <= 128:
        raise ApiError(422, "Вкажіть пароль.")
    limits = login_limits(request, email)
    locked = LoginLimit.objects.filter(key__in=[key for key, _ in limits], locked_until__gt=timezone.now())
    if locked.exists():
        audit(request, email, "locked")
        raise ApiError(429, "Забагато невдалих спроб. Спробуйте через 15 хвилин.")
    user = authenticate(request, email=email, password=password)
    if user is None:
        record_failure(limits)
        audit(request, email, "invalid")
        raise ApiError(401, "Електронна адреса або пароль неправильні.")
    if not user.email_verified:
        audit(request, email, "unverified")
        raise ApiError(403, "Спочатку підтвердьте електронну адресу.")
    LoginLimit.objects.filter(key=limits[0][0]).delete()
    login(request, user)
    audit(request, email, "success")
    return session_state(request)


def sign_out(request):
    logout(request)
    return session_state(request)


def request_link(request, data, kind):
    email = email_value(data)
    limit_delivery(request)
    user = User.objects.filter(email=email, is_active=True, email_verified=(kind == "reset")).first()
    if user:
        deliver(user, kind)
    return {"message": "Якщо для цієї адреси доступна дія, посилання надійде на пошту."}


@transaction.atomic
def confirm_link(user_id, data, kind):
    user = User.objects.select_for_update().filter(pk=user_id, is_active=True).first()
    token = data.get("token")
    generator = activation_tokens if kind == "activate" else default_token_generator
    if user is None or not isinstance(token, str) or len(token) > 128 or not generator.check_token(user, token):
        raise ApiError(400, "Посилання недійсне або строк його дії закінчився.")
    if kind == "activate":
        user.email_verified = True
        user.save(update_fields=["email_verified"])
        return {"message": "Адресу підтверджено. Тепер можна увійти."}
    user.set_password(valid_password(data, user))
    user.save(update_fields=["password"])
    return {"message": "Пароль оновлено. Увійдіть із новим паролем."}
