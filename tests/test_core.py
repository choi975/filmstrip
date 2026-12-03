from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

from filmstrip.core import (
    TRASH_DIR_NAME,
    TrashManager,
    collect_images,
    natural_key,
    rename_tagged_images,
    sort_images,
)


def make_image(path: Path, color=(120, 80, 40), exif_date: str | None = None) -> None:
    image = Image.new("RGB", (24, 16), color)
    if exif_date is None:
        image.save(path)
        return
    exif = Image.Exif()
    exif[36867] = exif_date
    image.save(path, exif=exif)


class CoreTests(unittest.TestCase):
    def test_natural_sort_orders_numbers(self) -> None:
        names = ["IMG_10.jpg", "IMG_2.jpg", "img_1.jpg"]
        self.assertEqual(
            sorted(names, key=natural_key),
            ["img_1.jpg", "IMG_2.jpg", "IMG_10.jpg"],
        )

    def test_collect_only_current_folder_and_supported_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            nested = root / "nested"
            trash = root / TRASH_DIR_NAME
            nested.mkdir()
            trash.mkdir()

            make_image(root / "b.png")
            make_image(root / "a.jpg")
            (root / "ignored.txt").write_text("not an image", encoding="utf-8")
            make_image(nested / "nested.jpg")
            make_image(trash / "deleted.jpg")

            found = collect_images([root])
            self.assertEqual({path.name for path in found}, {"a.jpg", "b.png"})

    def test_time_sort_uses_exif_capture_time(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            older = root / "z_older.jpg"
            newer = root / "a_newer.jpg"
            make_image(older, exif_date="2019:01:01 08:00:00")
            make_image(newer, exif_date="2024:06:01 08:00:00")
            now = time.time()
            os.utime(older, (now, now))
            os.utime(newer, (now - 100, now - 100))

            self.assertEqual(
                [path.name for path in sort_images([older, newer], "time_new")],
                ["a_newer.jpg", "z_older.jpg"],
            )
            self.assertEqual(
                [path.name for path in sort_images([older, newer], "time_old")],
                ["z_older.jpg", "a_newer.jpg"],
            )

    def test_trash_move_restore_and_commit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            photo = root / "photo.jpg"
            make_image(photo)
            manifest = root / "appdata" / "pending.json"
            recycled: list[Path] = []

            def fake_trash(path: Path) -> None:
                recycled.append(path)
                path.unlink()

            manager = TrashManager(manifest, fake_trash)
            record = manager.move(photo, 0)
            self.assertFalse(photo.exists())
            self.assertTrue(Path(record.trashed).exists())
            self.assertTrue(manifest.exists())

            restored = manager.restore(record)
            self.assertEqual(restored, photo)
            self.assertTrue(photo.exists())
            self.assertFalse(manifest.exists())

            record = manager.move(photo, 0)
            failures = manager.commit_all()
            self.assertEqual(failures, [])
            self.assertFalse(Path(record.trashed).exists())
            self.assertFalse(photo.exists())
            self.assertEqual(recycled, [photo])
            self.assertFalse((root / TRASH_DIR_NAME).exists())

    def test_rename_tagged_images_continues_existing_numbering(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            make_image(root / "a(1).jpg")
            make_image(root / "A(2).png")
            first = root / "IMG_0003.jpg"
            second = root / "IMG_0001.png"
            third = root / "IMG_0002.webp"
            make_image(first)
            make_image(second)
            make_image(third)

            result = rename_tagged_images(
                [
                    (first, "A"),
                    (second, "c"),
                    (third, "a"),
                ]
            )

            self.assertEqual(result.failures, [])
            self.assertEqual(
                [(old.name, new.name) for old, new in result.renamed],
                [
                    ("IMG_0003.jpg", "a(3).jpg"),
                    ("IMG_0001.png", "c(1).png"),
                    ("IMG_0002.webp", "a(4).webp"),
                ],
            )
            self.assertTrue((root / "a(1).jpg").exists())
            self.assertTrue((root / "A(2).png").exists())
            self.assertFalse(first.exists())
            self.assertTrue((root / "a(3).jpg").exists())
            self.assertTrue((root / "c(1).png").exists())
            self.assertTrue((root / "a(4).webp").exists())

    def test_recover_pending_commits_leftovers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            photo = root / "leftover.jpg"
            make_image(photo)
            manifest = root / "appdata" / "pending.json"
            recycled: list[Path] = []

            def fake_trash(path: Path) -> None:
                recycled.append(path)
                path.unlink()

            manager = TrashManager(manifest, fake_trash)
            manager.move(photo, 0)

            recovering = TrashManager(manifest, fake_trash)
            failures = recovering.recover_pending()
            self.assertEqual(failures, [])
            self.assertEqual(recycled, [photo])
            self.assertFalse(manifest.exists())


if __name__ == "__main__":
    unittest.main()
