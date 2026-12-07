"""A manager manages mechanics and operators and himself; managers are managed by the administrator."""

from accounts.models import PhoneCode, Sex, User
from accounts.roles import MANAGER_ROLE

from .base import ApiTestCase, make_user


class ManagerScopeTest(ApiTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.manager2 = make_user("G2", MANAGER_ROLE)

    def roles(self):
        return {r["label"]: r["id"] for r in self.g.get("/api/trabajadores/catalogos/").json()["roles"]}

    def payload(self, worker, **over):
        data = self.g.get_json(f"/api/trabajadores/{worker.pk}/").json()["worker"]
        body = {
            "enrollment_id": data["enrollment_id"], "first_name": data["first_name"] + "x",
            "paternal_surname": data["paternal_surname"], "maternal_surname": data["maternal_surname"],
            "email": data["email"], "phone_code_id": PhoneCode.objects.get(iso="MX").pk,
            "phone_number": data["phone_number"], "sex_id": Sex.objects.first().pk,
            "role_id": data["role"]["id"], "is_active": True, "password": "",
            "address": {k: data["address"][k] for k in ("state", "municipality", "neighborhood", "street", "exterior_number", "interior_number")},
        }
        body.update(over)
        return body

    def test_other_managers_are_not_listed_or_reachable(self):
        ids = [w["id"] for w in self.g.get_json("/api/trabajadores/", page_size=100).json()["workers"]]
        self.assertIn(self.manager.pk, ids)  # himself
        self.assertNotIn(self.manager2.pk, ids)
        url = f"/api/trabajadores/{self.manager2.pk}/"
        self.assertEqual(self.g.get(url).status_code, 404)
        self.assertEqual(self.g.put_json(url, self.payload(self.manager)).status_code, 404)
        self.assertEqual(self.g.delete(url).status_code, 404)
        self.assertEqual(self.g.delete(url + "foto/").status_code, 404)
        self.assertTrue(User.objects.filter(pk=self.manager2.pk).exists())

    def test_the_manager_role_is_not_offered_and_cannot_be_given(self):
        self.assertNotIn(MANAGER_ROLE, self.roles())
        manager_role_id = self.manager.role_id
        created = self.g.post_json("/api/trabajadores/", self.payload(self.operator, enrollment_id="NG1", email="ng1@example.com", role_id=manager_role_id, password="Temporal12345x"))
        self.assertEqual(created.status_code, 400)
        self.assertIn("role_id", created.json()["errors"])
        promote = self.g.put_json(f"/api/trabajadores/{self.operator.pk}/", self.payload(self.operator, role_id=manager_role_id))
        self.assertEqual(promote.status_code, 400)
        self.assertIn("role_id", promote.json()["errors"])
        self.assertNotEqual(User.objects.get(pk=self.operator.pk).role_id, manager_role_id)

    def test_a_manager_can_edit_himself_but_not_his_role(self):
        url = f"/api/trabajadores/{self.manager.pk}/"
        ok = self.g.put_json(url, self.payload(self.manager))
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertTrue(User.objects.get(pk=self.manager.pk).first_name.endswith("x"))
        bad = self.g.put_json(url, self.payload(self.manager, role_id=self.roles()["Operador"]))
        self.assertEqual(bad.status_code, 400)
        self.assertIn("role_id", bad.json()["errors"])
        self.assertEqual(User.objects.get(pk=self.manager.pk).role.name, MANAGER_ROLE)

    def test_mechanics_and_operators_are_still_managed(self):
        url = f"/api/trabajadores/{self.mechanic2.pk}/"
        self.assertEqual(self.g.put_json(url, self.payload(self.mechanic2)).status_code, 200)
        self.assertEqual(self.g.delete(url).status_code, 200)
