import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import station_photos as photos


class StationPhotoTests(unittest.TestCase):
    def test_each_location_has_a_thumbnail_and_a_larger_webp(self):
        styles = photos.thumbnail_styles()
        expected = {"cru", "cox", "pud2", "brn", "puc2", "dove", "tso", "crt", "cgs2", "tides"}
        self.assertEqual(set(photos.PHOTOS), expected)
        for code, (name, caption, _) in photos.PHOTOS.items():
            with self.subTest(station=code):
                self.assertTrue(caption)
                self.assertIn(f".st-key-sitephoto_{code} button", styles)
                for folder in (photos.PHOTO_DIR, photos.PHOTO_DIR / "thumbs"):
                    data = (folder / f"{name}.webp").read_bytes()
                    self.assertEqual(data[8:12], b"WEBP")
                    self.assertEqual(int.from_bytes(data[4:8], "little"), len(data) - 8)
                    # A camera file can carry coordinates even if the browser hides them.
                    offset = 12
                    while offset < len(data):
                        self.assertNotIn(data[offset : offset + 4], {b"EXIF", b"XMP "})
                        size = int.from_bytes(data[offset + 4 : offset + 8], "little")
                        offset += 8 + size + size % 2
                    self.assertEqual(offset, len(data))

    def test_absent_photos_leave_the_reading_available(self):
        with TemporaryDirectory() as directory, patch.object(photos, "PHOTO_DIR", Path(directory)):
            self.assertEqual(photos.thumbnail_styles(), "")
            with patch.object(photos.st, "button") as button:
                with photos.beside_photo("puc2"):
                    rendered = True
                self.assertTrue(rendered)
                button.assert_not_called()
