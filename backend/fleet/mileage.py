"""The kilometraje a new checklist or maintenance of a unit cannot go below."""

import datetime

from django.db.models import Max

from .models import Checklist, Maintenance, Unit


def lowest_allowed_mileage(unit, date):
    """
    The highest km already on record for the unit up to `date`: checklists and maintenances dated on
    or before it, and the unit's own mileage when the date is today. An older record (a service
    entered late) is only compared with what happened before it. None when there is nothing yet.
    """
    known = [
        Checklist.objects.filter(unit=unit, date__lte=date).aggregate(m=Max("recorded_mileage"))["m"],
        Maintenance.objects.filter(unit=unit, date__lte=date).aggregate(m=Max("service_mileage"))["m"],
    ]
    if date >= datetime.date.today():
        known.append(unit.mileage)
    known = [k for k in known if k is not None]
    return max(known) if known else None


def mileage_error(unit, date, mileage):
    """The error message when `mileage` is below the last known one, or None."""
    lowest = lowest_allowed_mileage(unit, date)
    if lowest is not None and mileage < lowest:
        return f"No puede ser menor a {lowest:,} km, el último kilometraje registrado de la unidad."
    return None


def raise_unit_mileage(unit_id, mileage):
    """
    The odometer of the unit (Unit.mileage) is the latest reading, so a checklist that reads more
    kilometers than it has moves it up. It never goes down: a checklist entered late, or corrected to a
    lower figure, says nothing about where the odometer is now. One conditional UPDATE, so two checklists
    saved at once cannot leave the lower one standing. Returns True when the unit was changed.
    """
    return Unit.objects.filter(pk=unit_id, mileage__lt=mileage).update(mileage=mileage) > 0
