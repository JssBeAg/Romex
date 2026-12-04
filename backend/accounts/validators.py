from django.core.exceptions import ValidationError

from common.limits import PASSWORD_MAX


class MaximumLengthValidator:
    """Rejects a password longer than the system limit (Django only has a minimum)."""

    def __init__(self, max_length=PASSWORD_MAX):
        self.max_length = max_length

    def validate(self, password, user=None):
        if len(password) > self.max_length:
            raise ValidationError(
                f"La contraseña no puede tener más de {self.max_length} caracteres.",
                code="password_too_long",
            )

    def get_help_text(self):
        return f"Tu contraseña no puede tener más de {self.max_length} caracteres."
