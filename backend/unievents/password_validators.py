from django.core.exceptions import ValidationError


class RequiredCharacterClassesValidator:
    def validate(self, password, user=None):
        missing = []
        if not any(char.isupper() for char in password):
            missing.append("велику літеру")
        if not any(char.islower() for char in password):
            missing.append("малу літеру")
        if not any(char.isdigit() for char in password):
            missing.append("цифру")
        if not any(not char.isalnum() and not char.isspace() for char in password):
            missing.append("спеціальний символ")
        if missing:
            raise ValidationError("Пароль має містити: %(missing)s.", code="missing_character_classes", params={"missing": ", ".join(missing)})

    def get_help_text(self):
        return "Пароль має містити великі й малі літери, цифру та спеціальний символ."

