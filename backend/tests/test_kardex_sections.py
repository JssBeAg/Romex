"""
The kardex organised by subject: each section is a list of its own (only its subject and only that
unit), with search, date range, its own filters, order, pagination and PDF.
"""

import datetime

from django.db import connection
from django.test.utils import CaptureQueriesContext

from .base import ApiTestCase, today


def days_ago(n):
    return (datetime.date.fromisoformat(today()) - datetime.timedelta(days=n)).isoformat()


class KardexSectionsTest(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.unit = self.make_unit("KS-1")  # O1
        self.other = self.make_unit("KS-2", operator=self.operator2)
        self.o2 = self.client_for(self.operator2)

    # -- helpers --------------------------------------------------------------------------
    def section(self, name, unit=None, **params):
        r = self.g.get_json(f"/api/kardex/{(unit or self.unit)['id']}/{name}/", **params)
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def total(self, name, **params):
        return self.section(name, **params)["pagination"]["total"]

    def preventive(self, unit=None, date=None, cost="10", mileage="2000", observations=""):
        r = self.m.post_json("/api/mantenimientos/", {
            "service_type_id": 1, "unit_id": (unit or self.unit)["id"], "service_mileage": mileage,
            "total_cost": cost, "date": date or today(), "observations": observations,
            "operator_ids": [], "spare_parts": []})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["maintenance"]

    def corrective(self, completed):
        report = self.make_report(self.unit)
        self.g.post_json(f"/api/reportes-fallas/{report['id']}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()})
        d = self.m.post_json("/api/diagnosticos/", {
            "fault_report_id": report["id"], "severity_id": 2, "date": today(), "detailed_cause": "Frenos",
            "requires_repair": True, "unit_operable": True}).json()["diagnosis"]
        r = self.m.post_json("/api/mantenimientos/", {
            "service_type_id": 2, "diagnosis_id": d["id"], "service_mileage": "1500", "total_cost": "300",
            "date": today(), "operator_ids": [], "spare_parts": [], "repair_completed": completed})
        self.assertEqual(r.status_code, 201, r.content)
        return report

    def checklist(self, client, unit, lights=True, date=None):
        r = client.post_json("/api/checklists/", {
            "unit_id": unit["id"], "date": date or today(), "recorded_mileage": "2000", "tire_pressure": "32",
            "tire_tread_depth": "8", "lights_ok": lights, "fluids_ok": True, "no_cracks": True,
            "trip_description": "Ruta norte"})
        self.assertEqual(r.status_code, 201, r.content)

    # -- each section, only its subject and only that unit --------------------------------
    def test_every_section_shows_only_its_unit(self):
        self.preventive()
        self.preventive(unit=self.other)
        self.make_report(self.unit)
        self.o2.post_json("/api/reportes-fallas/", {"unit_id": self.other["id"], "date": today(), "location": "x", "description": "otra"})
        self.checklist(self.o, self.unit)
        self.checklist(self.o2, self.other)
        # Maintenances: the preventive one and the report that has no maintenance yet
        for name, expected in (("mantenimientos", 2), ("fallas", 1), ("checklists", 1)):
            self.assertEqual(self.total(name), expected, name)
            self.assertEqual(self.section(name, unit=self.other)["pagination"]["total"], expected, name)
        people = self.section("operadores")["people"]
        self.assertEqual([p["person"] for p in people], ["O1 Prueba Test (O1)"])

    def test_an_unknown_unit_is_404(self):
        for name in ("mantenimientos", "fallas", "checklists", "refacciones", "operadores", "placas", "cambios", "linea-de-tiempo"):
            self.assertEqual(self.g.get(f"/api/kardex/99999/{name}/").status_code, 404, name)

    # -- maintenances ---------------------------------------------------------------------
    def test_maintenances_filter_by_type_repair_dates_and_text(self):
        self.preventive(date=days_ago(40), observations="Cambio de aceite sintético", mileage="900")
        self.corrective(completed=True)
        self.corrective(completed=False)
        self.assertEqual(self.total("mantenimientos"), 3)
        self.assertEqual(self.total("mantenimientos", tipo="preventivo"), 1)
        self.assertEqual(self.total("mantenimientos", tipo="correctivo"), 2)
        self.assertEqual(self.total("mantenimientos", terminada="si"), 1)
        self.assertEqual(self.total("mantenimientos", terminada="no"), 1)  # a preventive one is not "unfinished"
        self.assertEqual(self.total("mantenimientos", date_to=days_ago(30)), 1)
        self.assertEqual(self.total("mantenimientos", date_from=days_ago(30)), 2)
        self.assertEqual(self.total("mantenimientos", q="sintético"), 1)
        self.assertEqual(self.total("mantenimientos", q="frenos"), 2)  # the cause of the diagnosis

    def test_maintenances_are_newest_first_ordered_and_paged(self):
        for days, cost in ((3, "50"), (1, "10"), (2, "90")):
            self.preventive(date=days_ago(days), cost=cost, mileage="900")
        rows = self.section("mantenimientos")["maintenances"]
        self.assertEqual([r["date"] for r in rows], [days_ago(1), days_ago(2), days_ago(3)])
        rows = self.section("mantenimientos", order="-cost")["maintenances"]
        self.assertEqual([r["cost"] for r in rows], ["90.00", "50.00", "10.00"])
        page = self.section("mantenimientos", page_size=2, page=2)
        self.assertEqual(page["pagination"], {"page": 2, "pages": 2, "page_size": 2, "total": 3})
        self.assertEqual([r["date"] for r in page["maintenances"]], [days_ago(3)])

    def test_maintenances_do_not_query_once_per_row(self):
        self.corrective(completed=True)

        def queries():
            with CaptureQueriesContext(connection) as context:
                self.section("mantenimientos")
            return len(context.captured_queries)

        few = queries()
        for _ in range(3):
            self.corrective(completed=False)
        self.assertEqual(queries(), few)

    # -- open cases in the maintenances section ---------------------------------------------
    def assign(self, report):
        r = self.g.post_json(f"/api/reportes-fallas/{report['id']}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()})
        self.assertEqual(r.status_code, 201, r.content)

    def diagnose(self, report, requires_repair=True):
        r = self.m.post_json("/api/diagnosticos/", {
            "fault_report_id": report["id"], "severity_id": 2, "date": today(), "detailed_cause": "Banda rota",
            "requires_repair": requires_repair, "unit_operable": True})
        self.assertEqual(r.status_code, 201, r.content)
        return r.json()["diagnosis"]

    def repair(self, diagnosis, completed):
        r = self.m.post_json("/api/mantenimientos/", {
            "service_type_id": 2, "diagnosis_id": diagnosis["id"], "service_mileage": "1500", "total_cost": "300",
            "date": today(), "operator_ids": [], "spare_parts": [], "repair_completed": completed})
        self.assertEqual(r.status_code, 201, r.content)

    def cases(self, **params):
        return [r for r in self.section("mantenimientos", **params)["maintenances"] if r["kind"] == "case"]

    def test_a_report_shows_once_in_each_phase_and_never_mixed_with_its_maintenances(self):
        report = self.make_report(self.unit)
        # Only reported
        (row,) = self.cases()
        self.assertEqual((row["status"], row["report"]["id"], row["diagnosis"], row["people"]), ("Pendiente", report["id"], None, []))
        self.assertIsNone(row["folio"])
        self.assertIsNone(row["mileage"])
        self.assertIsNone(row["cost"])
        # With a mechanic: still one row, now Asignado
        self.assign(report)
        (row,) = self.cases()
        self.assertEqual(row["status"], "Asignado")
        self.assertEqual(len(row["people"]), 1)
        # Diagnosed: still one row, with the diagnosis and its cause
        diagnosis = self.diagnose(report)
        (row,) = self.cases()
        self.assertEqual(row["status"], "Diagnosticado")
        self.assertEqual(row["diagnosis"]["id"], diagnosis["id"])
        self.assertEqual(row["cause"], "Banda rota")
        self.assertIs(row["repair_completed"], False)
        self.assertEqual(self.total("mantenimientos"), 1)
        # Its first maintenance replaces the row of the report: the report is not repeated
        self.repair(diagnosis, completed=False)
        data = self.section("mantenimientos")["maintenances"]
        self.assertEqual([r["kind"] for r in data], ["maintenance"])
        self.assertEqual(data[0]["status"], "En reparación")
        self.repair(diagnosis, completed=True)
        data = self.section("mantenimientos")["maintenances"]
        self.assertEqual([r["kind"] for r in data], ["maintenance", "maintenance"])
        self.assertEqual({r["status"] for r in data}, {"Reparado"})

    def test_a_report_that_needs_no_repair_shows_as_closed(self):
        report = self.make_report(self.unit)
        self.assign(report)
        self.diagnose(report, requires_repair=False)
        (row,) = self.cases()
        self.assertEqual(row["status"], "Sin reparación necesaria")
        self.assertIsNone(row["repair_completed"])
        # It is not an unfinished repair, nor a finished one
        self.assertEqual(self.total("mantenimientos", terminada="no"), 0)
        self.assertEqual(self.total("mantenimientos", terminada="si"), 0)
        self.assertEqual(self.total("mantenimientos", tipo="correctivo"), 1)

    def test_open_cases_follow_the_filters_of_the_section(self):
        self.preventive(date=days_ago(40), mileage="900")
        report = self.make_report(self.unit)  # Pendiente
        self.assertEqual(self.total("mantenimientos"), 2)
        self.assertEqual(self.total("mantenimientos", tipo="preventivo"), 1)  # no cases among preventive services
        self.assertEqual(self.total("mantenimientos", tipo="correctivo"), 1)
        self.assertEqual(self.total("mantenimientos", terminada="no"), 1)  # waiting for its repair
        self.assertEqual(self.total("mantenimientos", terminada="si"), 0)
        self.assertEqual(self.total("mantenimientos", date_to=days_ago(30)), 1)
        self.assertEqual(self.total("mantenimientos", date_from=days_ago(30)), 1)
        self.assertEqual(self.total("mantenimientos", q=report["description"]), 1)
        self.assertEqual(self.total("mantenimientos", q="no-existe-xyz"), 0)
        self.assign(report)
        self.assertEqual(len(self.cases(q="M1")), 1)  # the mechanic assigned
        self.diagnose(report)
        self.assertEqual(self.total("mantenimientos", q="banda rota"), 1)  # the cause of the diagnosis

    def test_cases_sort_with_the_maintenances(self):
        self.preventive(date=days_ago(3), cost="50", mileage="900")
        self.make_report(self.unit)  # today, no km and no cost
        for order in ("date", "-date", "mileage", "-mileage", "cost", "-cost"):
            rows = self.section("mantenimientos", order=order)["maintenances"]
            self.assertEqual(len(rows), 2, order)
        newest = self.section("mantenimientos")["maintenances"]
        self.assertEqual([r["kind"] for r in newest], ["case", "maintenance"])
        self.assertEqual([r["kind"] for r in self.section("mantenimientos", order="-cost")["maintenances"]], ["maintenance", "case"])

    def test_open_cases_do_not_query_once_per_row(self):
        report = self.make_report(self.unit)
        self.assign(report)
        self.diagnose(report)

        def queries():
            with CaptureQueriesContext(connection) as context:
                self.section("mantenimientos")
            return len(context.captured_queries)

        few = queries()
        for _ in range(3):
            other = self.make_report(self.unit)
            self.assign(other)
            self.diagnose(other)
        self.assertEqual(queries(), few)

    # -- faults, checklists, people, timeline ---------------------------------------------
    def test_faults_filter_by_status(self):
        self.corrective(completed=True)  # Reparado
        self.make_report(self.unit)  # Pendiente
        data = self.section("fallas")
        statuses = {s["label"]: s["id"] for s in data["statuses"]}
        self.assertEqual(self.total("fallas", estatus=statuses["Pendiente"]), 1)
        self.assertEqual(self.total("fallas", estatus=statuses["Reparado"]), 1)
        repaired = self.section("fallas", estatus=statuses["Reparado"])["faults"][0]
        self.assertEqual(repaired["diagnosis"]["cause"], "Frenos")
        self.assertIsNone(self.section("fallas", estatus=statuses["Pendiente"])["faults"][0]["diagnosis"])

    def test_checklists_say_what_failed(self):
        self.checklist(self.o, self.unit)
        self.checklist(self.o, self.unit, lights=False)
        self.assertEqual(self.total("checklists", resultado="ok"), 1)
        (bad,) = self.section("checklists", resultado="fallas")["checklists"]
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["failed_items"], ["Luces"])
        self.assertIn("(O1)", bad["operator"])

    def test_people_has_operators_and_mechanics(self):
        report = self.corrective(completed=False)
        people = self.section("operadores")["people"]
        self.assertEqual(sorted(p["role"] for p in people), ["Mecánico", "Operador"])
        (mechanic,) = self.section("operadores", rol="mecanico")["people"]
        self.assertEqual(mechanic["report"]["id"], report["id"])
        self.assertEqual(self.total("operadores", rol="operador"), 1)
        self.assertEqual(self.total("operadores", q="M1"), 1)
        self.assertEqual(self.total("operadores", date_to=days_ago(1)), 0)  # both started today

    def test_plates_has_every_plate_the_unit_has_had_and_only_its_own(self):
        unit = self.unit
        r = self.g.put_json(f"/api/unidades/{unit['id']}/", {
            "economic_number": unit["economic_number"], "unit_model_id": unit["unit_model"]["id"],
            "mileage": str(unit["mileage"]), "is_active": True,
            "plate": {"identifier": "NUEVA1", "state": "Jalisco", "start_date": today()}})
        self.assertEqual(r.status_code, 200, r.content)
        plates = self.section("placas")["plates"]
        self.assertEqual(sorted(p["identifier"] for p in plates), ["NUEVA1", "PLKS1"])
        by_plate = {p["identifier"]: p for p in plates}
        self.assertIsNone(by_plate["NUEVA1"]["end_date"])  # the one in force
        self.assertEqual(by_plate["NUEVA1"]["state"], "Jalisco")
        self.assertEqual(by_plate["PLKS1"]["end_date"], today())
        self.assertEqual(self.total("placas", q="jalisco"), 1)
        self.assertEqual(self.total("placas", q="PLKS2"), 0)  # the other unit's plate is not here
        self.assertEqual(self.total("placas", date_to=days_ago(1)), 0)  # both start today
        self.assertEqual([p["identifier"] for p in self.section("placas", unit=self.other)["plates"]], ["PLKS2"])

    def test_operators_section_keeps_the_one_who_already_left(self):
        r = self.change_operator(self.unit["id"], end_date=today())
        self.assertEqual(r.status_code, 200, r.content)
        (person,) = self.section("operadores", rol="operador")["people"]
        self.assertEqual((person["person"], person["end_date"]), ("O1 Prueba Test (O1)", today()))

    def test_the_timeline_filters_by_type(self):
        self.preventive()
        self.make_report(self.unit)
        data = self.section("linea-de-tiempo")
        types = {e["type"] for e in data["events"]}
        self.assertTrue({"maintenance", "report", "operator", "plate"} <= types)
        self.assertIn({"id": "maintenance", "label": "Mantenimiento"}, data["types"])
        only = self.section("linea-de-tiempo", tipo="maintenance")["events"]
        self.assertEqual([e["type_label"] for e in only], ["Mantenimiento"])
        for e in data["events"]:
            self.assertNotIn("\n", e["detail"])  # one line each

    # -- PDF --------------------------------------------------------------------------------
    def test_each_section_and_the_whole_kardex_make_a_pdf(self):
        self.corrective(completed=True)
        long_text = "Observación muy larga & con <símbolos> " * 50  # long, but inside the 2000-character limit
        self.preventive(observations=long_text)
        self.checklist(self.o, self.unit)  # after the services: the kilometers only go up
        for name in ("mantenimientos", "fallas", "checklists", "refacciones", "operadores", "placas", "cambios", "linea-de-tiempo"):
            r = self.g.get(f"/api/kardex/{self.unit['id']}/{name}/?format=pdf&q=a")
            self.assertEqual(r.status_code, 200, name)
            self.assertTrue(r.content.startswith(b"%PDF-"), name)
            self.assertIn(".pdf", r["Content-Disposition"])
        r = self.g.get(f"/api/kardex/{self.unit['id']}/?format=pdf")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF-"))
