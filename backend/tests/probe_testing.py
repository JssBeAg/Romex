"""Exploratory 'tester' run: typical bad input against every form. Prints only what looks wrong."""

import copy

from fleet.models import InventoryMovement, UnitModel

from . import test_address_text
from .base import ApiClient, ApiTestCase, today

BAD = []
COUNT = [0]


class Probe(ApiTestCase):
    def hit(self, label, client, method, path, data=None, expect=(400,), raw=None, ctype="application/json"):
        COUNT[0] += 1
        try:
            if raw is not None:
                r = getattr(client, method)(path, raw, content_type=ctype)
            elif method == "get":
                r = client.get(path, data or {})
            else:
                r = getattr(client, method)(path, data if data is not None else {}, content_type="application/json")
            status, body = r.status_code, r.content[:140].decode("utf-8", "replace").replace("\n", " ")
        except Exception as exc:  # an unhandled exception is a 500 for the user
            status, body = "EXC", f"{type(exc).__name__}: {str(exc)[:110]}"
        if status not in expect:
            BAD.append(f"[{status}] {label} -> {body}")
        return status

    def tearDown(self):
        pass

    def test_probe(self):
        g, m, o = self.g, self.m, self.o
        unit = self.make_unit("P-1")
        unit2 = self.make_unit("P-2", operator=self.operator2)
        part = self.make_part("Filtro P", stock=5)
        mid = UnitModel.objects.first().pk
        U = "/api/unidades/"

        # ---- workers
        base = test_address_text.AddressTextTest.payload(self)
        W = "/api/trabajadores/"
        self.assertEqual(g.post_json(W, base).status_code, 201)
        def w(label, expect=(400,), **kw):
            d = copy.deepcopy(base); addr = kw.pop("address", None)
            d.update(kw)
            if addr: d["address"].update(addr)
            self.hit("worker " + label, g, "post", W, d, expect)
        w("duplicate matricula")
        w("duplicate matricula lowercase", enrollment_id="dt1")
        w("duplicate matricula with spaces", enrollment_id=" DT1 ")
        w("duplicate email", enrollment_id="DT2")
        w("duplicate email uppercase", enrollment_id="DT3", email="DT1@EXAMPLE.COM")
        w("matricula empty", enrollment_id="")
        w("matricula spaces only", enrollment_id="   ")
        w("matricula with spaces inside", enrollment_id="A B", email="ab@example.com")
        w("matricula sql", enrollment_id="x'; DROP TABLE--", email="s1@example.com")
        w("matricula emoji", enrollment_id="😀😀", email="s2@example.com")
        w("matricula null byte", enrollment_id="A\x00B", email="s3@example.com")
        w("name only spaces", enrollment_id="DT4", first_name="   ", email="s4@example.com")
        w("name html", enrollment_id="DT5", first_name="<script>alert(1)</script>", email="s5@example.com", expect=(201, 400))
        w("name 5000 chars", enrollment_id="DT6", first_name="a" * 5000, email="s6@example.com")
        w("name null byte", enrollment_id="DT7", first_name="Do\x00ra", email="s7@example.com")
        w("name digits", enrollment_id="DT8", first_name="12345", email="s8@example.com", expect=(201, 400))
        w("email invalid", enrollment_id="DT9", email="no-es-correo")
        w("email 300 chars", enrollment_id="DT10", email="a" * 300 + "@example.com")
        w("phone letters", enrollment_id="DT11", email="s11@example.com", phone_number="abc123")
        w("phone too long", enrollment_id="DT12", email="s12@example.com", phone_number="1" * 40)
        w("phone empty", enrollment_id="DT13", email="s13@example.com", phone_number="")
        w("role invalid id", enrollment_id="DT14", email="s14@example.com", role_id=99999)
        w("role string", enrollment_id="DT15", email="s15@example.com", role_id="abc")
        w("street null byte", enrollment_id="DT16", email="s16@example.com", address={"street": "Calle\x00X"})
        w("exterior number 500 chars", enrollment_id="DT17", email="s17@example.com", address={"exterior_number": "9" * 500})
        w("password only digits", enrollment_id="DT18", email="s18@example.com", password="12345678")
        w("password same as matricula", enrollment_id="DT19", email="s19@example.com", password="DT19")
        w("password missing", enrollment_id="DT20", email="s20@example.com", password="")
        for bad in (None, 123, [], {}, True):
            w(f"first_name type {type(bad).__name__}", enrollment_id="DT21", email="s21@example.com", first_name=bad)
        self.hit("worker body is a list", g, "post", W, raw="[1,2]")
        self.hit("worker invalid json", g, "post", W, raw="{bad json")
        self.hit("worker empty body", g, "post", W, raw="")
        self.hit("worker body null", g, "post", W, raw="null")

        # ---- units
        def u(label, expect=(400,), plate=None, **kw):
            d = {"economic_number": "PX-1", "unit_model_id": mid, "mileage": "100",
                 "plate": {"identifier": "ZZ9999", "state": "Coahuila de Zaragoza", "start_date": today()}}
            d.update(kw)
            if plate is not None: d["plate"].update(plate)
            self.hit("unit " + label, g, "post", U, d, expect)
        u("duplicate number", economic_number="P-1", plate={"identifier": "UNIQ1"})
        u("duplicate number lowercase", economic_number="p-1", plate={"identifier": "UNIQ2"})
        u("duplicate number spaces", economic_number=" P-1 ", plate={"identifier": "UNIQ3"})
        u("duplicate plate", economic_number="PX-2", plate={"identifier": "PLP1"})
        u("duplicate plate lowercase", economic_number="PX-3", plate={"identifier": "plp1"})
        u("number empty", economic_number="")
        u("number spaces", economic_number="    ")
        u("number 5000 chars", economic_number="9" * 5000)
        u("number null byte", economic_number="A\x00")
        u("number html", economic_number="<b>1</b>", plate={"identifier": "H1"}, expect=(201, 400))
        for mil in ("-1", "-100", "abc", "", "12.5", "1e9", "99999999999", str(10 ** 30), "NaN", "Infinity", None, [], True):
            u(f"mileage {mil!r}", economic_number="PM", plate={"identifier": "PM1"}, mileage=mil)
        u("model invalid", unit_model_id=999999)
        u("model string", unit_model_id="abc")
        u("model missing", unit_model_id=None)
        u("plate empty", plate={"identifier": ""})
        u("plate 200 chars", plate={"identifier": "A" * 200})
        u("plate null byte", plate={"identifier": "A\x00B"})
        u("plate date invalid", plate={"start_date": "2026-13-45"})
        u("plate date text", plate={"start_date": "ayer"})
        u("plate date year 0001", plate={"start_date": "0001-01-01"}, expect=(201, 400))
        u("plate date far future", plate={"start_date": "9999-12-31"}, expect=(201, 400))
        u("plate state invalid", plate={"state": "Narnia"})
        self.hit("unit plate missing", g, "post", U, {"economic_number": "PN", "unit_model_id": mid, "mileage": "100"})
        u("operator already has a unit", economic_number="PX-9", plate={"identifier": "PX9"},
          new_operator={"operator_id": self.operator.pk, "start_date": today()})
        u("operator is a mechanic", economic_number="PX-10", plate={"identifier": "PX10"},
          new_operator={"operator_id": self.mechanic.pk, "start_date": today()})
        u("operator id 999999", economic_number="PX-11", plate={"identifier": "PX11"},
          new_operator={"operator_id": 999999, "start_date": today()})
        self.hit("unit id not found", g, "get", U + "999999/", expect=(404,))
        self.hit("unit id text", g, "get", U + "abc/", expect=(404,))
        self.hit("unit id huge", g, "get", U + "9" * 40 + "/", expect=(404,))

        # ---- spare parts
        R = "/api/refacciones/"
        def sp(label, expect=(400,), **kw):
            d = {"name": "Pieza X", "unit_price": "10", "min_stock": 1, "initial_stock": 1}
            d.update(kw)
            self.hit("part " + label, g, "post", R, d, expect)
        sp("duplicate name", name="Filtro P")
        sp("duplicate name lowercase", name="filtro p")
        sp("duplicate name spaces", name="  Filtro P  ")
        sp("name empty", name="")
        sp("name 5000", name="a" * 5000)
        sp("name null byte", name="a\x00b")
        for v in ("-1", "abc", "99999999999999999999", "1.999", "", "NaN", "Infinity", None, [], "1e400"):
            sp(f"price {v!r}", name="PrecioX", unit_price=v, expect=(400,) if v not in ("", None) else (201, 400))
        for v in (-1, "abc", 10 ** 12, 1.5, "1.5", None, [], True, "99999999999999999999"):
            sp(f"min_stock {v!r}", name="MinX", min_stock=v)
        for v in (-5, "abc", 10 ** 12, 2.5, "2.5", None, [], "99999999999999999999"):
            sp(f"initial_stock {v!r}", name="IniX", initial_stock=v)
        M = f"{R}{part['id']}/movimientos/"
        for mt, q, label in ((InventoryMovement.ENTRY, -3, "entry negative"), (InventoryMovement.ENTRY, 0, "entry zero"),
                             (InventoryMovement.ENTRY, 10 ** 12, "entry huge"), (InventoryMovement.ENTRY, "1.5", "entry decimal"),
                             (InventoryMovement.ADJUSTMENT, -999, "adjustment below zero"), (InventoryMovement.ADJUSTMENT, 10 ** 12, "adjustment huge"),
                             ("otra", 1, "type invalid"), (None, 1, "type none")):
            self.hit("movement " + label, g, "post", M, {"movement_type": mt, "quantity": q, "note": "n"})
        self.hit("movement note 5000", g, "post", M, {"movement_type": InventoryMovement.ENTRY, "quantity": 1, "note": "n" * 5000})
        self.hit("movement note null byte", g, "post", M, {"movement_type": InventoryMovement.ENTRY, "quantity": 1, "note": "n\x00"})

        # ---- fault reports
        F = "/api/reportes-fallas/"
        def fr(label, expect=(400,), **kw):
            d = {"unit_id": unit["id"], "date": today(), "location": "Autopista", "description": "Falla"}
            d.update(kw)
            self.hit("report " + label, o, "post", F, d, expect)
        fr("unit missing", unit_id=None)
        fr("unit 999999", unit_id=999999)
        fr("unit text", unit_id="abc")
        fr("unit of another operator", unit_id=unit2["id"], expect=(400, 403, 404))
        fr("date invalid", date="2026-13-45")
        fr("date text", date="hoy")
        fr("date future", date="2099-01-01")
        fr("date 1900", date="1900-01-01", expect=(201, 400))
        fr("date 0001", date="0001-01-01", expect=(201, 400))
        fr("location empty", location="")
        fr("location spaces", location="    ")
        fr("location null byte", location="a\x00b")
        fr("location 500", location="a" * 500)
        fr("description spaces", description="   ")
        fr("description null byte", description="a\x00b")
        fr("description emoji", description="🔥🚛" * 50, expect=(201,))
        fr("description html", description="<img src=x onerror=alert(1)>", expect=(201,))
        fr("description sql", description="'; DROP TABLE fleet_faultreport;--", expect=(201,))
        for bad in (None, 123, [], {}):
            fr(f"description type {type(bad).__name__}", description=bad)

        # ---- checklists
        C = "/api/checklists/"
        def ck(label, expect=(400,), **kw):
            d = {"unit_id": unit["id"], "date": today(), "recorded_mileage": "1200", "tire_pressure": "32", "tire_tread_depth": "8",
                 "lights_ok": True, "fluids_ok": True, "no_cracks": True, "trip_description": "Viaje"}
            d.update(kw)
            self.hit("checklist " + label, o, "post", C, d, expect)
        for field, vals in (("recorded_mileage", ("-1", "abc", "", "1e30", str(10 ** 30), "99999999999", "500")),
                            ("tire_pressure", ("-5", "0", "abc", "", "99999999", "1e30")),
                            ("tire_tread_depth", ("-1", "0", "abc", "", "99999999", "1e30"))):
            for v in vals:
                ck(f"{field} {v!r}", **{field: v}, expect=(201, 400) if v in ("0",) else (400,))
        ck("lights string", lights_ok="si")
        ck("lights missing", lights_ok=None)
        ck("date future", date="2099-01-01")
        ck("unit 999999", unit_id=999999)
        ck("trip null byte", trip_description="a\x00b")

        # ---- diagnoses / maintenances
        report = self.make_report(unit)
        g.post_json(f"{F}{report['id']}/mecanicos/", {"mechanic_id": self.mechanic.pk, "start_date": today()})
        D = "/api/diagnosticos/"
        dd = {"fault_report_id": report["id"], "severity_id": 2, "date": today(), "detailed_cause": "Causa", "requires_repair": True, "unit_operable": True}
        for label, kw in (("severity 999", {"severity_id": 999}), ("severity text", {"severity_id": "x"}), ("report 999999", {"fault_report_id": 999999}),
                          ("cause spaces", {"detailed_cause": "  "}), ("cause null byte", {"detailed_cause": "a\x00"}),
                          ("date future", {"date": "2099-01-01"}), ("date before report", {"date": "2000-01-01"}),
                          ("requires_repair string", {"requires_repair": "quizas"}), ("operable missing", {"unit_operable": None})):
            self.hit("diagnosis " + label, m, "post", D, {**dd, **kw})
        m.post_json(D, dd)
        self.hit("diagnosis duplicate for same report", m, "post", D, dd)
        diag = m.get_json(D).json()
        MT = "/api/mantenimientos/"
        pm = {"service_type_id": 1, "unit_id": unit["id"], "service_mileage": "1500", "total_cost": "100", "date": today(), "operator_ids": [], "spare_parts": []}
        for field, vals in (("service_mileage", ("-1", "abc", "", "1e30", str(10 ** 30), "99999999999", "10")), ("total_cost", ("-1", "abc", "", "1e30", str(10 ** 30), "99999999999", "1.999")),
                            ("date", ("2099-01-01", "2026-13-45", "abc", ""))):
            for v in vals:
                self.hit(f"maintenance {field} {v!r}", m, "post", MT, {**pm, field: v})
        self.hit("maintenance spare qty > stock", m, "post", MT, {**pm, "spare_parts": [{"id": part["id"], "quantity": 999}]})
        self.hit("maintenance spare qty negative", m, "post", MT, {**pm, "spare_parts": [{"id": part["id"], "quantity": -2}]})
        self.hit("maintenance spare qty zero", m, "post", MT, {**pm, "spare_parts": [{"id": part["id"], "quantity": 0}]})
        self.hit("maintenance spare qty decimal", m, "post", MT, {**pm, "spare_parts": [{"id": part["id"], "quantity": 1.5}]})
        self.hit("maintenance same part twice", m, "post", MT, {**pm, "spare_parts": [{"id": part["id"], "quantity": 4}, {"id": part["id"], "quantity": 4}]})
        self.hit("maintenance spare unknown part", m, "post", MT, {**pm, "spare_parts": [{"id": 999999, "quantity": 1}]})
        self.hit("maintenance spare_parts not a list", m, "post", MT, {**pm, "spare_parts": "x"})
        self.hit("maintenance operator_ids not a list", m, "post", MT, {**pm, "operator_ids": "x"})
        self.hit("maintenance service type 999", m, "post", MT, {**pm, "service_type_id": 999})

        # ---- preventive plans
        P = "/api/preventivo/planes/"
        for label, kw in (("duplicate name", {"name": "Plan A"}), ("both intervals empty", {"every_km": None, "every_days": None}), ("km negative", {"every_km": -5}),
                          ("km zero", {"every_km": 0}), ("km huge", {"every_km": 10 ** 30}), ("days huge", {"every_days": 10 ** 12}), ("km text", {"every_km": "abc"}),
                          ("name empty", {"name": ""}), ("name null byte", {"name": "a\x00"})):
            pl = {"name": "Plan A", "description": "", "every_km": 5000, "every_days": 90, "unit_model_id": None, "is_active": True}
            if label == "duplicate name":
                g.post_json(P, {**pl, "name": "Plan A"})
            self.hit("plan " + label, g, "post", P, {**pl, **kw})

        # ---- searches, filters, paging on every list
        lists = ["/api/reportes-fallas/", "/api/checklists/", "/api/diagnosticos/", "/api/mantenimientos/", "/api/refacciones/", "/api/trabajadores/",
                 "/api/unidades/", "/api/preventivo/vencimientos/", "/api/preventivo/planes/", "/api/bitacora/", f"/api/kardex/{unit['id']}/mantenimientos/",
                 f"/api/kardex/{unit['id']}/fallas/", f"/api/kardex/{unit['id']}/checklists/"]
        for path in lists:
            for q in ("'; DROP TABLE x;--", "%", "_", "\\", "\x00", "<script>", "%%%%", "ñ", "😀", "a" * 3000, "[", "(", "*"):
                self.hit(f"search {q[:12]!r} on {path}", g, "get", path, {"q": q}, expect=(200,))
            for k, v in (("page", "0"), ("page", "-1"), ("page", "abc"), ("page", "9" * 30), ("page", "999999"), ("page_size", "0"), ("page_size", "-5"), ("page_size", "100000"),
                         ("page_size", "abc"), ("order", "drop"), ("order", "-nope"), ("order", "\x00"), ("date_from", "abc"), ("date_to", "2026-99-99"),
                         ("date_from", "9999-12-31"), ("date_from", "0001-01-01"), ("status", "abc"), ("status", "99999999999999999999"), ("user", "abc"), ("action", "'")):
                self.hit(f"param {k}={v[:10]!r} on {path}", g, "get", path, {k: v}, expect=(200, 400))

        # ---- login
        L = "/api/auth/login/"
        anon = ApiClient()
        for label, body in (("empty", {}), ("nulls", {"enrollment_id": None, "password": None}), ("numbers", {"enrollment_id": 123, "password": 456}),
                            ("lists", {"enrollment_id": [], "password": {}}), ("sql", {"enrollment_id": "' OR '1'='1", "password": "' OR '1'='1"}),
                            ("null byte", {"enrollment_id": "G1\x00", "password": "x"})):
            self.hit("login " + label, anon, "post", L, body, expect=(400, 401))
        self.hit("login invalid json", anon, "post", L, raw="{")
        self.hit("login get", anon, "get", L, expect=(405,))

        # ---- permissions
        for path in ("/api/trabajadores/", "/api/bitacora/", "/api/refacciones/", f"/api/kardex/{unit['id']}/mantenimientos/", "/api/preventivo/planes/"):
            self.hit("operator on " + path, o, "get", path, expect=(401, 403))
            self.hit("anonymous on " + path, anon, "get", path, expect=(401, 403))
        self.hit("operator reads other operator's report list ok", o, "get", F, expect=(200,))

        print(f"\n=== {COUNT[0]} probes, {len(BAD)} findings ===")
        for line in BAD:
            print(line)
