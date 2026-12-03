from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    with tempfile.TemporaryDirectory() as temporary:
        os.environ["APPDATA"] = temporary

        from filmstrip.app import FilmstripApp

        app = FilmstripApp()
        app.root.attributes("-alpha", 0.0)
        app.root.geometry("980x640+100+100")
        app.root.update()
        app._draw_landing()
        app.root.update()

        sort_items = app.canvas.find_withtag("btn:sort")
        if not sort_items:
            raise RuntimeError("sort label not found")
        sort_box = app.canvas.bbox(sort_items[0])
        if sort_box is None:
            raise RuntimeError("sort label has no bounding box")
        app.canvas.event_generate(
            "<Button-1>",
            x=(sort_box[0] + sort_box[2]) // 2,
            y=(sort_box[1] + sort_box[3]) // 2,
        )
        app.root.update()
        print("sort_after_click", app.sort_mode)

        interval_items = app.canvas.find_withtag("btn:interval")
        if not interval_items:
            raise RuntimeError("interval label not found")
        interval_box = app.canvas.bbox(interval_items[0])
        if interval_box is None:
            raise RuntimeError("interval label has no bounding box")
        app.canvas.event_generate(
            "<Button-1>",
            x=(interval_box[0] + interval_box[2]) // 2,
            y=(interval_box[1] + interval_box[3]) // 2,
        )
        app.root.update()
        print("interval_dialog_open", app.dialog is not None)

        if app.dialog is not None:
            app._close_interval_dialog()
            app.root.update()

        app.root.event_generate("<F6>")
        app.root.update()
        print("sort_after_f6", app.sort_mode)

        from PIL import Image

        sample_dir = Path(temporary) / "images"
        sample_dir.mkdir()
        for index in range(1, 4):
            Image.new("RGB", (32, 24), (120, 80, 40)).save(
                sample_dir / f"photo_{index}.jpg"
            )

        app.enter_fullscreen = lambda: None
        app.sort_mode = "name"
        app.load_paths([sample_dir])
        app.root.update()
        print("images_loaded", len(app.images), app.images[0].name)

        app.root.focus_force()
        app.canvas.focus_set()
        app.root.update()
        app.root.event_generate("<KeyPress>", keysym="a")
        app.root.update()
        if app.marks.get(app.images[app.index]) != "a":
            raise RuntimeError("letter key did not mark the current image")
        if not app.canvas.find_withtag("tagbadge"):
            raise RuntimeError("tag badge was not rendered")

        app._on_letter_key(SimpleNamespace(state=0, keysym="A"))
        if app.marks:
            raise RuntimeError("repeating the same letter did not clear the mark")
        app._on_letter_key(SimpleNamespace(state=0, keysym="a"))

        app.next_image()
        app.root.event_generate("<KeyPress>", keysym="C")
        app.root.update()
        app.next_image()
        app.root.event_generate("<KeyPress>", keysym="A")
        app.root.update()
        rename_result = app._finalize_marks()
        app.root.update()
        renamed_names = [new.name for _old, new in rename_result.renamed]
        print("tagged_renames", renamed_names)
        if renamed_names != ["a(1).jpg", "c(1).jpg", "a(2).jpg"]:
            raise RuntimeError(f"unexpected tagged names: {renamed_names}")

        print("images", len(app.images))
        print("fullscreen", app.fullscreen)
        app.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
