from __future__ import annotations

import contextlib
import json
import os
import sys
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox

from PIL import Image, ImageOps, ImageTk
from tkinterdnd2 import DND_FILES, TkinterDnD

from . import __version__
from .core import (
    RenameResult,
    SORT_LABELS,
    SORT_MODES,
    TrashManager,
    TrashRecord,
    clamp_interval,
    collect_images,
    rename_tagged_images,
    sort_images,
)
from .win32 import (
    center_window,
    disable_ime,
    set_app_user_model_id,
    set_dark_titlebar,
    set_dpi_awareness,
)

APP_NAME = "Filmstrip"
APP_ID = "choi975.filmstrip"

BG = "#09090b"
SURFACE = "#101012"
SURFACE_RAISED = "#17171a"
BORDER = "#2b2b2f"
TEXT = "#f2f1ed"
MUTED = "#9b9a96"
FAINT = "#5f5e5a"
ACCENT = "#e8b05c"
ACCENT_DARK = "#1a1610"
DANGER = "#e36c6c"
BG_RGB = (9, 9, 11)

BAR_HEIGHT = 58

WELCOME_TITLE = "FILMSTRIP"
WELCOME_SUBTITLE = "把图片或文件夹拖进来，马上开始看"


class ConfigStore:
    def __init__(self) -> None:
        self.path = _app_data_dir() / "config.json"
        self.data = {
            "interval": 3.0,
            "sort_mode": "name",
            "last_dir": "",
        }
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict):
            return

        with contextlib.suppress(TypeError, ValueError):
            self.data["interval"] = clamp_interval(float(payload.get("interval", 3.0)))
        if payload.get("sort_mode") in SORT_MODES:
            self.data["sort_mode"] = payload["sort_mode"]
        if isinstance(payload.get("last_dir"), str):
            self.data["last_dir"] = payload["last_dir"]

    def save(self) -> None:
        with contextlib.suppress(OSError):
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(self.path)


def _app_data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / APP_NAME
    return Path.home() / ".filmstrip"


def _resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def _ellipsize(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)] + "…"


