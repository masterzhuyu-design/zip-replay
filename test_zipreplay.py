import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

import zipreplay as z


class ReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = self.root / "甲.txt"
        self.a.write_bytes(b"x" * 90000)
        (self.root / "B").write_bytes(b"z")
        self.names = ["甲.txt", "B"]
        self.manifest = self.root / "include.json"
        self.manifest.write_text(json.dumps(self.names))
        self.archive = self.root / "release.zip"

    def perform(self, command):
        return z.run(command, self.root, self.manifest, self.archive)

    def test_metadata_and_order(self):
        first, second = io.BytesIO(), io.BytesIO()
        z.build(self.root, self.names, first)
        os.utime(self.a, (1111111111, 1111111111))
        z.build(self.root, self.names[::-1], second)
        self.assertEqual(first.getvalue(), second.getvalue())
        with zipfile.ZipFile(first) as archive:
            self.assertEqual(archive.namelist(), sorted(self.names))
            self.assertEqual(archive.getinfo("B").date_time, z.FIXED)
            self.assertEqual(archive.read("甲.txt"), self.a.read_bytes())

    def test_verify_and_alter(self):
        self.assertTrue(self.perform("pack")["ok"])
        self.assertTrue(self.perform("verify")["ok"])
        self.a.write_bytes(b"changed")
        self.assertFalse(self.perform("verify")["ok"])

    def test_difference_offset(self):
        self.perform("pack")
        altered = bytearray(self.archive.read_bytes())
        altered[73500] ^= 1
        self.archive.write_bytes(altered)
        self.assertEqual(self.perform("verify")["first_difference"], 73500)

    def test_truncation(self):
        self.perform("pack")
        self.archive.write_bytes(self.archive.read_bytes()[:10])
        self.assertEqual(self.perform("verify")["first_difference"], 10)

    def test_refuse_overwrite(self):
        self.archive.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.perform("pack")
        self.assertEqual(self.archive.read_bytes(), b"keep")

    def test_names(self):
        for names in ([], ["B","B"], ["/B"], ["../B"], ["C:/B"], ["con.csv"],
                      ["a\\b"], ["e\u0301"], ["."], ["B "], ["B","b"]):
            with self.subTest(names=names), self.assertRaises((ValueError, OSError)):
                z.allowed(self.root, names)

    def test_missing(self):
        self.a.unlink()
        with self.assertRaises(OSError):
            self.perform("pack")
        self.assertFalse(self.archive.exists())


if __name__ == "__main__":
    unittest.main()
