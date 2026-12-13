"""Tests for dupes.py. Run with: python3 tests/test_dupes.py"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import dupes  # noqa: E402


class DupeTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, relative, content, mtime=None):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path


class SizeTests(unittest.TestCase):
    def test_parse_size(self):
        self.assertEqual(dupes.parse_size("10"), 10)
        self.assertEqual(dupes.parse_size("10k"), 10240)
        self.assertEqual(dupes.parse_size("1.5m"), 1572864)
        self.assertEqual(dupes.parse_size("2G"), 2 * 1024 ** 3)
        with self.assertRaises(ValueError):
            dupes.parse_size("abc")
        with self.assertRaises(ValueError):
            dupes.parse_size("10x")

    def test_human_size(self):
        self.assertEqual(dupes.human_size(512), "512 B")
        self.assertEqual(dupes.human_size(2048), "2.0 KB")
        self.assertEqual(dupes.human_size(5 * 1024 ** 2), "5.0 MB")


class FindTests(DupeTestCase):
    def test_same_content_different_names_is_one_group(self):
        self.write("a/report.pdf", "same bytes here")
        self.write("b/report (1).pdf", "same bytes here")
        groups = dupes.find_duplicates(self.root)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].copies, 2)
        self.assertEqual(groups[0].wasted, len("same bytes here"))

    def test_same_size_different_content_is_not_a_duplicate(self):
        self.write("a.txt", "aaaa")
        self.write("b.txt", "bbbb")
        self.assertEqual(dupes.find_duplicates(self.root), [])

    def test_empty_files_are_duplicates_of_each_other(self):
        self.write("one.txt", "")
        self.write("two.txt", "")
        groups = dupes.find_duplicates(self.root, min_size=0)
        self.assertEqual(len(groups), 1)

    def test_min_size_skips_small_files(self):
        self.write("a.txt", "tiny")
        self.write("b.txt", "tiny")
        self.assertEqual(dupes.find_duplicates(self.root, min_size=10), [])

    def test_extension_filter(self):
        self.write("a.jpg", "photo bytes")
        self.write("b.jpg", "photo bytes")
        self.write("c.txt", "photo bytes")
        groups = dupes.find_duplicates(self.root, extensions={"jpg"})
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0].copies, 2)

    def test_hidden_files_skipped_unless_asked(self):
        self.write(".cache/blob.bin", "hidden bytes")
        self.write("blob.bin", "hidden bytes")
        self.assertEqual(dupes.find_duplicates(self.root), [])
        self.assertEqual(len(dupes.find_duplicates(self.root, skip_hidden=False)), 1)

    def test_three_copies_waste_two_files(self):
        for name in ("a.dat", "b.dat", "c.dat"):
            self.write(name, "x" * 100)
        groups = dupes.find_duplicates(self.root)
        self.assertEqual(groups[0].copies, 3)
        self.assertEqual(groups[0].wasted, 200)

    def test_oldest_copy_is_the_one_kept(self):
        old = self.write("old.jpg", "picture bytes", mtime=1_600_000_000)
        new = self.write("new.jpg", "picture bytes", mtime=1_700_000_000)
        groups = dupes.find_duplicates(self.root)
        self.assertEqual(groups[0].paths[0], old)
        self.assertEqual(groups[0].extras(), [new])

    def test_biggest_waste_is_reported_first(self):
        self.write("small1.txt", "s" * 10)
        self.write("small2.txt", "s" * 10)
        self.write("big1.txt", "b" * 500)
        self.write("big2.txt", "b" * 500)
        groups = dupes.find_duplicates(self.root)
        self.assertEqual(groups[0].size, 500)

    def test_json_shape(self):
        self.write("a.txt", "hello there")
        self.write("b.txt", "hello there")
        payload = json.loads(dupes.as_json(dupes.find_duplicates(self.root)))
        self.assertEqual(payload["extra_copies"], 1)
        self.assertEqual(len(payload["groups"]), 1)
        self.assertEqual(payload["groups"][0]["copies"], 2)


class DeleteTests(DupeTestCase):
    def test_delete_keeps_one_copy(self):
        keep = self.write("keep.jpg", "same picture", mtime=1_600_000_000)
        gone = self.write("gone.jpg", "same picture", mtime=1_700_000_000)
        groups = dupes.find_duplicates(self.root)
        deleted, freed = dupes.delete_extras(groups, self.root, assume_yes=True)
        self.assertEqual(deleted, 1)
        self.assertEqual(freed, len("same picture"))
        self.assertTrue(keep.exists())
        self.assertFalse(gone.exists())

    def test_delete_refuses_paths_outside_the_scanned_folder(self):
        self.write("a.txt", "hello there")
        self.write("b.txt", "hello there")
        outside = Path(tempfile.mkdtemp()) / "c.txt"
        outside.write_text("hello there")
        try:
            groups = dupes.find_duplicates(self.root)
            groups[0].paths.append(outside)
            deleted, _ = dupes.delete_extras(groups, self.root, assume_yes=True)
            # only the copy inside the scanned folder goes; the outside file survives
            self.assertEqual(deleted, 1)
            self.assertFalse((self.root / "b.txt").exists())
            self.assertTrue(outside.exists())
        finally:
            outside.unlink()
            outside.parent.rmdir()

    def test_nothing_deleted_without_confirmation(self):
        self.write("a.txt", "same bytes")
        self.write("b.txt", "same bytes")
        groups = dupes.find_duplicates(self.root)
        import builtins
        original = builtins.input
        builtins.input = lambda *args: "no"
        try:
            deleted, _ = dupes.delete_extras(groups, self.root, assume_yes=False)
        finally:
            builtins.input = original
        self.assertEqual(deleted, 0)
        self.assertTrue((self.root / "b.txt").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
