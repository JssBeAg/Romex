"""The plate in force is unique: two units cannot have the same one at the same time, whatever the state."""

import datetime

from django.db import IntegrityError, transaction

from fleet.models import LicensePlate, Unit, UnitLicensePlate, UnitModel, plate_key

from .base import ApiTestCase, today

STATE = "Coahuila de Zaragoza"
OTHER_STATE = "Jalisco"


class UniqueCurrentPlateTest(ApiTestCase):
    def payload(self, number, identifier, state=STATE, **extra):
        data = {
            "economic_number": number,
            "unit_model_id": UnitModel.objects.first().pk,
            "mileage": "100",
            "plate": {"identifier": identifier, "state": state, "start_date": today()},
        }
        data.update(extra)
        return data

    def create(self, number, identifier, state=STATE):
        return self.g.post_json("/api/unidades/", self.payload(number, identifier, state))

    def test_the_same_plate_cannot_be_current_on_two_units(self):
        self.assertEqual(self.create("U-1", "ABC123").status_code, 201)
        r = self.create("U-2", "ABC123")
        self.assertEqual(r.status_code, 400)
        self.assertIn("U-1", r.json()["errors"]["plate_identifier"][0])

    def test_the_same_identifier_from_another_state_is_the_same_plate(self):
        self.assertEqual(self.create("U-1", "ABC123", STATE).status_code, 201)
        r = self.create("U-2", "ABC123", OTHER_STATE)
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn("plate_identifier", r.json()["errors"])
        self.assertFalse(Unit.objects.filter(economic_number="U-2").exists())

    def test_case_spaces_and_hyphens_do_not_make_another_plate(self):
        self.assertEqual(self.create("U-1", "ABC123").status_code, 201)
        for variant in ("abc123", "ABC-123", " abc 123 "):
            r = self.create("U-2", variant, OTHER_STATE)
            self.assertEqual(r.status_code, 400, variant)

    def test_an_identifier_with_nothing_but_separators_is_refused(self):
        r = self.create("U-1", "- -")
        self.assertEqual(r.status_code, 400)
        self.assertIn("plate_identifier", r.json()["errors"])

    def test_changing_a_unit_to_a_plate_in_force_on_another_is_refused(self):
        a = self.create("U-1", "AAA111").json()["unit"]
        self.create("U-2", "BBB222")
        r = self.g.put_json(
            f"/api/unidades/{a['id']}/",
            self.payload("U-1", "BBB222", OTHER_STATE, new_operator=None),
        )
        self.assertEqual(r.status_code, 400, r.content)
        self.assertIn("plate_identifier", r.json()["errors"])
        unit = self.g.get_json(f"/api/unidades/{a['id']}/").json()["unit"]
        self.assertEqual(unit["current_plate"]["identifier"], "AAA111")

    def test_a_plate_that_left_a_unit_can_be_used_by_another(self):
        a = self.create("U-1", "AAA111").json()["unit"]
        self.create("U-2", "BBB222")
        # U-1 changes to a new plate: AAA111 is no longer in force anywhere
        r = self.g.put_json(f"/api/unidades/{a['id']}/", self.payload("U-1", "CCC333"))
        self.assertEqual(r.status_code, 200, r.content)
        b = Unit.objects.get(economic_number="U-2")
        r = self.g.put_json(f"/api/unidades/{b.pk}/", self.payload("U-2", "AAA111", OTHER_STATE))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(
            self.g.get_json(f"/api/unidades/{b.pk}/").json()["unit"]["current_plate"]["identifier"], "AAA111"
        )

    def test_validation_only_reports_the_same_error_without_saving(self):
        self.create("U-1", "ABC123")
        r = self.g.post_json("/api/unidades/?validar=1", self.payload("U-2", "ABC123", OTHER_STATE))
        self.assertEqual(r.status_code, 200)
        self.assertIn("plate_identifier", r.json()["errors"])

    def test_the_database_refuses_it_too(self):
        unit = Unit.objects.get(pk=self.create("U-1", "ABC123").json()["unit"]["id"])
        other = Unit.objects.get(pk=self.make_unit("U-9")["id"])
        # U-9 has no plate in force now, so only the identifier can be what the database refuses
        UnitLicensePlate.objects.filter(unit=other).update(end_date=datetime.date.today())
        plate = LicensePlate.objects.create(state=OTHER_STATE, identifier="abc-123")
        with self.assertRaises(IntegrityError), transaction.atomic():
            UnitLicensePlate.objects.create(unit=other, license_plate=plate, start_date=datetime.date.today())
        self.assertEqual(UnitLicensePlate.objects.get(unit=unit, end_date__isnull=True).plate_key, "ABC123")

    def test_plate_key(self):
        self.assertEqual(plate_key(" ab-12 c3 "), "AB12C3")
