"""Optional photo of a unit: processing, permissions, replacing, removing and cleanup."""

import os
import re
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from audit.models import AuditLog
from fleet.models import Unit

from .base import ApiClient, ApiTestCase
from .test_photos import make_image

TEMP_MEDIA = tempfile.mkdtemp(prefix="romex-test-unit-media-")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class UnitPhotoTest(ApiTestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.unit = self.make_unit("FOTO-1")
        self.uid = self.unit["id"]

    def url(self):
        return f"/api/unidades/{self.uid}/foto/"

    def upload(self, file, client=None, query=""):
        return (client or self.g).post(self.url() + query, {"photo": file})

    def stored(self):
        return Unit.objects.get(pk=self.uid).photo

    def detail(self):
        return self.g.get_json(f"/api/unidades/{self.uid}/").json()["unit"]

    # -- upload and processing ------------------------------------------------------------
    def test_a_unit_has_no_photo_at_first(self):
        self.assertIsNone(self.unit["photo_url"])
        self.assertEqual(self.g.get(self.url()).status_code, 404)

    def test_upload_keeps_proportions_and_shrinks_large_images(self):
        r = self.upload(make_image(size=(2000, 1000)))
        self.assertEqual(r.status_code, 200, r.content)
        unit = r.json()["unit"]
        self.assertRegex(unit["photo_url"], rf"^unidades/{self.uid}/foto/\?v=[0-9a-f]{{32}}$")
        with Image.open(self.stored().path) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (800, 400))  # not cropped to a square
        self.assertTrue(self.stored().name.startswith("unidades/"))
        self.assertRegex(os.path.basename(self.stored().name), r"^[0-9a-f]{32}\.jpg$")

    def test_the_answer_is_the_whole_unit(self):
        unit = self.upload(make_image()).json()["unit"]
        self.assertEqual(unit["economic_number"], "FOTO-1")
        self.assertEqual(unit["current_plate"]["identifier"], self.unit["current_plate"]["identifier"])

    def test_png_with_transparency_and_webp_are_accepted(self):
        self.assertEqual(self.upload(make_image("PNG", mode="RGBA", color=(0, 0, 0, 0), name="a.png")).status_code, 200)
        self.assertEqual(self.upload(make_image("WEBP", name="a.webp")).status_code, 200)

    # -- what is refused ------------------------------------------------------------------
    def test_not_an_image_other_formats_heavy_and_missing_are_refused(self):
        fake = self.upload(SimpleUploadedFile("foto.jpg", b"esto no es una imagen", content_type="image/jpeg"))
        self.assertEqual(fake.status_code, 400)
        self.assertIn("no es una imagen válida", fake.json()["errors"]["photo"][0])
        gif = self.upload(make_image("GIF", name="a.gif"))
        self.assertIn("JPG, PNG o WebP", gif.json()["errors"]["photo"][0])
        big = SimpleUploadedFile("g.jpg", b"\xff\xd8" + b"0" * (5 * 1024 * 1024 + 10), content_type="image/jpeg")
        self.assertIn("5 MB", self.upload(big).json()["errors"]["photo"][0])
        self.assertEqual(self.g.post(self.url(), {}).status_code, 400)
        self.assertFalse(self.stored())

    def test_validation_only_does_not_save(self):
        self.assertEqual(self.upload(make_image(), query="?validar=1").json()["errors"], {})
        self.assertFalse(self.stored())

    def test_unknown_unit(self):
        self.assertEqual(self.g.post("/api/unidades/999999/foto/", {"photo": make_image()}).status_code, 404)
        self.assertEqual(self.g.get("/api/unidades/999999/foto/").status_code, 404)

    # -- permissions ----------------------------------------------------------------------
    def test_only_the_manager_can_see_upload_or_remove(self):
        self.upload(make_image())
        for client in (self.o, self.m):
            self.assertEqual(client.get(self.url()).status_code, 403)
            self.assertEqual(self.upload(make_image(), client=client).status_code, 403)
            self.assertEqual(client.delete(self.url()).status_code, 403)
        anon = ApiClient()
        self.assertEqual(anon.get(self.url()).status_code, 401)
        self.assertEqual(self.upload(make_image(), client=anon).status_code, 401)
        self.assertTrue(self.stored())

    def test_manager_gets_the_image_with_safe_headers(self):
        self.upload(make_image())
        r = self.g.get(self.url())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/jpeg")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertIn("private", r["Cache-Control"])
        self.assertEqual(b"".join(r.streaming_content)[:2], b"\xff\xd8")

    def test_list_and_detail_carry_the_photo_address(self):
        other = self.make_unit("FOTO-2", operator=None)
        self.upload(make_image())
        rows = self.g.get_json("/api/unidades/", page_size=100).json()["units"]
        by_id = {u["id"]: u for u in rows}
        self.assertIsNotNone(by_id[self.uid]["photo_url"])
        self.assertIsNone(by_id[other["id"]]["photo_url"])
        self.assertIsNotNone(self.detail()["photo_url"])

    # -- replacing, removing, editing, deleting --------------------------------------------
    def test_replacing_deletes_the_old_file_and_changes_the_address(self):
        self.upload(make_image())
        old, first_url = self.stored().path, self.detail()["photo_url"]
        self.upload(make_image(color=(0, 0, 200)))
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.isfile(self.stored().path))
        self.assertNotEqual(first_url, self.detail()["photo_url"])

    def test_removing_deletes_the_file(self):
        self.upload(make_image())
        path = self.stored().path
        r = self.g.delete(self.url())
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["unit"]["photo_url"])
        self.assertFalse(os.path.exists(path))
        self.assertEqual(self.g.get(self.url()).status_code, 404)
        self.assertEqual(self.g.delete(self.url()).status_code, 200)  # harmless twice

    def test_editing_the_unit_keeps_the_photo(self):
        self.upload(make_image())
        before = self.stored().name
        r = self.g.put_json(
            f"/api/unidades/{self.uid}/",
            {
                "economic_number": "FOTO-1",
                "unit_model_id": self.unit["unit_model"]["id"],
                "mileage": str(self.unit["mileage"]),
                "is_active": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.stored().name, before)
        self.assertRegex(r.json()["unit"]["photo_url"], r"^unidades/\d+/foto/\?v=[0-9a-f]{32}$")

    def test_deleting_the_unit_deletes_the_file(self):
        fresh = self.make_unit("FOTO-3", operator=None)
        self.g.post(f"/api/unidades/{fresh['id']}/foto/", {"photo": make_image()})
        path = Unit.objects.get(pk=fresh["id"]).photo.path
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(self.g.delete(f"/api/unidades/{fresh['id']}/").status_code, 200)
        self.assertFalse(os.path.exists(path))

    def test_the_change_is_audited_without_the_file_content(self):
        self.upload(make_image())
        entry = AuditLog.objects.filter(action=AuditLog.UPDATE, table_name="unidades").order_by("-id").first()
        self.assertIsNotNone(entry)
        self.assertIn("Fotografía", entry.changes)
        self.assertTrue(re.match(r"^unidades/", str(entry.changes["Fotografía"][1])))
