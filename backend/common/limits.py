"""
Input limits of the whole system, in one place.

The screens carry the same numbers (frontend/src/lib/limits.ts) so the browser stops typing at the
limit; the API checks them again because a request does not have to come from a screen.
"""

import re

ENROLLMENT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")  # what a matrícula can contain
PASSWORD_MAX = 64  # characters (the minimum, 8, is Django's MinimumLengthValidator)
ENROLLMENT_MAX = 30  # characters of a matrícula (the length of the database column)
SEARCH_MAX = 100  # characters in any search box
MILEAGE_MAX = 10_000_000  # km of a unit
LONG_TEXT_MAX = 2000  # characters in free-text fields: descriptions, causes, observations, trips


def as_text(value):
    """
    A text field of a request, trimmed. Anything that is not text (null, lists, objects, booleans)
    counts as empty instead of being saved as "None" or "[]", and NUL characters are dropped
    (PostgreSQL cannot store them).
    """
    if value is None or isinstance(value, (list, dict, bool)):
        return ""
    return str(value).replace("\x00", "").strip()


def search_text(params):
    """The search text of a request (`?q=`), trimmed and cut to the limit."""
    return as_text(params.get("q", ""))[:SEARCH_MAX].strip()


def too_long(value, limit=LONG_TEXT_MAX):
    """The field error for a text over the limit, or None when it fits."""
    if len(value) > limit:
        return f"Máximo {limit} caracteres (tiene {len(value)})."
    return None
