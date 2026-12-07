"""
The plate in force is unique, step 2 of 3 (data): fill in the new column and, before the unique index
of 0050 exists, leave at most one assignment in force per plate identifier.

  - plate_key of every assignment = its plate's identifier without spaces or hyphens, in uppercase.
  - When several units have the same identifier in force (the same plate from different states, or
    written differently), the assignment with the latest start date stays in force (on a tie, the
    newest row); the others get end date = today (Mexico City), or their own start date if that is
    later. Those units are left without a current plate until the manager assigns them the right one.

No row is deleted. Idempotent: a second run finds nothing to close. No reverse is needed: undoing it
leaves the data as it is (a closed assignment is valid history either way).
"""

import re

from django.db import migrations
from django.utils import timezone


def clean_key(identifier):
    # The same rule as fleet.models.plate_key (a migration must not import the models)
    return re.sub(r"[\s-]+", "", str(identifier)).upper()


def fill_keys_and_close_duplicates(UnitLicensePlate, today):
    """Returns how many assignments were closed. Also used by the tests."""
    for assignment in UnitLicensePlate.objects.select_related("license_plate"):
        key = clean_key(assignment.license_plate.identifier)
        if assignment.plate_key != key:
            assignment.plate_key = key
            assignment.save(update_fields=["plate_key"])

    closed = 0
    kept = set()
    for assignment in UnitLicensePlate.objects.filter(end_date__isnull=True).order_by("plate_key", "-start_date", "-id"):
        if assignment.plate_key not in kept:
            kept.add(assignment.plate_key)  # the most recent one stays in force
            continue
        # An assignment that (wrongly) starts in the future cannot end before it starts
        assignment.end_date = max(today, assignment.start_date)
        assignment.save(update_fields=["end_date"])
        closed += 1
    return closed


def forwards(apps, schema_editor):
    UnitLicensePlate = apps.get_model("fleet", "UnitLicensePlate")
    fill_keys_and_close_duplicates(UnitLicensePlate, timezone.localdate())


class Migration(migrations.Migration):
    dependencies = [("fleet", "0048_placa_vigente_unica_clave")]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