class FilmstripApp:
    def __init__(self) -> None:
        self.config = ConfigStore()
        self.trash = TrashManager(_app_data_dir() / "pending_deletes.json")
        self.startup_trash_failures = self.trash.recover_pending()

        self.root = TkinterDnD.Tk()
        self.root.report_callback_exception = self._log_exception
        self.root.title(APP_NAME)
        self.root.configure(bg=BG)
        self.root.minsize(760, 500)
        center_window(self.root, 980, 640)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        icon_path = _resource_path("assets/filmstrip.ico")
        if icon_path.exists():
            with contextlib.suppress(tk.TclError):
                self.root.iconbitmap(default=str(icon_path))

        set_dark_titlebar(self.root)
        self._create_fonts()
        self._create_canvas()

        self.images: list[Path] = []
        self.index = 0
        self.current_path: Path | None = None
        self.current_photo: ImageTk.PhotoImage | None = None
        self.image_item: int | None = None
        self.pil_cache: dict[tuple[Path, tuple[int, int]], Image.Image] = {}
        self.cache_size: tuple[int, int] | None = None
        self.marks: dict[Path, str] = {}

        self.interval = clamp_interval(self.config.data["interval"])
        self.sort_mode = str(self.config.data["sort_mode"])
        self.paused = False
        self.fullscreen = False
        self.landing_kind: str | None = "welcome"

        self.undo_stack: list[TrashRecord] = []
        self.undo_marks: list[str | None] = []
        self.timer_id: str | None = None
        self.hide_job: str | None = None
        self.resize_job: str | None = None
        self.toast_job: str | None = None
        self.toast_token = 0
        self.chrome_visible = False
        self.dialog: tk.Toplevel | None = None
        self.dialog_open = False
        self.drop_zone_rect: int | None = None
        self.drop_zone_ids: list[int] = []
        self.last_size = (0, 0)
        self.closing = False
        self.hover_defaults: dict[str, str] = {}

        self._bind_events()
        self.root.after(30, self._initial_draw)
        self.root.after(160, self._load_command_line_paths)
        if self.startup_trash_failures:
            self.root.after(
                1200,
                lambda: self.toast(
                    f"上次有 {len(self.startup_trash_failures)} 个文件未能送入回收站"
                ),
            )

    def run(self) -> int:
        self.root.mainloop()
        return 0

    def _create_fonts(self) -> None:
        self.font_title = tkfont.Font(
            root=self.root,
            family="Segoe UI",
            size=30,
            weight="bold",
        )
        self.font_subtitle = tkfont.Font(
            root=self.root,
            family="Microsoft YaHei UI",
            size=12,
        )
        self.font_body = tkfont.Font(
            root=self.root,
            family="Microsoft YaHei UI",
            size=11,
        )
        self.font_small = tkfont.Font(
            root=self.root,
            family="Microsoft YaHei UI",
            size=10,
        )
        self.font_small_bold = tkfont.Font(
            root=self.root,
            family="Microsoft YaHei UI",
            size=10,
            weight="bold",
        )
        self.font_drop = tkfont.Font(
            root=self.root,
            family="Microsoft YaHei UI",
            size=13,
        )
        self.font_icon = tkfont.Font(
            root=self.root,
            family="Microsoft YaHei UI",
            size=10,
        )

    def _create_canvas(self) -> None:
        self.canvas = tk.Canvas(
            self.root,
            bg=BG,
            highlightthickness=0,
            bd=0,
            cursor="",
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.focus_set()

    def _bind_events(self) -> None:
        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-1>", lambda _event: self.canvas.focus_set())

        self.canvas.drop_target_register(DND_FILES)
        self.canvas.dnd_bind("<<Drop>>", self._on_drop)
        self.canvas.dnd_bind("<<DropEnter>>", self._on_drop_enter)
        self.canvas.dnd_bind("<<DropLeave>>", self._on_drop_leave)

        self.root.bind("<Left>", self._on_left_key)
        self.root.bind("<Right>", lambda _event: self._guard(self.next_image))
        self.root.bind("<Control-Left>", lambda _event: self._guard(self.undo_delete))
        self.root.bind("<Delete>", lambda _event: self._guard(self.delete_current))
        self.root.bind("<KeyPress>", self._on_letter_key, add="+")
        self.root.bind("<space>", lambda _event: self._guard(self.toggle_pause))
        self.root.bind("<F11>", lambda _event: self._guard(self.toggle_fullscreen))
        self.root.bind("<F2>", lambda _event: self._guard(self.open_interval_dialog))
        self.root.bind("<F6>", lambda _event: self._guard(self.cycle_sort))
        self.root.bind("<Escape>", self._on_escape)
        self.root.bind(
            "<Up>",
            lambda _event: self._guard(lambda: self.adjust_interval(0.5)),
        )
        self.root.bind(
            "<Down>",
            lambda _event: self._guard(lambda: self.adjust_interval(-0.5)),
        )
        self.root.bind(
            "<bracketleft>",
            lambda _event: self._guard(lambda: self.adjust_interval(-0.5)),
        )
        self.root.bind(
            "<bracketright>",
            lambda _event: self._guard(lambda: self.adjust_interval(0.5)),
        )

        click_actions = {
            "btn:prev": self.previous_image,
            "btn:pause": self.toggle_pause,
            "btn:next": self.next_image,
            "btn:delete": self.delete_current,
            "btn:undo": self.undo_delete,
            "btn:interval": self.open_interval_dialog,
            "btn:sort": self.cycle_sort,
            "btn:folder": self.choose_folder,
            "btn:files": self.choose_files,
            "btn:drop": self.choose_folder,
            "btn:undo-empty": self.undo_delete,
        }
        for tag, action in click_actions.items():
            self.canvas.tag_bind(
                tag,
                "<Button-1>",
                lambda _event, callback=action: callback(),
            )
            self.canvas.tag_bind(
                tag,
                "<Enter>",
                lambda _event, current=tag: self._on_button_enter(current),
            )
            self.canvas.tag_bind(
                tag,
                "<Leave>",
                lambda _event, current=tag: self._on_button_leave(current),
            )

    def _guard(self, action) -> None:
        if self.dialog_open or self.closing:
            return
        action()

    def _on_left_key(self, event: tk.Event) -> None:
        if event.state & 0x0004:
            return
        self._guard(self.previous_image)

    def _on_letter_key(self, event: tk.Event) -> None:
        if self.dialog_open or self.closing or not self.images:
            return
        if event.state & 0x0004:
            return

        letter = event.keysym.casefold()
        if len(letter) != 1 or not "a" <= letter <= "z":
            return

        path = self.images[self.index]
        if self.marks.get(path) == letter:
            self.marks.pop(path, None)
            self.toast(f"已取消 {letter.upper()} 标记")
        else:
            self.marks[path] = letter
            count = sum(1 for value in self.marks.values() if value == letter)
            self.toast(f"{letter.upper()} 标记 · 当前共 {count} 张")
        self._render_tag_badge()

    def _on_escape(self, _event: tk.Event) -> None:
        if self.dialog_open or self.closing:
            return
        if self.fullscreen:
            self.exit_fullscreen()
        else:
            self.close()

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self.dialog_open or not self.images:
            return
        if event.delta > 0:
            self.previous_image()
        else:
            self.next_image()

    def _on_button_enter(self, tag: str) -> None:
        if self.canvas.cget("cursor") == "none":
            return
        self.canvas.config(cursor="hand2")
        if tag in self.hover_defaults:
            self.canvas.itemconfigure(tag, fill=ACCENT)

    def _on_button_leave(self, tag: str) -> None:
        self.canvas.config(cursor="")
        if tag in self.hover_defaults:
            self.canvas.itemconfigure(tag, fill=self.hover_defaults[tag])

    def _initial_draw(self) -> None:
        self.root.update_idletasks()
        self._draw_landing()

    def _load_command_line_paths(self) -> None:
        paths = [Path(argument) for argument in sys.argv[1:] if argument]
        if paths:
            self.load_paths(paths)

    def _width(self) -> int:
        return max(1, self.canvas.winfo_width())

    def _height(self) -> int:
        return max(1, self.canvas.winfo_height())

    def _rounded_rect(self, x1, y1, x2, y2, radius, **kwargs):
        points = [
            x1 + radius,
            y1,
            x2 - radius,
            y1,
            x2,
            y1,
            x2,
            y1 + radius,
            x2,
            y2 - radius,
            x2,
            y2,
            x2 - radius,
            y2,
            x1 + radius,
            y2,
            x1,
            y2,
            x1,
            y2 - radius,
            x1,
            y1 + radius,
            x1,
            y1,
        ]
        return self.canvas.create_polygon(
            points,
            smooth=True,
            splinesteps=24,
            **kwargs,
        )

    def _draw_landing(self) -> None:
        self._cancel_auto()
        self.chrome_visible = False
        self.canvas.delete("all")
        self.image_item = None
        self.current_photo = None
        self.current_path = None
        self.drop_zone_rect = None
        self.drop_zone_ids = []
        self.canvas.config(cursor="")
        self.root.title(APP_NAME)

        width = self._width()
        height = self._height()
        self.canvas.create_rectangle(
            0,
            0,
            width,
            height,
            fill=BG,
            outline="",
            tags=("landing",),
        )

        block_height = 430
        top = max(18, (height - block_height) // 2 - 20)
        center_x = width / 2

        self._draw_mark(center_x, top + 58)

        title = WELCOME_TITLE if self.landing_kind != "empty" else "NO PICTURES"
        subtitle = (
            WELCOME_SUBTITLE
            if self.landing_kind != "empty"
            else "按 Ctrl+← 恢复刚才删除的图片"
        )
        self.canvas.create_text(
            center_x,
            top + 126,
            text=title,
            fill=TEXT,
            font=self.font_title,
            anchor="center",
            tags=("landing",),
        )
        self.canvas.create_text(
            center_x,
            top + 160,
            text=subtitle,
            fill=MUTED,
            font=self.font_subtitle,
            anchor="center",
            tags=("landing",),
        )

        zone_width = min(600, width - 120)
        zone_x1 = center_x - zone_width / 2
        zone_x2 = center_x + zone_width / 2
        zone_y1 = top + 194
        zone_y2 = zone_y1 + 134

        self.drop_zone_rect = self.canvas.create_rectangle(
            zone_x1,
            zone_y1,
            zone_x2,
            zone_y2,
            fill=SURFACE,
            outline=BORDER,
            width=1,
            dash=(5, 5),
            tags=("landing", "btn:drop"),
        )
        self.drop_zone_ids.append(self.drop_zone_rect)

        drop_title = (
            "把图片或文件夹拖到这里"
            if self.landing_kind != "empty"
            else "把新的图片或文件夹拖到这里"
        )
        self.drop_zone_ids.append(
            self.canvas.create_text(
                center_x,
                zone_y1 + 34,
                text=drop_title,
                fill=TEXT,
                font=self.font_drop,
                tags=("landing", "btn:drop"),
            )
        )
        self.drop_zone_ids.append(
            self.canvas.create_text(
                center_x,
                zone_y1 + 62,
                text="仅读取文件夹当前层",
                fill=MUTED,
                font=self.font_small,
                tags=("landing", "btn:drop"),
            )
        )

        button_height = 34
        button_y = zone_y1 + 88
        if self.landing_kind == "empty" and self.undo_stack:
            self._draw_button(
                center_x - 210,
                button_y,
                132,
                button_height,
                "撤销删除",
                "btn:undo-empty",
                primary=True,
            )
            self._draw_button(
                center_x - 66,
                button_y,
                132,
                button_height,
                "选择文件夹",
                "btn:folder",
            )
            self._draw_button(
                center_x + 78,
                button_y,
                132,
                button_height,
                "选择图片",
                "btn:files",
            )
        else:
            self._draw_button(
                center_x - 142,
                button_y,
                132,
                button_height,
                "选择文件夹",
                "btn:folder",
                primary=True,
            )
            self._draw_button(
                center_x + 10,
                button_y,
                132,
                button_height,
                "选择图片",
                "btn:files",
            )

        settings_y = zone_y2 + 30
        interval_text = f"自动切换 {self.interval:.1f}s"
        sort_text = f"排序 {SORT_LABELS[self.sort_mode]}"
        interval_width = self.font_small.measure(interval_text)
        sort_width = self.font_small.measure(sort_text)
        gap = 26
        group_width = interval_width + gap + sort_width
        settings_x = center_x - group_width / 2
        self.canvas.create_text(
            settings_x,
            settings_y,
            text=interval_text,
            fill=MUTED,
            font=self.font_small,
            anchor="w",
            tags=("landing", "btn:interval"),
        )
        self.canvas.create_text(
            settings_x + interval_width + gap,
            settings_y,
            text=sort_text,
            fill=MUTED,
            font=self.font_small,
            anchor="w",
            tags=("landing", "btn:sort"),
        )
        self.canvas.create_text(
            center_x,
            height - 58,
            text="← → 切换   A–Z 标记   Delete 删除   Ctrl+← 撤销删除",
            fill=FAINT,
            font=self.font_small,
            anchor="center",
            tags=("landing",),
        )
        exit_hint = "Esc 关闭" if self.landing_kind == "welcome" and not self.fullscreen else "Esc 退出全屏"
        self.canvas.create_text(
            center_x,
            height - 34,
            text=f"F2 调间隔   F6 排序   {exit_hint}",
            fill=FAINT,
            font=self.font_small,
            anchor="center",
            tags=("landing",),
        )
        self.canvas.create_text(
            width - 24,
            height - 24,
            text=f"v{__version__}",
            fill=FAINT,
            font=self.font_small,
            anchor="e",
            tags=("landing",),
        )
        self.hover_defaults.clear()

    def _draw_mark(self, center_x: float, center_y: float) -> None:
        left = center_x - 58
        top = center_y - 40
        right = center_x + 58
        bottom = center_y + 40
        self._rounded_rect(
            left,
            top,
            right,
            bottom,
            12,
            fill="#151517",
            outline=BORDER,
            width=2,
            tags=("landing",),
        )

        for index in range(6):
            hole_x = left + 16 + index * 16
            for hole_y in (top + 8, bottom - 12):
                self._rounded_rect(
                    hole_x,
                    hole_y,
                    hole_x + 8,
                    hole_y + 4,
                    1,
                    fill=ACCENT,
                    outline="",
                    tags=("landing",),
                )

        inner_left = left + 12
        inner_right = right - 12
        inner_top = top + 17
        inner_bottom = bottom - 17
        self.canvas.create_rectangle(
            inner_left,
            inner_top,
            inner_right,
            inner_bottom,
            fill=BG,
            outline=BORDER,
            tags=("landing",),
        )
        self.canvas.create_oval(
            center_x + 22,
            inner_top + 13,
            center_x + 36,
            inner_top + 27,
            fill=ACCENT,
            outline="",
            tags=("landing",),
        )
        self.canvas.create_polygon(
            inner_left + 8,
            inner_bottom - 4,
            center_x - 8,
            inner_top + 24,
            center_x + 13,
            inner_bottom - 16,
            center_x + 30,
            inner_top + 31,
            inner_right - 8,
            inner_bottom - 4,
            fill="#35332d",
            outline="",
            tags=("landing",),
        )

    def _draw_button(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        label: str,
        tag: str,
        primary: bool = False,
    ) -> None:
        fill = ACCENT if primary else SURFACE_RAISED
        outline = ACCENT if primary else BORDER
        text_color = ACCENT_DARK if primary else TEXT
        self._rounded_rect(
            x,
            y,
            x + width,
            y + height,
            9,
            fill=fill,
            outline=outline,
            width=1,
            tags=("landing", tag),
        )
        self.canvas.create_text(
            x + width / 2,
            y + height / 2,
            text=label,
            fill=text_color,
            font=self.font_small_bold,
            tags=("landing", tag),
        )

    def _render_tag_badge(self) -> None:
        self.canvas.delete("tagbadge")
        if self.current_path is None:
            return
        letter = self.marks.get(self.current_path)
        if letter is None:
            return

        count = sum(1 for value in self.marks.values() if value == letter)
        text = f"{letter.upper()}  ·  {count} 张"
        width = self.font_small_bold.measure(text) + 26
        left = 24
        top = 24
        height = 32
        self._rounded_rect(
            left,
            top,
            left + width,
            top + height,
            9,
            fill=SURFACE_RAISED,
            outline=ACCENT,
            width=1,
            tags=("tagbadge",),
        )
        self.canvas.create_text(
            left + width / 2,
            top + height / 2,
            text=text,
            fill=ACCENT,
            font=self.font_small_bold,
            tags=("tagbadge",),
        )
        self.canvas.tag_raise("tagbadge")

    def _finalize_marks(self) -> RenameResult | None:
        tagged = [
            (path, self.marks[path])
            for path in self.images
            if path in self.marks
        ]
        if not tagged:
            return None

        result = rename_tagged_images(tagged)
        renamed = dict(result.renamed)
        for old_path, _new_path in result.renamed:
            self.marks.pop(old_path, None)

        if renamed:
            self.images = [renamed.get(path, path) for path in self.images]
            if self.current_path is not None:
                self.current_path = renamed.get(
                    self.current_path,
                    self.current_path,
                )
            self.pil_cache.clear()

        self._render_tag_badge()
        return result

    @staticmethod
    def _rename_message(result: RenameResult | None) -> str:
        if result is None:
            return ""

        parts: list[str] = []
        if result.renamed:
            names = "、".join(new.name for _old, new in result.renamed[:3])
            if len(result.renamed) > 3:
                names += f" 等 {len(result.renamed)} 张"
            parts.append(f"已改名 {len(result.renamed)} 张：{names}")
        if result.failures:
            parts.append(f"{len(result.failures)} 张改名失败")
        return "；".join(parts)

    def _render_chrome(self) -> None:
        self.canvas.delete("chrome")
        self.hover_defaults = {}
        if not self.images:
            return

        width = self._width()
        height = self._height()
        bar_top = height - BAR_HEIGHT
        center_y = bar_top + BAR_HEIGHT / 2 + 1

        self.canvas.create_rectangle(
            0,
            bar_top,
            width,
            height,
            fill=SURFACE,
            outline="",
            tags=("chrome",),
        )
        self.canvas.create_line(
            0,
            bar_top,
            width,
            bar_top,
            fill=BORDER,
            tags=("chrome",),
        )

        progress = width * (self.index + 1) / max(1, len(self.images))
        self.canvas.create_rectangle(
            0,
            bar_top,
            max(1, progress),
            bar_top + 2,
            fill=ACCENT,
            outline="",
            tags=("chrome",),
        )

        index_text = f"{self.index + 1} / {len(self.images)}"
        self.canvas.create_text(
            28,
            center_y,
            text=index_text,
            fill=ACCENT,
            font=self.font_small_bold,
            anchor="w",
            tags=("chrome",),
        )

        if width >= 900 and self.current_path:
            name_limit = max(16, int((width - 620) / 7))
            name = _ellipsize(self.current_path.name, name_limit)
            self.canvas.create_text(
                28 + self.font_small_bold.measure(index_text) + 14,
                center_y,
                text=name,
                fill=MUTED,
                font=self.font_small,
                anchor="w",
                tags=("chrome",),
            )

        undo_color = TEXT if self.undo_stack else FAINT
        controls = [
            ("上一张", "btn:prev", MUTED),
            ("暂停" if not self.paused else "继续", "btn:pause", MUTED),
            ("下一张", "btn:next", MUTED),
            ("删除", "btn:delete", MUTED),
            ("撤销", "btn:undo", undo_color),
            (f"{self.interval:.1f}s", "btn:interval", ACCENT),
            (f"排序 {SORT_LABELS[self.sort_mode]}", "btn:sort", MUTED),
        ]

        x = width - 28
        for label, tag, color in controls:
            item = self.canvas.create_text(
                x,
                center_y,
                text=label,
                fill=color,
                font=self.font_small,
                anchor="e",
                tags=("chrome", tag),
            )
            self.canvas.tag_raise(item)
            self.hover_defaults[tag] = color
            x -= self.font_small.measure(label) + 18

        if not self.chrome_visible:
            self.canvas.itemconfigure("chrome", state="hidden")

    def _display_current(self) -> None:
        if not self.images:
            self.show_empty()
            return

        self.landing_kind = None
        self.index = min(max(0, self.index), len(self.images) - 1)
        path = self.images[self.index]
        self.current_path = path
        self.root.title(f"{path.name} · {APP_NAME}")

        size = (self._width(), self._height())
        if self.cache_size != size:
            self.pil_cache.clear()
            self.cache_size = size

        try:
            image = self._load_pil(path, size)
            photo = ImageTk.PhotoImage(image)
        except (OSError, ValueError, Image.DecompressionBombError, tk.TclError) as exc:
            self.current_photo = None
            self._draw_image_error(path, exc)
            self._render_chrome()
            self._render_tag_badge()
            self.show_chrome()
            self._reset_auto()
            return

        self.current_photo = photo
        self.canvas.delete("landing")
        self.drop_zone_rect = None
        self.landing_kind = None
        if self.image_item is not None and self.canvas.type(self.image_item):
            self.canvas.itemconfigure(self.image_item, image=photo)
            self.canvas.coords(self.image_item, size[0] / 2, size[1] / 2)
        else:
            self.image_item = self.canvas.create_image(
                size[0] / 2,
                size[1] / 2,
                image=photo,
                anchor="center",
                tags=("image",),
            )
        self.canvas.tag_lower(self.image_item)
        self._render_chrome()
        self._render_tag_badge()
        self.show_chrome()
        self._reset_auto()
        self.root.after(120, self._preload_next)

    def _draw_image_error(self, path: Path, error: Exception) -> None:
        self.canvas.delete("image")
        self.canvas.delete("landing")
        self.drop_zone_rect = None
        self.image_item = None
        width = self._width()
        height = self._height()
        center_x = width / 2
        center_y = height / 2 - 28
        self.canvas.create_text(
            center_x,
            center_y,
            text="无法打开这张图片",
            fill=TEXT,
            font=self.font_subtitle,
            tags=("landing",),
        )
        self.canvas.create_text(
            center_x,
            center_y + 37,
            text=path.name,
            fill=MUTED,
            font=self.font_small,
            tags=("landing",),
        )
        self.canvas.create_text(
            center_x,
            center_y + 68,
            text="按 → 继续，或按 Delete 删除文件",
            fill=FAINT,
            font=self.font_small,
            tags=("landing",),
        )
        with contextlib.suppress(OSError):
            log_path = _app_data_dir() / "filmstrip.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(
                f"{path}\n{type(error).__name__}: {error}\n",
                encoding="utf-8",
            )

    def _load_pil(self, path: Path, size: tuple[int, int]) -> Image.Image:
        key = (path, size)
        cached = self.pil_cache.get(key)
        if cached is not None:
            return cached

        with Image.open(path) as source:
            if source.format == "JPEG":
                source.draft(
                    "RGB",
                    (max(1, size[0] * 2), max(1, size[1] * 2)),
                )
            image = ImageOps.exif_transpose(source)
            image.load()
            if image.mode in ("RGBA", "LA") or "transparency" in image.info:
                rgba = image.convert("RGBA")
                flattened = Image.new("RGB", rgba.size, BG_RGB)
                flattened.paste(rgba, mask=rgba.getchannel("A"))
                image = flattened
            else:
                image = image.convert("RGB")
            image.thumbnail(size, Image.Resampling.LANCZOS, reducing_gap=3.0)
            scale = min(size[0] / image.width, size[1] / image.height)
            if scale > 1.01:
                image = image.resize(
                    (
                        max(1, round(image.width * scale)),
                        max(1, round(image.height * scale)),
                    ),
                    Image.Resampling.LANCZOS,
                )

        self.pil_cache[key] = image
        if len(self.pil_cache) > 8:
            first_key = next(iter(self.pil_cache))
            self.pil_cache.pop(first_key, None)
        return image

    def _preload_next(self) -> None:
        if len(self.images) < 2 or self.landing_kind is not None:
            return
        next_path = self.images[(self.index + 1) % len(self.images)]
        with contextlib.suppress(OSError, ValueError, Image.DecompressionBombError):
            self._load_pil(next_path, (self._width(), self._height()))

    def _reset_auto(self) -> None:
        self._cancel_auto()
        if (
            self.landing_kind is not None
            or not self.images
            or self.paused
            or self.dialog_open
        ):
            return
        self.timer_id = self.root.after(
            max(100, int(self.interval * 1000)),
            self._auto_next,
        )

    def _cancel_auto(self) -> None:
        if self.timer_id is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self.timer_id)
            self.timer_id = None

    def _auto_next(self) -> None:
        self.timer_id = None
        if (
            self.paused
            or self.dialog_open
            or self.landing_kind is not None
            or not self.images
        ):
            return
        self.next_image()

    def next_image(self) -> None:
        if not self.images or self.dialog_open:
            return
        self.index = (self.index + 1) % len(self.images)
        self._display_current()

    def previous_image(self) -> None:
        if not self.images or self.dialog_open:
            return
        self.index = (self.index - 1) % len(self.images)
        self._display_current()

    def toggle_pause(self) -> None:
        if not self.images or self.dialog_open:
            return
        self.paused = not self.paused
        self._render_chrome()
        self.show_chrome()
        self._reset_auto()
        self.toast("已暂停自动切换" if self.paused else "继续自动切换")

    def adjust_interval(self, delta: float) -> None:
        if self.dialog_open:
            return
        self.interval = clamp_interval(self.interval + delta)
        self.config.data["interval"] = self.interval
        self.config.save()
        if self.images:
            self._render_chrome()
            self.show_chrome()
            self._reset_auto()
        else:
            self._draw_landing()
        self.toast(f"自动切换 {self.interval:.1f} 秒")

    def cycle_sort(self) -> None:
        if self.dialog_open:
            return
        current_index = SORT_MODES.index(self.sort_mode)
        self.sort_mode = SORT_MODES[(current_index + 1) % len(SORT_MODES)]
        self.config.data["sort_mode"] = self.sort_mode
        self.config.save()

        if self.images:
            current_path = self.images[self.index]
            self.images = sort_images(self.images, self.sort_mode)
            if current_path in self.images:
                self.index = self.images.index(current_path)
            else:
                self.index = min(self.index, len(self.images) - 1)
            self.pil_cache.clear()
            self._display_current()
        else:
            self._draw_landing()
        self.toast(f"排序：{SORT_LABELS[self.sort_mode]}")

    def delete_current(self) -> None:
        if not self.images or self.dialog_open:
            return
        self._cancel_auto()
        path = self.images[self.index]
        name = path.name

        if not path.exists():
            self.marks.pop(path, None)
            del self.images[self.index]
            self.index = max(0, min(self.index, len(self.images) - 1))
            self.pil_cache.clear()
            if self.images:
                self._display_current()
            else:
                self.show_empty()
            self.toast("文件已不存在，已从列表移除")
            return

        try:
            record = self.trash.move(path, self.index)
        except OSError as exc:
            self.toast(f"删除失败：{exc}")
            self._reset_auto()
            return

        tag = self.marks.pop(path, None)
        self.undo_stack.append(record)
        self.undo_marks.append(tag)
        del self.images[self.index]
        self.index = max(0, min(self.index, len(self.images) - 1))
        self.pil_cache.clear()

        if self.images:
            self._display_current()
        else:
            self.show_empty()
        self.toast(f"已删除 {name} · Ctrl+← 撤销")

    def undo_delete(self) -> None:
        if self.dialog_open:
            return
        if not self.undo_stack:
            self.toast("没有可撤销的删除")
            return

        record = self.undo_stack[-1]
        try:
            restored = self.trash.restore(record)
        except FileNotFoundError:
            self.undo_stack.pop()
            if self.undo_marks:
                self.undo_marks.pop()
            self.trash.forget(record)
            self.toast("撤销失败：临时文件已不存在")
            return
        except OSError as exc:
            self.toast(f"撤销失败：{exc}")
            return

        tag = self.undo_marks.pop() if self.undo_marks else None
        self.undo_stack.pop()
        if tag is not None:
            self.marks[restored] = tag
        self.images.append(restored)
        self.images = sort_images(self.images, self.sort_mode)
        self.index = self.images.index(restored)
        self.pil_cache.clear()
        self._display_current()
        self.toast(f"已恢复 {restored.name}")

    def open_interval_dialog(self) -> None:
        if self.dialog_open or self.closing:
            return
        self.dialog_open = True
        self._cancel_auto()
        self._show_chrome_without_timer()

        dialog = tk.Toplevel(self.root)
        self.dialog = dialog
        dialog.title("切换间隔")
        dialog.configure(bg=SURFACE)
        dialog.resizable(False, False)
        dialog.transient(self.root)
        dialog.grab_set()
        with contextlib.suppress(tk.TclError):
            dialog.attributes("-topmost", True)

        width = 380
        height = 284
        dialog.update_idletasks()
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - height) // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        set_dark_titlebar(dialog)

        tk.Label(
            dialog,
            text="自动切换间隔",
            bg=SURFACE,
            fg=TEXT,
            font=self.font_subtitle,
        ).pack(pady=(26, 4))
        tk.Label(
            dialog,
            text="单位为秒，可输入 0.5 到 60",
            bg=SURFACE,
            fg=MUTED,
            font=self.font_small,
        ).pack()

        entry = tk.Entry(
            dialog,
            width=8,
            font=self.font_subtitle,
            justify="center",
            bg=BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
        )
        entry.insert(0, f"{self.interval:.1f}")
        entry.pack(pady=(14, 8), ipady=6)

        presets = tk.Frame(dialog, bg=SURFACE)
        presets.pack(pady=(2, 8))
        for seconds in (1, 3, 5, 10):
            label = tk.Label(
                presets,
                text=f"{seconds}s",
                bg=SURFACE_RAISED,
                fg=MUTED,
                font=self.font_small,
                padx=10,
                pady=5,
                cursor="hand2",
            )
            label.pack(side="left", padx=3)
            label.bind(
                "<Button-1>",
                lambda _event, value=seconds: self._set_interval_entry(entry, value),
            )

        error_label = tk.Label(
            dialog,
            text="",
            bg=SURFACE,
            fg=DANGER,
            font=self.font_small,
        )
        error_label.pack()

        actions = tk.Frame(dialog, bg=SURFACE)
        actions.pack(pady=(10, 0))

        cancel = tk.Label(
            actions,
            text="取消",
            bg=SURFACE_RAISED,
            fg=TEXT,
            font=self.font_small_bold,
            padx=20,
            pady=7,
            cursor="hand2",
        )
        cancel.pack(side="left", padx=5)
        cancel.bind("<Button-1>", lambda _event: self._close_interval_dialog())

        confirm = tk.Label(
            actions,
            text="确定",
            bg=ACCENT,
            fg=ACCENT_DARK,
            font=self.font_small_bold,
            padx=20,
            pady=7,
            cursor="hand2",
        )
        confirm.pack(side="left", padx=5)

        def apply_interval() -> None:
            raw = entry.get().strip()
            try:
                value = float(raw)
            except ValueError:
                error_label.config(text="请输入数字")
                return
            if not 0.5 <= value <= 60:
                error_label.config(text="请输入 0.5 到 60 之间的数字")
                return

            self.interval = clamp_interval(value)
            self.config.data["interval"] = self.interval
            self.config.save()
            self._close_interval_dialog()
            self.toast(f"自动切换 {self.interval:.1f} 秒")

        confirm.bind("<Button-1>", lambda _event: apply_interval())
        dialog.bind("<Return>", lambda _event: apply_interval())
        dialog.bind("<Escape>", lambda _event: self._close_interval_dialog())
        dialog.protocol("WM_DELETE_WINDOW", self._close_interval_dialog)
        entry.focus_set()
        entry.selection_range(0, "end")

    @staticmethod
    def _set_interval_entry(entry: tk.Entry, seconds: int) -> None:
        entry.delete(0, "end")
        entry.insert(0, str(seconds))
        entry.focus_set()

    def _close_interval_dialog(self) -> None:
        if self.dialog is None:
            self.dialog_open = False
            return
        with contextlib.suppress(tk.TclError):
            self.dialog.grab_release()
        with contextlib.suppress(tk.TclError):
            self.dialog.destroy()
        self.dialog = None
        self.dialog_open = False
        if self.closing:
            return
        if self.images:
            self._render_chrome()
            self.show_chrome()
            self._reset_auto()
        else:
            self._draw_landing()

    def choose_files(self) -> None:
        if self.dialog_open or self.closing:
            return
        initial_dir = self._initial_dir()
        patterns = (
            "*.jpg *.jpeg *.jfif *.png *.webp *.bmp *.tif *.tiff *.gif *.ico"
        )
        selected = filedialog.askopenfilenames(
            parent=self.root,
            title="选择图片",
            initialdir=initial_dir,
            filetypes=[("图片", patterns), ("所有文件", "*.*")],
        )
        if selected:
            self.load_paths(selected)

    def choose_folder(self) -> None:
        if self.dialog_open or self.closing:
            return
        selected = filedialog.askdirectory(
            parent=self.root,
            title="选择图片文件夹",
            initialdir=self._initial_dir(),
            mustexist=True,
        )
        if selected:
            self.load_paths([selected])

    def _initial_dir(self) -> str:
        last_dir = str(self.config.data.get("last_dir", ""))
        if last_dir and Path(last_dir).is_dir():
            return last_dir
        return str(Path.home())

    def load_paths(self, paths) -> None:
        if self.closing:
            return
        found = collect_images(paths)
        if not found:
            if self.landing_kind is None:
                self.toast("没有找到支持的图片")
            else:
                self._draw_landing()
                self.toast("没有找到支持的图片")
            return

        status_messages: list[str] = []
        mark_result = self._finalize_marks()
        rename_message = self._rename_message(mark_result)
        if rename_message:
            status_messages.append(rename_message)
        self.marks.clear()

        if self.trash.pending or self.undo_stack:
            failures = self.trash.commit_all()
            self.undo_stack.clear()
            self.undo_marks.clear()
            if failures:
                status_messages.append(f"{len(failures)} 个文件未能送入回收站")

        self.images = sort_images(found, self.sort_mode)
        self.index = 0
        self.landing_kind = None
        self.paused = False
        self.pil_cache.clear()

        first_path = Path(paths[0]).expanduser() if paths else None
        if first_path is not None:
            last_dir = first_path if first_path.is_dir() else first_path.parent
            self.config.data["last_dir"] = str(last_dir)
            self.config.save()

        self._display_current()
        if status_messages:
            self.toast("；".join(status_messages))
        if not self.fullscreen:
            self.root.after(80, self.enter_fullscreen)

    def show_empty(self) -> None:
        self.landing_kind = "empty"
        self.index = 0
        self._draw_landing()

    def enter_fullscreen(self) -> None:
        if self.fullscreen:
            return
        self.fullscreen = True
        self.root.attributes("-fullscreen", True)
        self.root.focus_force()
        self.root.after(60, self._after_fullscreen_change)

    def exit_fullscreen(self) -> None:
        if not self.fullscreen:
            return
        mark_result = self._finalize_marks()
        self.fullscreen = False
        self.root.attributes("-fullscreen", False)
        center_window(self.root, 1100, 720)
        self.root.after(60, self._after_fullscreen_change)
        rename_message = self._rename_message(mark_result)
        if rename_message:
            self.root.after(140, lambda: self.toast(rename_message))

    def toggle_fullscreen(self) -> None:
        if self.fullscreen:
            self.exit_fullscreen()
        else:
            self.enter_fullscreen()

    def _after_fullscreen_change(self) -> None:
        if self.closing:
            return
        self.pil_cache.clear()
        self.cache_size = (self._width(), self._height())
        if self.images:
            self._display_current()
        else:
            self._draw_landing()

    def _on_resize(self, _event: tk.Event) -> None:
        if self.resize_job is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self.resize_job)
        self.resize_job = self.root.after(110, self._apply_resize)

    def _apply_resize(self) -> None:
        self.resize_job = None
        size = (self._width(), self._height())
        if size == self.last_size:
            return
        self.last_size = size
        self.pil_cache.clear()
        if self.images:
            self._display_current()
        elif self.landing_kind is not None:
            self._draw_landing()

    def _on_motion(self, _event: tk.Event) -> None:
        if self.images:
            self.show_chrome()

    def show_chrome(self) -> None:
        if not self.images:
            return
        self.chrome_visible = True
        self.canvas.itemconfigure("chrome", state="normal")
        self.canvas.config(cursor="")
        self._schedule_hide()

    def _show_chrome_without_timer(self) -> None:
        if not self.images:
            return
        self.chrome_visible = True
        self.canvas.itemconfigure("chrome", state="normal")
        self.canvas.config(cursor="")
        self._cancel_hide()

    def _schedule_hide(self) -> None:
        self._cancel_hide()
        if self.dialog_open:
            return
        self.hide_job = self.root.after(2400, self._hide_chrome)

    def _cancel_hide(self) -> None:
        if self.hide_job is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self.hide_job)
            self.hide_job = None

    def _hide_chrome(self) -> None:
        self.hide_job = None
        if self.dialog_open or not self.images:
            return

        pointer_x = self.canvas.winfo_pointerx() - self.canvas.winfo_rootx()
        pointer_y = self.canvas.winfo_pointery() - self.canvas.winfo_rooty()
        if (
            0 <= pointer_x <= self._width()
            and self._height() - BAR_HEIGHT <= pointer_y <= self._height()
        ):
            self.hide_job = self.root.after(900, self._hide_chrome)
            return

        self.chrome_visible = False
        self.canvas.itemconfigure("chrome", state="hidden")
        if self.fullscreen:
            self.canvas.config(cursor="none")

    def toast(self, message: str) -> None:
        self.canvas.delete("toast")
        self.toast_token += 1
        token = self.toast_token
        if self.toast_job is not None:
            with contextlib.suppress(tk.TclError):
                self.root.after_cancel(self.toast_job)
            self.toast_job = None

        width = self._width()
        height = self._height()
        wrap_width = min(720, max(220, width - 80))
        text_item = self.canvas.create_text(
            width / 2,
            height - BAR_HEIGHT - 26,
            text=message,
            fill=TEXT,
            font=self.font_small,
            justify="center",
            width=wrap_width,
            tags=("toast",),
        )
        bbox = self.canvas.bbox(text_item)
        if bbox is not None:
            padding_x = 16
            padding_y = 10
            background = self._rounded_rect(
                bbox[0] - padding_x,
                bbox[1] - padding_y,
                bbox[2] + padding_x,
                bbox[3] + padding_y,
                9,
                fill="#1b1b1e",
                outline=BORDER,
                width=1,
                tags=("toast",),
            )
            self.canvas.tag_lower(background, text_item)
            self.canvas.tag_raise(text_item)

        self.toast_job = self.root.after(
            2600,
            lambda current=token: self._clear_toast(current),
        )

    def _clear_toast(self, token: int) -> None:
        if token != self.toast_token:
            return
        self.canvas.delete("toast")
        self.toast_job = None

    def _on_drop(self, event):
        self._restore_drop_zone()
        paths = list(self.root.tk.splitlist(event.data))
        if paths:
            self.load_paths(paths)
        return event.action

    def _on_drop_enter(self, _event):
        if self.drop_zone_rect is not None:
            with contextlib.suppress(tk.TclError):
                self.canvas.itemconfigure(
                    self.drop_zone_rect,
                    outline=ACCENT,
                )
        return "copy"

    def _on_drop_leave(self, _event):
        self._restore_drop_zone()
        return "copy"

    def _restore_drop_zone(self) -> None:
        if self.drop_zone_rect is not None:
            with contextlib.suppress(tk.TclError):
                self.canvas.itemconfigure(
                    self.drop_zone_rect,
                    outline=BORDER,
                )

    def close(self) -> None:
        if self.closing:
            return
        self.closing = True
        self._cancel_auto()
        self._cancel_hide()
        if self.dialog is not None:
            with contextlib.suppress(tk.TclError):
                self.dialog.grab_release()
            with contextlib.suppress(tk.TclError):
                self.dialog.destroy()
            self.dialog = None
            self.dialog_open = False

        mark_result = self._finalize_marks()
        self.marks.clear()
        failures = self.trash.commit_all()
        self.undo_stack.clear()
        self.undo_marks.clear()

        mark_failures = mark_result.failures if mark_result is not None else []
        if failures or mark_failures:
            if self.fullscreen:
                self.root.attributes("-fullscreen", False)
            lines: list[str] = []
            if mark_failures:
                details = "\n".join(
                    f"{path.name}: {error}"
                    for path, error in mark_failures[:8]
                )
                lines.append(f"以下图片未能完成改名：\n{details}")
            if failures:
                lines.append(
                    "以下文件未能送入 Windows 回收站，已保留在隐藏的 .filmstrip_trash 文件夹：\n"
                    + "\n".join(failures[:8])
                )
            messagebox.showwarning(
                APP_NAME,
                "\n\n".join(lines),
                parent=self.root,
            )
        elif mark_result is not None and mark_result.renamed:
            if self.fullscreen:
                self.root.attributes("-fullscreen", False)
            messagebox.showinfo(
                APP_NAME,
                self._rename_message(mark_result),
                parent=self.root,
            )
        with contextlib.suppress(tk.TclError):
            self.root.destroy()

    def _log_exception(self, exc_type, exc_value, exc_traceback) -> None:
        with contextlib.suppress(OSError):
            log_path = _app_data_dir() / "filmstrip.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(
                "".join(
                    traceback.format_exception(
                        exc_type,
                        exc_value,
                        exc_traceback,
                    )
                ),
                encoding="utf-8",
            )


def main() -> int:
    set_dpi_awareness()
    set_app_user_model_id(APP_ID)
    disable_ime()
    Image.MAX_IMAGE_PIXELS = None
    app = FilmstripApp()
    return app.run()
