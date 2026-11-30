from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import IntegrityError

from unievents.models import User


class Command(BaseCommand):
    help = "Provision a verified account with the given role."

    def add_arguments(self, parser):
        parser.add_argument("email")
        parser.add_argument("--name", required=True)
        parser.add_argument("--role", choices=User.Role.values, required=True)

    def handle(self, *args, **options):
        email = options["email"].strip().casefold()
        name = options["name"].strip()
        password = getpass("Пароль: ")
        if password != getpass("Повторіть пароль: "):
            raise CommandError("Паролі не збігаються.")
        if not 2 <= len(name) <= 120 or len(email) > 255 or len(password) > 128:
            raise CommandError("Перевірте довжину імені, адреси або пароля.")
        user = User(name=name, email=email, role=options["role"], email_verified=True)
        try:
            validate_email(email)
            validate_password(password, user)
            user.set_password(password)
            user.save()
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        except IntegrityError as exc:
            raise CommandError("Обліковий запис із цією адресою вже існує.") from exc
        self.stdout.write(self.style.SUCCESS("Акаунт створено."))
