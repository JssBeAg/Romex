"""Things a tester finds in ten minutes: duplicates, NUL characters, huge numbers, non-text values."""

from common.limits import MILEAGE_MAX

from . import test_address_text
from .base import PASSWORD, ApiClient, ApiTestCase, today


class NulCharacterTest(ApiTestCase):
    """PostgreSQL cannot store \\x00: it used to be a 500 in every text field and search box."""

    def test_search_and_json_with_nul_are_refused_not_a_500(self):
        for path in ("/api/unidades/", "/api/reportes-fallas/", "/api/trabajadores/", "/api/bitacora/"):
            r = self.g.get(path, {"q": "a\x00b"})
            self.assertEqual(r.status_code, 400, path)
        r = self.g.post_json("/api/refacciones/", {"name": "a\x00b", "unit_price": "1", "min_stock": 0, "initial_stock": 0})
        self.assertEqual(r.status_code, 400)
        r = ApiClient().post_json("/api/auth/login/", {"enrollment_id": "G1\x00", "password": "x"})
        self.assertEqual(r.status_code, 400)

    def test_a_form_upload_drops_the_nul_instead_of_failing(self):
        unit = self.make_unit("N-1")
        r = self.o.post("/api/reportes-fallas/", {"unit_id": unit["id"], "date": today(), "location": "Au\x00to", "description": "Fa\x00lla"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["report"]["location"], "Auto")


class NonTextValuesTest(ApiTestCase):
    def test_null_lists_and_objects_are_not_saved_as_text(self):
        unit = self.make_unit("N-2")
        for bad in (None, [], {}, True):
            r = self.o.post_json("/api/reportes-fallas/", {"unit_id": unit["id"], "date": today(), "location": "Autopista", "description": bad})
            self.assertEqual(r.status_code, 400, bad)

    def test_login_with_a_number_as_password_is_not_a_500(self):
        for body in ({"enrollment_id": "O1", "password": 456}, {"enrollment_id": 123, "password": "x" * 10}, {"enrollment_id": [], "password": {}}):
            self.assertIn(ApiClient().post_json("/api/auth/login/", body).status_code, (400, 401))


class UnitMileageTest(ApiTestCase):
    def test_mileage_over_the_limit_is_refused_not_a_500(self):
        model_id = self.make_unit("N-3", operator=None)["unit_model"]["id"]

        def create(number, mileage):
            return self.g.post_json("/api/unidades/", {
                "economic_number": number, "unit_model_id": model_id, "mileage": str(mileage),
                "plate": {"identifier": number.replace("-", "") + "P", "state": "Coahuila de Zaragoza", "start_date": today()}})
        for value in (MILEAGE_MAX + 1, 2 ** 31, 10 ** 30):
            r = create("N-4", value)
            self.assertEqual(r.status_code, 400, value)
            self.assertIn("kilometraje", r.json()["errors"]["mileage"][0].lower())
        self.assertEqual(create("N-5", MILEAGE_MAX).status_code, 201)


class WorkerDuplicatesTest(ApiTestCase):
    def payload(self, **kw):
        data = test_address_text.AddressTextTest.payload(self)
        data.update(kw)
        return data

    def setUp(self):
        super().setUp()
        self.assertEqual(self.g.post_json("/api/trabajadores/", self.payload()).status_code, 201)

    def test_matricula_is_unique_ignoring_case_and_spaces(self):
        for value in ("dt1", "DT1", " dt1 "):
            r = self.g.post_json("/api/trabajadores/", self.payload(enrollment_id=value, email="otro@example.com"))
            self.assertEqual(r.status_code, 400, value)
            self.assertIn("enrollment_id", r.json()["errors"])

    def test_matricula_cannot_have_spaces_or_symbols(self):
        for value in ("A B", "x'; DROP TABLE--", "😀😀", "-abc", "a/b"):
            r = self.g.post_json("/api/trabajadores/", self.payload(enrollment_id=value, email="otro@example.com"))
            self.assertEqual(r.status_code, 400, value)
        self.assertEqual(self.g.post_json("/api/trabajadores/", self.payload(enrollment_id="Op.2-x_3", email="ok@example.com")).status_code, 201)

    def test_email_is_unique_ignoring_case(self):
        for value in ("dt1@example.com", "DT1@EXAMPLE.COM"):
            r = self.g.post_json("/api/trabajadores/", self.payload(enrollment_id="DT2", email=value))
            self.assertEqual(r.status_code, 400, value)
            self.assertIn("email", r.json()["errors"])

    def test_editing_a_worker_keeps_its_own_matricula_and_email(self):
        worker = User_by("DT1")
        r = self.g.put_json(f"/api/trabajadores/{worker.pk}/", self.payload(first_name="Dora Elena", password=""))
        self.assertEqual(r.status_code, 200, r.content)


def User_by(enrollment_id):
    from accounts.models import User

    return User.objects.get(enrollment_id=enrollment_id)


class DiagnosisDateTest(ApiTestCase):
    def test_diagnosis_cannot_be_dated_before_its_report(self):
        report = self.make_report(self.make_unit("N-6"))
        self.g.post_json(f"/api/reportes-fallas/{report['id']}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()})
        data = {"fault_report_id": report["id"], "severity_id": 2, "date": "2000-01-01", "detailed_cause": "Causa", "requires_repair": True, "unit_operable": True}
        r = self.m.post_json("/api/diagnosticos/", data)
        self.assertEqual(r.status_code, 400)
        self.assertIn("anterior", r.json()["errors"]["date"][0])
        self.assertEqual(self.m.post_json("/api/diagnosticos/", {**data, "date": today()}).status_code, 201)


class MileageGoesUpTest(ApiTestCase):
    def checklist(self, unit, km, **kw):
        data = {"unit_id": unit["id"], "date": today(), "recorded_mileage": str(km), "tire_pressure": "32", "tire_tread_depth": "8",
                "lights_ok": True, "fluids_ok": True, "no_cracks": True, "trip_description": "Ruta"}
        data.update(kw)
        return self.o.post_json("/api/checklists/", data)

    def maintenance(self, unit, km, days_ago=0):
        import datetime

        date = (datetime.date.fromisoformat(today()) - datetime.timedelta(days=days_ago)).isoformat()
        return self.m.post_json("/api/mantenimientos/", {"service_type_id": 1, "unit_id": unit["id"], "service_mileage": str(km), "total_cost": "10",
                                                         "date": date, "operator_ids": [], "spare_parts": []})

    def test_a_checklist_cannot_go_below_the_unit_mileage_or_the_last_record(self):
        unit = self.make_unit("K-1", mileage=1000)
        r = self.checklist(unit, 500)
        self.assertEqual(r.status_code, 400)
        self.assertIn("1,000", r.json()["errors"]["recorded_mileage"][0])
        self.assertEqual(self.checklist(unit, 1000).status_code, 201)
        self.assertEqual(self.checklist(unit, 1200, trip_description="Otra ruta").status_code, 201)
        self.assertEqual(self.checklist(unit, 1100, trip_description="Regreso").status_code, 400)

    def test_a_maintenance_cannot_go_below_the_last_record_but_a_late_entry_can(self):
        unit = self.make_unit("K-2", mileage=1000)
        self.assertEqual(self.checklist(unit, 3000).status_code, 201)
        self.assertEqual(self.maintenance(unit, 2500).status_code, 400)  # today, below the checklist
        self.assertEqual(self.maintenance(unit, 2000, days_ago=10).status_code, 201)  # a service entered late
        self.assertEqual(self.maintenance(unit, 3000).status_code, 201)


class DoubleSubmitTest(ApiTestCase):
    def test_an_identical_report_is_refused(self):
        unit = self.make_unit("D-1")
        data = {"unit_id": unit["id"], "date": today(), "location": "Autopista", "description": "Se apaga el motor"}
        self.assertEqual(self.o.post_json("/api/reportes-fallas/", data).status_code, 201)
        r = self.o.post_json("/api/reportes-fallas/", data)
        self.assertEqual(r.status_code, 400)
        self.assertIn("idéntico", r.json()["errors"]["description"][0])
        self.assertEqual(self.o.post_json("/api/reportes-fallas/", {**data, "description": "Otra falla distinta"}).status_code, 201)

    def test_an_identical_checklist_is_refused(self):
        unit = self.make_unit("D-2")
        data = {"unit_id": unit["id"], "date": today(), "recorded_mileage": "1200", "tire_pressure": "32", "tire_tread_depth": "8",
                "lights_ok": True, "fluids_ok": True, "no_cracks": True, "trip_description": "Ruta norte"}
        self.assertEqual(self.o.post_json("/api/checklists/", data).status_code, 201)
        r = self.o.post_json("/api/checklists/", data)
        self.assertEqual(r.status_code, 400)
        self.assertIn("idéntico", r.json()["errors"]["trip_description"][0])
        self.assertEqual(self.o.post_json("/api/checklists/", {**data, "lights_ok": False}).status_code, 201)


class PartQuantityTest(ApiTestCase):
    def test_a_fraction_of_a_piece_is_refused(self):
        unit = self.make_unit("Q-1")
        part = self.make_part("Pieza Q", stock=10)
        data = {"service_type_id": 1, "unit_id": unit["id"], "service_mileage": "2000", "total_cost": "10", "date": today(), "operator_ids": []}
        for bad in (1.5, "1.5", True, None, "abc", [], 0, -1):
            r = self.m.post_json("/api/mantenimientos/", {**data, "spare_parts": [{"id": part["id"], "quantity": bad}]})
            self.assertEqual(r.status_code, 400, bad)
        r = self.m.post_json("/api/mantenimientos/", {**data, "spare_parts": [{"id": part["id"], "quantity": 2}]})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.g.get_json(f"/api/refacciones/{part['id']}/").json()["spare_part"]["stock"], 8)
