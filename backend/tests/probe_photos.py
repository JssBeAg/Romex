"""Exploratory 'tester' run for uploads: files that are not images, empty, huge, corrupt, with odd names."""

import io
import os
import struct
import tempfile
import zlib

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from . import test_address_text
from .base import ApiTestCase, today

BAD = []


def png(width=20, height=20, color=(200, 30, 40)):
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, "PNG")
    return buf.getvalue()


def bomb_png(width, height):
    """A valid PNG of width x height whose compressed data is tiny (all pixels equal)."""
    raw = b"".join(b"\x00" + b"\x00" * (width * 3) for _ in range(height)) if width * height < 4_000_000 else None
    row = zlib.compressobj()
    data = b""
    line = b"\x00" + b"\x00" * (width * 3)
    for _ in range(height):
        data += row.compress(line)
    data += row.flush()

    def chunk(tag, body):
        c = struct.pack(">I", len(body)) + tag + body
        return c + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", data) + chunk(b"IEND", b"")


def jpeg_with_gps():
    buf = io.BytesIO()
    img = Image.new("RGB", (40, 40), (10, 120, 200))
    exif = Image.Exif()
    exif[0x010F] = "Camara secreta"  # Make
    exif[0x8825] = {1: "N", 2: (25.0, 40.0, 0.0), 3: "W", 4: (100.0, 59.0, 0.0)}  # GPS block
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


class PhotoProbe(ApiTestCase):
    def up(self, label, client, path, files, data=None, method="post", expect=(400,)):
        try:
            r = getattr(client, method)(path, {**(data or {}), **files})
            status, body = r.status_code, r.content[:150].decode("utf-8", "replace")
        except Exception as exc:
            status, body = "EXC", f"{type(exc).__name__}: {str(exc)[:110]}"
        if status not in expect:
            BAD.append(f"[{status}] {label} -> {body}")
        return status

    def test_probe(self):
        tmp = tempfile.mkdtemp()
        with override_settings(MEDIA_ROOT=tmp):
            self.run_probe(tmp)

    def run_probe(self, tmp):
        g, o = self.g, self.o
        part = self.make_part("Pieza foto", stock=1)
        PART = f"/api/refacciones/{part['id']}/foto/"
        worker = g.post_json("/api/trabajadores/", test_address_text.AddressTextTest.payload(self))
        WORK = f"/api/trabajadores/{worker.json()['worker']['id']}/foto/"
        unit = self.make_unit("F-1")

        def f(name, content, ctype="image/png"):
            return (name, content, ctype)

        cases = [
            ("text renamed .jpg", f("a.jpg", b"esto no es una imagen", "image/jpeg"), (400,)),
            ("empty file", f("a.png", b"", "image/png"), (400,)),
            ("html as png", f("a.png", b"<html><script>alert(1)</script></html>", "image/png"), (400,)),
            ("svg", f("a.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', "image/svg+xml"), (400,)),
            ("gif", f("a.gif", self.gif(), "image/gif"), (400,)),
            ("pdf", f("a.pdf", b"%PDF-1.4 fake", "application/pdf"), (400,)),
            ("truncated png", f("a.png", png()[:40], "image/png"), (400,)),
            ("corrupt jpg header only", f("a.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 20, "image/jpeg"), (400,)),
            ("6 MB file", f("a.png", png() + b"\x00" * (6 * 1024 * 1024), "image/png"), (400,)),
            ("pixel bomb 20000x20000", f("a.png", bomb_png(20000, 20000), "image/png"), (400,)),
            ("pixel bomb 100000x100000", f("a.png", bomb_png(100000, 2000), "image/png"), (400,)),
            ("name path traversal", f("../../../etc/passwd.png", png()), (200,)),
            ("name 500 chars", f("a" * 500 + ".png", png()), (200,)),
            ("name emoji", f("😀.png", png()), (200,)),
            ("name null byte", f("a\x00.png", png()), (200, 400)),
            ("valid png", f("ok.png", png()), (200,)),
            ("1x1 png", f("uno.png", png(1, 1)), (200,)),
            ("jpeg with gps", f("gps.jpg", jpeg_with_gps(), "image/jpeg"), (200,)),
        ]
        for label, spec, expect in cases:
            self.up("part " + label, g, PART, {"photo": SimpleUploadedFile(spec[0], spec[1], content_type=spec[2])}, expect=expect)
            self.up("worker " + label, g, WORK, {"photo": SimpleUploadedFile(spec[0], spec[1], content_type=spec[2])}, expect=expect)
        self.up("part no file", g, PART, {}, expect=(400,))
        self.up("part photo as text field", g, PART, {"photo": "texto"}, expect=(400,))
        self.up("part wrong field name", g, PART, {"imagen": SimpleUploadedFile("a.png", png(), content_type="image/png")}, expect=(400,))
        self.up("operator uploads worker photo", o, WORK, {"photo": SimpleUploadedFile("ok.png", png(), content_type="image/png")}, expect=(401, 403))

        # the saved photos have no metadata
        saved = []
        for root, _, names in os.walk(tmp):
            saved += [os.path.join(root, n) for n in names]
        for path in saved:
            try:
                with Image.open(path) as im:
                    if im.getexif() or "exif" in im.info or "gps" in str(im.info).lower():
                        BAD.append(f"[meta] a saved photo keeps metadata: {os.path.basename(path)}")
            except Exception as exc:
                BAD.append(f"[file] saved file is not readable as an image: {os.path.basename(path)} {type(exc).__name__}")
            if ".." in os.path.relpath(path, tmp):
                BAD.append(f"[path] saved outside the media folder: {path}")
        outside = [p for p in os.listdir("/home/claude/romex/Romex/backend") if p == "etc"]
        if outside:
            BAD.append("[path] traversal created a folder 'etc'")

        # report evidence (multipart, several photos)
        F = "/api/reportes-fallas/"
        base = {"unit_id": unit["id"], "date": today(), "location": "Autopista", "description": "Con fotos"}

        def ev(label, images, expect=(400,), **extra):
            files = {"images": [SimpleUploadedFile(n, c, content_type=t) for n, c, t in images]}
            data = {**base, "description": f"Con fotos {label}", **extra}
            try:
                r = o.post(F, {**data, **files})
                status, body = r.status_code, r.content[:150].decode("utf-8", "replace")
            except Exception as exc:
                status, body = "EXC", f"{type(exc).__name__}: {str(exc)[:110]}"
            if status not in expect:
                BAD.append(f"[{status}] evidence {label} -> {body}")

        ok = ("ok.png", png(), "image/png")
        ev("5 photos", [ok] * 5, expect=(201,))
        ev("6 photos", [ok] * 6)
        ev("text as photo", [("a.jpg", b"no soy imagen", "image/jpeg")])
        ev("empty file", [("a.png", b"", "image/png")])
        ev("6 MB photo", [("a.png", png() + b"\x00" * (6 * 1024 * 1024), "image/png")])
        ev("pixel bomb", [("a.png", bomb_png(20000, 20000), "image/png")])
        ev("svg", [("a.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml")])
        ev("5 photos of 4.9 MB (25 MB request)", [("a.png", png() + b"\x00" * int(4.9 * 1024 * 1024), "image/png")] * 5, expect=(201, 400, 413))
        ev("photo name traversal", [("../../x.png", png(), "image/png")], expect=(201,))

        print(f"\n=== photo probes: {len(BAD)} findings ===")
        for line in BAD:
            print(line)

    def gif(self):
        buf = io.BytesIO()
        Image.new("P", (10, 10)).save(buf, "GIF")
        return buf.getvalue()
