"""Input limits: passwords, matrícula, search boxes and free-text fields (common/limits.py)."""

from common.limits import LONG_TEXT_MAX, PASSWORD_MAX, SEARCH_MAX, search_text

from .base import PASSWORD, ApiClient, ApiTestCase, today
from . import test_address_text


def valid_password(length):
    """A password of the given length that passes the other validators."""
    return ("Ab1" * length)[:length]


class SearchTextTest(ApiTestCase):
    def test_search_text_is_trimmed_and_cut(self):
        self.assertEqual(search_text({"q": "  hola  "}), "hola")
        self.assertEqual(len(search_text({"q": "x" * 5000})), SEARCH_MAX)
        self.assertEqual(search_text({}), "")

    def test_every_list_answers_a_huge_search_without_failing(self):
        unit = self.make_unit("L-1")
        for path in (
            "/api/reportes-fallas/", "/api/checklists/", "/api/diagnosticos/", "/api/mantenimientos/",
            "/api/refacciones/", "/api/trabajadores/", "/api/unidades/", "/api/preventivo/vencimientos/",
            "/api/preventivo/planes/", "/api/bitacora/", f"/api/kardex/{unit['id']}/mantenimientos/",
            f"/api/kardex/{unit['id']}/fallas/",
        ):
            r = self.g.get_json(path, q="a" * 5000)
            self.assertEqual(r.status_code, 200, path)

    def test_a_search_is_cut_to_the_limit(self):
        self.make_unit("CORTA-1")
        # The first 100 characters are what is searched: the end of a long text is ignored
        self.assertEqual(self.g.get_json("/api/unidades/", q="CORTA-1").json()["pagination"]["total"], 1)
        self.assertEqual(self.g.get_json("/api/unidades/", q="CORTA-1" + " " * 200 + "zzz").json()["pagination"]["total"], 1)


class PasswordLimitTest(ApiTestCase):
    def login(self, enrollment_id, password):
        return ApiClient().post_json("/api/auth/login/", {"enrollment_id": enrollment_id, "password": password})

    def test_login_with_input_over_the_limits_is_refused_and_does_not_lock_anyone(self):
        for _ in range(8):  # more than the 5 failed attempts that lock an account
            self.assertEqual(self.login("O1", "x" * (PASSWORD_MAX + 1)).status_code, 401)
            self.assertEqual(self.login("O" * 31, PASSWORD).status_code, 401)
        self.assertEqual(self.login("O1", PASSWORD).status_code, 200)

    def test_change_password_limit(self):
        url = "/api/auth/cambiar-contrasena/"
        too_long = valid_password(PASSWORD_MAX + 1)
        r = self.o.post_json(url, {"current_password": PASSWORD, "new_password": too_long, "confirm_password": too_long})
        self.assertEqual(r.status_code, 400)
        self.assertIn(str(PASSWORD_MAX), r.json()["errors"]["new_password"][0])
        # A current password over the limit is simply not the current one
        r = self.o.post_json(url, {"current_password": "x" * 5000, "new_password": valid_password(20), "confirm_password": valid_password(20)})
        self.assertEqual(r.status_code, 400)
        self.assertIn("current_password", r.json()["errors"])
        # Exactly at the limit is fine
        ok = valid_password(PASSWORD_MAX)
        r = self.o.post_json(url, {"current_password": PASSWORD, "new_password": ok, "confirm_password": ok})
        self.assertEqual(r.status_code, 200, r.content)

    def test_manager_cannot_give_a_worker_a_password_over_the_limit(self):
        payload = test_address_text.AddressTextTest.payload(self)
        payload["password"] = valid_password(PASSWORD_MAX + 1)
        r = self.g.post_json("/api/trabajadores/", payload)
        self.assertEqual(r.status_code, 400)
        self.assertIn(str(PASSWORD_MAX), r.json()["errors"]["password"][0])
        payload["password"] = valid_password(PASSWORD_MAX)
        self.assertEqual(self.g.post_json("/api/trabajadores/", payload).status_code, 201)


class LongTextLimitTest(ApiTestCase):
    over = "a" * (LONG_TEXT_MAX + 1)
    exact = "a" * LONG_TEXT_MAX

    def assert_limit(self, response, field):
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn(str(LONG_TEXT_MAX), response.json()["errors"][field][0])

    def test_fault_report_description(self):
        unit = self.make_unit("LT-1")
        data = {"unit_id": unit["id"], "date": today(), "location": "Autopista"}
        self.assert_limit(self.o.post_json("/api/reportes-fallas/", {**data, "description": self.over}), "description")
        self.assertEqual(self.o.post_json("/api/reportes-fallas/", {**data, "description": self.exact}).status_code, 201)

    def test_diagnosis_cause(self):
        report = self.make_report(self.make_unit("LT-2"))
        self.g.post_json(f"/api/reportes-fallas/{report['id']}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()})
        data = {"fault_report_id": report["id"], "severity_id": 2, "date": today(), "requires_repair": True, "unit_operable": True}
        self.assert_limit(self.m.post_json("/api/diagnosticos/", {**data, "detailed_cause": self.over}), "detailed_cause")
        self.assertEqual(self.m.post_json("/api/diagnosticos/", {**data, "detailed_cause": self.exact}).status_code, 201)

    def test_maintenance_observations(self):
        unit = self.make_unit("LT-3")
        data = {"service_type_id": 1, "unit_id": unit["id"], "service_mileage": "1200", "total_cost": "10",
                "date": today(), "operator_ids": [], "spare_parts": []}
        self.assert_limit(self.m.post_json("/api/mantenimientos/", {**data, "observations": self.over}), "observations")
        self.assertEqual(self.m.post_json("/api/mantenimientos/", {**data, "observations": self.exact}).status_code, 201)

    def test_checklist_trip_description(self):
        unit = self.make_unit("LT-4")
        data = {"unit_id": unit["id"], "date": today(), "recorded_mileage": "1200", "tire_pressure": "32",
                "tire_tread_depth": "8", "lights_ok": True, "fluids_ok": True, "no_cracks": True}
        self.assert_limit(self.o.post_json("/api/checklists/", {**data, "trip_description": self.over}), "trip_description")
        self.assertEqual(self.o.post_json("/api/checklists/", {**data, "trip_description": self.exact}).status_code, 201)

    def test_spare_part_description(self):
        data = {"name": "Pieza LT", "unit_price": "10", "min_stock": 0, "initial_stock": 0, "is_active": True}
        self.assert_limit(self.g.post_json("/api/refacciones/", {**data, "description": self.over}), "description")
        r = self.g.post_json("/api/refacciones/", {**data, "description": self.exact})
        self.assertEqual(r.status_code, 201, r.content)
