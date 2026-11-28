"""route_doc.py — 파일 머리·환경으로 DRM 갈래를 정한다(앱·문서 내용 없이)."""
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import route_doc as rd  # noqa: E402


class TestRouteDoc(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.old_env = os.environ.pop("DOC_DRM_ENV", None)

    def tearDown(self):
        self.tmp.cleanup()
        if self.old_env is not None:
            os.environ["DOC_DRM_ENV"] = self.old_env

    def file(self, name, data):
        p = os.path.join(self.d, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def hwpx(self, name="a.hwpx"):
        p = os.path.join(self.d, name)
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("mimetype", "application/hwp+zip")
            z.writestr("Contents/section0.xml", "<x/>")
        return p

    def test_docuray_is_protected_in_any_env(self):
        p = self.file("a.hwpx", b"BMS DocuRay" + b"\0" * 32)
        for env in ("docuray", "none"):
            self.assertEqual(rd.route(p, env)["route"], "protected")

    def test_plain_hwpx_depends_on_env(self):
        p = self.hwpx()
        self.assertEqual(rd.route(p, "docuray")["route"], "decrypted")
        self.assertEqual(rd.route(p, "other")["route"], "decrypted")
        r = rd.route(p, "none")
        self.assertEqual((r["route"], r["head"]), ("plain", "plain_zip"))
        self.assertIn("HWPX", r["detail"])

    def test_unknown_wrapper_is_protected(self):
        p = self.file("a.docx", b"XYZDRM\x01\x02" + b"\0" * 32)
        self.assertEqual(rd.route(p, "none")["route"], "protected")

    def test_missing_is_new_and_empty_is_unknown(self):
        self.assertEqual(rd.route(os.path.join(self.d, "새.hwpx"), "none")["route"], "new")
        self.assertEqual(rd.route(self.file("e.hwpx", b""), "none")["route"], "unknown")

    def test_pdf_plain(self):
        self.assertEqual(rd.route(self.file("a.pdf", b"%PDF-1.7\n"), "none")["route"], "plain")

    def test_env_override(self):
        os.environ["DOC_DRM_ENV"] = "none"
        self.assertEqual(rd.drm_env(), ("none", "DOC_DRM_ENV"))
        self.assertEqual(rd.drm_env("docuray"), ("docuray", "--drm-env"))

    def test_json_output_has_no_document_text(self):
        p = self.hwpx()
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(rd.main([p, "--drm-env", "none", "--json"]), 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["drm_env"], "none")
        self.assertEqual(out["files"][0]["route"], "plain")
        self.assertNotIn("<x/>", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
