import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import images


class _Crop:
    TABLE = "crops"
    def __init__(self, id=None, name="Tomatoes"):
        self.id, self.name = id, name


class _Greenhouse:
    TABLE = "greenhouses"
    def __init__(self, code="GH-01"):
        self.code = code


class _Worker:
    TABLE = "workers"
    def __init__(self, id=None):
        self.id = id


class _Farmer:
    TABLE = "farmers"
    def __init__(self, id=None):
        self.id = id


class ImageStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._old_dir = images.USER_IMAGES_DIR
        images.USER_IMAGES_DIR = Path(self._tmp.name) / "user_images"
        self.addCleanup(lambda: setattr(images, "USER_IMAGES_DIR", self._old_dir))
        self.src = Path(self._tmp.name) / "my photo.JPG"
        self.src.write_bytes(b"\xff\xd8original-bytes\xff\xd9")

    def test_no_override_by_default(self):
        self.assertIsNone(images.get_override("crop:1"))
        self.assertIsNone(images.get_override(None))

    def test_set_copies_file_unchanged_and_persists(self):
        dest = images.set_override("crop:1", self.src)
        self.assertEqual(dest.read_bytes(), self.src.read_bytes())   # byte-for-byte: nothing re-compressed
        self.assertEqual(images.get_override("crop:1"), dest)         # a fresh read of the manifest (= restart)
        self.assertTrue(self.src.exists())                            # the original is left alone

    def test_replacing_removes_old_file(self):
        first = images.set_override("banner:crops", self.src)
        second = images.set_override("banner:crops", self.src)
        self.assertNotEqual(first, second)
        self.assertFalse(first.exists())
        self.assertTrue(second.exists())

    def test_clear_goes_back_to_default(self):
        dest = images.set_override("promo", self.src)
        self.assertTrue(images.clear_override("promo"))
        self.assertIsNone(images.get_override("promo"))
        self.assertFalse(dest.exists())
        self.assertFalse(images.clear_override("promo"))

    def test_rejects_bad_files(self):
        bad = Path(self._tmp.name) / "notes.txt"
        bad.write_text("hello")
        with self.assertRaises(images.ImageError):
            images.set_override("crop:1", bad)
        with self.assertRaises(images.ImageError):
            images.set_override("crop:1", Path(self._tmp.name) / "missing.png")

    def test_rename_slot_keeps_picture(self):
        dest = images.set_override("greenhouse:gh-01", self.src)
        images.rename_slot("greenhouse:gh-01", "greenhouse:gh-05")
        self.assertIsNone(images.get_override("greenhouse:gh-01"))
        self.assertEqual(images.get_override("greenhouse:gh-05"), dest)

    def test_entity_slots(self):
        self.assertEqual(images.entity_slot(_Crop(7)), "crop:7")
        self.assertIsNone(images.entity_slot(_Crop(None)))
        self.assertEqual(images.entity_slot(_Greenhouse(" GH-01 ")), "greenhouse:gh-01")

    def test_profile_picture_upload_replace_remove(self):
        self.assertTrue(images.supports_profile_picture(_Worker))
        self.assertTrue(images.supports_profile_picture(_Farmer))
        self.assertFalse(images.supports_profile_picture(_Crop))
        self.assertEqual(images.entity_slot(_Worker(3)), "worker:3")
        self.assertEqual(images.entity_slot(_Farmer(3)), "farmer:3")     # same id, separate pictures
        self.assertIsNone(images.entity_slot(_Worker(None)))
        first = images.set_override("worker:3", self.src)
        other = Path(self._tmp.name) / "new.png"
        other.write_bytes(b"\x89PNGnew")
        second = images.set_override("worker:3", other)                  # replace
        self.assertEqual(images.get_override("worker:3"), second)
        self.assertFalse(first.exists())                                 # the old file is cleaned up
        self.assertIsNone(images.get_override("farmer:3"))
        self.assertTrue(images.clear_override("worker:3"))               # remove / delete record
        self.assertIsNone(images.get_override("worker:3"))

    def test_corrupt_manifest_is_ignored(self):
        images.USER_IMAGES_DIR.mkdir(parents=True)
        (images.USER_IMAGES_DIR / images.MANIFEST_NAME).write_text("{not json")
        self.assertIsNone(images.get_override("crop:1"))
        images.set_override("crop:1", self.src)      # and it recovers on the next save
        self.assertIsNotNone(images.get_override("crop:1"))

    def test_missing_file_falls_back(self):
        dest = images.set_override("crop:2", self.src)
        dest.unlink()
        self.assertIsNone(images.get_override("crop:2"))


if __name__ == "__main__":
    unittest.main()
