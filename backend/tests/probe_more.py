"""Second exploratory 'tester' run: editing, deleting, other people's records, wrong methods, stock, PDFs."""

import copy


from . import test_address_text
from .base import ApiClient, ApiTestCase, today

BAD = []
COUNT = [0]


class MoreProbe(ApiTestCase):
    def hit(self, label, client, method, path, data=None, expect=(400,), pdf=False):
        COUNT[0] += 1
        try:
            if method == "get":
                r = client.get(path, data or {})
            elif method == "delete":
                r = client.delete(path)
            elif method in ("patch", "options", "head"):
                r = getattr(client, method)(path, data or {}, content_type="application/json") if method == "patch" else getattr(client, method)(path)
            else:
                r = getattr(client, method)(path, data if data is not None else {}, content_type="application/json")
            status, body = r.status_code, r.content[:140].decode("utf-8", "replace").replace("\n", " ")
            if pdf and status == 200 and not r.content.startswith(b"%PDF"):
                status, body = "NOT-PDF", body
        except Exception as exc:
            status, body = "EXC", f"{type(exc).__name__}: {str(exc)[:110]}"
        if status not in expect:
            BAD.append(f"[{status}] {label} -> {body}")
        return status

    def test_probe(self):
        g, m, m2, o, o2 = self.g, self.m, self.client_for(self.mechanic2) if hasattr(self, "mechanic2") else None, self.o, None
        anon = ApiClient()
        unit = self.make_unit("E-1")
        part = self.make_part("Pieza E", stock=1)
        base = test_address_text.AddressTextTest.payload(self)
        wid = g.post_json("/api/trabajadores/", base).json()["worker"]["id"]
        report = self.make_report(unit)
        rid = report["id"]
        g.post_json(f"/api/reportes-fallas/{rid}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()})
        dres = m.post_json("/api/diagnosticos/", {"fault_report_id": rid, "severity_id": 2, "date": today(), "detailed_cause": "Causa", "requires_repair": True, "unit_operable": True})
        did = dres.json()["diagnosis"]["id"]
        mres = m.post_json("/api/mantenimientos/", {"service_type_id": 2, "diagnosis_id": did, "service_mileage": "1500", "total_cost": "10", "date": today(),
                                                    "operator_ids": [], "spare_parts": [{"id": part["id"], "quantity": 1}], "repair_completed": True})
        mid = mres.json()["maintenance"]["id"] if mres.status_code == 201 else None
        if mid is None:
            BAD.append(f"[setup] could not create the maintenance: {mres.status_code} {mres.content[:120]}")

        # ---- editing with bad data
        def edit(label, path, client, data, expect=(400,)):
            self.hit("edit " + label, client, "put", path, data, expect)
        unit_now = g.get_json(f"/api/unidades/{unit['id']}/").json()
        u = unit_now.get("unit", unit_now)
        other = self.make_unit("E-2", operator=None)
        body = {"economic_number": "E-2", "unit_model_id": u["unit_model"]["id"], "mileage": u["mileage"], "is_active": True}
        edit("unit number to an existing one", f"/api/unidades/{unit['id']}/", g, body)
        edit("unit number to an existing one in lowercase", f"/api/unidades/{unit['id']}/", g, {**body, "economic_number": "e-2"})
        edit("unit mileage huge", f"/api/unidades/{unit['id']}/", g, {**body, "economic_number": "E-1", "mileage": 10 ** 20})
        edit("unit number empty", f"/api/unidades/{unit['id']}/", g, {**body, "economic_number": ""})
        edit("unit unknown", "/api/unidades/999999/", g, body, expect=(404,))
        w = dict(copy.deepcopy(base))
        wp = f"/api/trabajadores/{wid}/"
        edit("worker matricula to an existing one", wp, g, {**w, "enrollment_id": "G1"})
        edit("worker matricula to an existing one lowercase", wp, g, {**w, "enrollment_id": "g1"})
        edit("worker email to an existing one", wp, g, {**w, "email": "ger1@example.com"}, expect=(400, 200))
        edit("worker matricula with spaces", wp, g, {**w, "enrollment_id": "a b"})
        edit("worker password too long", wp, g, {**w, "password": "Ab1" * 40})
        edit("worker unknown", "/api/trabajadores/999999/", g, w, expect=(404,))
        edit("part name to an existing one", f"/api/refacciones/{part['id']}/", g, {"name": "Pieza E", "unit_price": "1", "min_stock": 0}, expect=(200, 400))
        edit("part negative price", f"/api/refacciones/{part['id']}/", g, {"name": "Pieza E", "unit_price": "-1", "min_stock": 0})
        edit("report empty description", f"/api/reportes-fallas/{rid}/", o, {"unit_id": unit["id"], "date": today(), "location": "A", "description": ""})
        edit("maintenance negative cost", f"/api/mantenimientos/{mid}/", m, {"service_type_id": 2, "diagnosis_id": did, "service_mileage": "1500", "total_cost": "-5", "date": today(),
                                                                          "operator_ids": [], "spare_parts": []})
        edit("maintenance spare qty above stock", f"/api/mantenimientos/{mid}/", m, {"service_type_id": 2, "diagnosis_id": did, "service_mileage": "1500", "total_cost": "5",
                                                                                   "date": today(), "operator_ids": [], "spare_parts": [{"id": part["id"], "quantity": 50}]})

        # ---- the manager locking himself out
        gid = self.manager.pk
        gp = f"/api/trabajadores/{gid}/"
        self.hit("manager deletes himself", g, "delete", gp, expect=(400, 403, 409))
        self.hit("manager deactivates himself", g, "put", gp, {**copy.deepcopy(base), "enrollment_id": self.manager.enrollment_id, "email": self.manager.email, "is_active": False, "role_id": self.manager.role_id}, expect=(400, 403))
        self.hit("manager changes his own role", g, "put", gp, {**copy.deepcopy(base), "enrollment_id": self.manager.enrollment_id, "email": self.manager.email, "role_id": self.operator.role_id}, expect=(400, 403))

        # ---- deleting things that have history
        self.hit("delete unit with history", g, "delete", f"/api/unidades/{unit['id']}/", expect=(400, 403, 409))
        self.hit("delete spare part already used", g, "delete", f"/api/refacciones/{part['id']}/", expect=(400, 403, 409))
        self.hit("delete worker with history (mechanic)", g, "delete", f"/api/trabajadores/{self.mechanic.pk}/", expect=(400, 403, 409))
        self.hit("delete report with diagnosis", g, "delete", f"/api/reportes-fallas/{rid}/", expect=(400, 403, 409))
        self.hit("delete diagnosis with maintenance", g, "delete", f"/api/diagnosticos/{did}/", expect=(400, 403, 404, 405, 409))
        self.hit("delete unknown id", g, "delete", "/api/unidades/999999/", expect=(404,))
        self.hit("delete worker twice (first)", g, "delete", wp, expect=(200, 204))
        self.hit("delete worker twice (second)", g, "delete", wp, expect=(404,))
        self.hit("get the deleted worker", g, "get", wp, expect=(404,))

        # ---- other people's records and wrong roles
        self.hit("operator edits a maintenance", o, "put", f"/api/mantenimientos/{mid}/", {}, expect=(403, 404))
        self.hit("operator deletes a maintenance", o, "delete", f"/api/mantenimientos/{mid}/", expect=(403, 404))
        self.hit("operator creates a diagnosis", o, "post", "/api/diagnosticos/", {}, expect=(403,))
        self.hit("operator creates a maintenance", o, "post", "/api/mantenimientos/", {}, expect=(403,))
        self.hit("operator creates a part", o, "post", "/api/refacciones/", {}, expect=(403,))
        self.hit("operator creates a unit", o, "post", "/api/unidades/", {}, expect=(403,))
        self.hit("operator assigns a mechanic", o, "post", f"/api/reportes-fallas/{rid}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()}, expect=(403,))
        self.hit("mechanic creates a report", m, "post", "/api/reportes-fallas/", {}, expect=(403,))
        self.hit("mechanic creates a checklist", m, "post", "/api/checklists/", {}, expect=(403,))
        self.hit("mechanic creates a unit", m, "post", "/api/unidades/", {}, expect=(403,))
        self.hit("mechanic deletes a worker", m, "delete", f"/api/trabajadores/{self.operator.pk}/", expect=(403,))
        self.hit("mechanic reads the audit log", m, "get", "/api/bitacora/", expect=(403,))
        self.hit("mechanic stock movement", m, "post", f"/api/refacciones/{part['id']}/movimientos/", {"movement_type": "entry", "quantity": 5}, expect=(403,))
        self.hit("operator reads the dashboard", o, "get", "/api/dashboard/", expect=(401, 403, 404))
        for path in ("/api/unidades/", "/api/trabajadores/", "/api/reportes-fallas/", "/api/diagnosticos/", "/api/mantenimientos/"):
            self.hit("anonymous post " + path, anon, "post", path, {}, expect=(401, 403))
            self.hit("anonymous delete " + path, anon, "delete", path + "1/", expect=(401, 403, 404))

        # ---- wrong HTTP methods
        for path in ("/api/unidades/", "/api/reportes-fallas/", "/api/checklists/", "/api/refacciones/", "/api/auth/login/", "/api/auth/logout/", "/api/bitacora/"):
            for method in ("delete", "put", "patch"):
                self.hit(f"{method} on {path}", g, method, path, {}, expect=(405,))
        for path in ("/api/unidades/%d/" % unit["id"], "/api/reportes-fallas/%d/" % rid):
            self.hit("post on detail " + path, g, "post", path, {}, expect=(405,))
            self.hit("patch on detail " + path, g, "patch", path, {}, expect=(405,))
        self.hit("get on logout", g, "get", "/api/auth/logout/", expect=(405,))

        # ---- stock: the last piece cannot be used twice
        part2 = self.make_part("Ultima pieza", stock=1)
        for i in range(2):
            rep = self.make_report(unit)
            g.post_json(f"/api/reportes-fallas/{rep['id']}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()})
            d2 = m.post_json("/api/diagnosticos/", {"fault_report_id": rep["id"], "severity_id": 2, "date": today(), "detailed_cause": f"C{i}", "requires_repair": True, "unit_operable": True}).json()["diagnosis"]["id"]
            self.hit(f"use the last piece (try {i + 1})", m, "post", "/api/mantenimientos/", {"service_type_id": 2, "diagnosis_id": d2, "service_mileage": "1600", "total_cost": "1", "date": today(),
                                                                                         "operator_ids": [], "spare_parts": [{"id": part2["id"], "quantity": 1}]}, expect=(201,) if i == 0 else (400,))
        stock = g.get_json(f"/api/refacciones/{part2['id']}/").json()
        stock = stock.get("spare_part", stock).get("stock", stock.get("current_stock"))
        if stock is not None and stock < 0:
            BAD.append(f"[data] negative stock: {stock}")
        # deleting the maintenance gives the piece back
        if mid:
            before = g.get_json(f"/api/refacciones/{part['id']}/").json()
            self.hit("delete a maintenance", g, "delete", f"/api/mantenimientos/{mid}/", expect=(200, 204, 403))

        # ---- PDFs with strange data
        weird = self.make_part("Pieza <b>&</b> 😀 \" ' \\ % _", stock=2)
        long_rep = self.o.post_json("/api/reportes-fallas/", {"unit_id": unit["id"], "date": today(), "location": "<img src=x> & <b>", "description": ("<font color=red>x</font> & " * 80)[:1900]})
        for path in ("/api/reportes-fallas/", "/api/refacciones/", "/api/unidades/", "/api/trabajadores/", "/api/checklists/", "/api/diagnosticos/", "/api/mantenimientos/",
                     "/api/preventivo/vencimientos/", "/api/preventivo/planes/", "/api/bitacora/", f"/api/kardex/{unit['id']}/mantenimientos/", f"/api/kardex/{unit['id']}/fallas/"):
            self.hit("pdf " + path, g, "get", path, {"format": "pdf"}, expect=(200,), pdf=True)
            self.hit("pdf with search " + path, g, "get", path, {"format": "pdf", "q": "<b>&"}, expect=(200,), pdf=True)
        self.hit("pdf as operator on the units list", o, "get", "/api/unidades/", {"format": "pdf"}, expect=(401, 403))
        self.hit("kardex full pdf", g, "get", f"/api/kardex/{unit['id']}/", {"format": "pdf"}, expect=(200,), pdf=True)
        self.hit("kardex of a unit that does not exist", g, "get", "/api/kardex/999999/", expect=(404,))

        print(f"\n=== {COUNT[0]} probes, {len(BAD)} findings ===")
        for line in BAD:
            print(line)
