from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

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

        sample_dir = Path(__file__).resolve().parent.parent / ".test-images"
        if sample_dir.is_dir():
            app.enter_fullscreen = lambda: None
            app.sort_mode = "name"
            app.load_paths([sample_dir])
            app.root.update()
            print("images_loaded", len(app.images), app.images[0].name)
            app.cycle_sort()
            app.root.update()
            print("time_sort_first", app.sort_mode, app.images[0].name)

        print("images", len(app.images))
        print("fullscreen", app.fullscreen)
        app.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
