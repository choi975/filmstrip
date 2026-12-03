from __future__ import annotations

import contextlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Sequence

from PIL import Image
from send2trash import send2trash

from .win32 import hide_path

IMAGE_EXTENSIONS = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".jfif",
        ".png",
        ".webp",
        ".bmp",
        ".tif",
        ".tiff",
        ".gif",
        ".ico",
    }
)

TRASH_DIR_NAME = ".filmstrip_trash"
TAG_NAME_PATTERN = re.compile(
    r"^([a-z])\s*[\(（]\s*(\d+)\s*[\)）]$",
    re.IGNORECASE,
)
SORT_MODES = ("name", "time_new", "time_old")
SORT_LABELS = {
    "name": "名称",
    "time_new": "时间 新→旧",
    "time_old": "时间 旧→新",
}


def natural_key(value: str) -> tuple:
    """Sort IMG_2 before IMG_10 while ignoring latin case."""
    return tuple(
        int(part) if part.isdigit() else part.casefold()
        for part in re.split(r"(\d+)", value)
    )


def _path_key(path: Path) -> str:
    with contextlib.suppress(OSError):
        return os.path.normcase(str(path.resolve(strict=False)))
    return os.path.normcase(str(path))


def _mtime_ns(path: Path) -> int:
    with contextlib.suppress(OSError):
        return path.stat().st_mtime_ns
    return 0


def image_timestamp_ns(path: Path) -> int:
    """Use EXIF capture time when available, otherwise file modification time."""
    timestamps: list[str] = []
    try:
        with Image.open(path) as image:
            exif = image.getexif()
            for tag in (36867, 36868, 306):
                value = exif.get(tag)
                if value:
                    timestamps.append(str(value))
    except (OSError, ValueError, Image.DecompressionBombError):
        pass

    for value in timestamps:
        try:
            return int(datetime.strptime(value, "%Y:%m:%d %H:%M:%S").timestamp() * 1_000_000_000)
        except ValueError:
            continue
    return _mtime_ns(path)


def collect_images(paths: Iterable[str | Path]) -> list[Path]:
    """Collect supported images from the selected files and each folder's current level."""
    found: dict[str, Path] = {}

    for raw_path in paths:
        path = Path(raw_path).expanduser()
        if path.is_dir():
            if path.name == TRASH_DIR_NAME:
                continue
            try:
                children = list(path.iterdir())
            except OSError:
                continue
            for child in children:
                if child.is_file() and child.suffix.lower() in IMAGE_EXTENSIONS:
                    found.setdefault(_path_key(child), child)
        elif path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
            found.setdefault(_path_key(path), path)

    return list(found.values())


def sort_images(paths: Iterable[Path], mode: str) -> list[Path]:
    items = list(paths)
    if mode not in SORT_MODES:
        mode = "name"

    if mode == "name":
        return sorted(
            items,
            key=lambda path: (
                natural_key(path.name),
                path.name.casefold(),
                _path_key(path.parent),
            ),
        )

    direction = -1 if mode == "time_new" else 1
    timestamps = {path: image_timestamp_ns(path) for path in items}
    return sorted(
        items,
        key=lambda path: (
            direction * timestamps[path],
            natural_key(path.name),
            _path_key(path.parent),
        ),
    )


def clamp_interval(value: float) -> float:
    return round(min(60.0, max(0.5, float(value))), 1)


@dataclass(slots=True)
class RenameResult:
    renamed: list[tuple[Path, Path]]
    failures: list[tuple[Path, str]]


def _existing_tag_numbers(directory: Path) -> dict[str, set[int]]:
    numbers: dict[str, set[int]] = {}
    try:
        children = list(directory.iterdir())
    except OSError:
        return numbers

    for child in children:
        if not child.is_file():
            continue
        match = TAG_NAME_PATTERN.fullmatch(child.stem)
        if match is None:
            continue
        try:
            number = int(match.group(2))
        except ValueError:
            continue
        letter = match.group(1).casefold()
        numbers.setdefault(letter, set()).add(number)
    return numbers


def rename_tagged_images(tagged: Sequence[tuple[Path, str]]) -> RenameResult:
    """Rename tagged images in playback order while preserving existing numbering."""
    result = RenameResult(renamed=[], failures=[])
    numbering: dict[Path, dict[str, set[int]]] = {}

    for path, raw_tag in tagged:
        tag = raw_tag.strip().casefold()
        if len(tag) != 1 or not "a" <= tag <= "z":
            result.failures.append((path, "标记必须是 A 到 Z 的单个字母"))
            continue
        if not path.exists():
            result.failures.append((path, "文件不存在"))
            continue

        directory = path.parent
        if directory not in numbering:
            numbering[directory] = _existing_tag_numbers(directory)

        used = numbering[directory].setdefault(tag, set())
        number = max(used, default=0) + 1
        destination = path.with_name(f"{tag}({number}){path.suffix}")
        while destination.exists() or number in used:
            number += 1
            destination = path.with_name(f"{tag}({number}){path.suffix}")
        used.add(number)

        try:
            path.rename(destination)
        except OSError as exc:
            result.failures.append((path, str(exc)))
            continue
        result.renamed.append((path, destination))

    return result


@dataclass(slots=True)
class TrashRecord:
    original: str
    trashed: str
    index: int
    created: float


class TrashManager:
    """Move files to a hidden folder first, then commit them to the recycle bin."""

    def __init__(
        self,
        manifest_path: Path,
        trasher: Callable[[Path], None] = send2trash,
    ) -> None:
        self.manifest_path = manifest_path
        self._trasher = trasher
        self.pending: list[TrashRecord] = []

    def recover_pending(self) -> list[str]:
        """Commit deletions left behind by an interrupted previous run."""
        self.pending = self._read_manifest()
        failures: list[str] = []

        for record in list(self.pending):
            try:
                self.commit(record)
            except OSError as exc:
                failures.append(f"{Path(record.original).name}: {exc}")

        self._write_manifest()
        return failures

    def move(self, path: Path, index: int) -> TrashRecord:
        trash_dir = path.parent / TRASH_DIR_NAME
        trash_dir.mkdir(parents=True, exist_ok=True)
        hide_path(trash_dir)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        stem = path.stem[:100]
        destination = trash_dir / f"{stamp}__{stem}{path.suffix}"
        counter = 1
        while destination.exists():
            destination = trash_dir / f"{stamp}_{counter}__{stem}{path.suffix}"
            counter += 1

        path.rename(destination)
        record = TrashRecord(
            original=str(path),
            trashed=str(destination),
            index=index,
            created=time.time(),
        )
        self.pending.append(record)
        self._write_manifest()
        return record

    def restore(self, record: TrashRecord) -> Path:
        trashed = Path(record.trashed)
        original = Path(record.original)

        if not trashed.exists():
            raise FileNotFoundError(trashed)
        if original.exists():
            raise FileExistsError(original)

        original.parent.mkdir(parents=True, exist_ok=True)
        trashed.rename(original)
        self.forget(record)
        self._cleanup_dir(trashed.parent)
        return original

    def commit(self, record: TrashRecord) -> None:
        trashed = Path(record.trashed)
        original = Path(record.original)
        if trashed.exists():
            target = trashed
            if not original.exists():
                original.parent.mkdir(parents=True, exist_ok=True)
                trashed.rename(original)
                target = original
            try:
                self._trasher(target)
            except OSError:
                if target == original:
                    with contextlib.suppress(OSError):
                        original.rename(trashed)
                raise
            self._cleanup_dir(trashed.parent)
        self.forget(record)

    def commit_all(self) -> list[str]:
        failures: list[str] = []
        for record in list(self.pending):
            try:
                self.commit(record)
            except OSError as exc:
                failures.append(f"{Path(record.original).name}: {exc}")
        return failures

    def forget(self, record: TrashRecord) -> None:
        with contextlib.suppress(ValueError):
            self.pending.remove(record)
        self._write_manifest()

    def _read_manifest(self) -> list[TrashRecord]:
        if not self.manifest_path.exists():
            return []
        try:
            payload = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(payload, dict):
            return []
        items = payload.get("items", [])
        if not isinstance(items, list):
            return []

        records: list[TrashRecord] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                records.append(
                    TrashRecord(
                        original=str(item["original"]),
                        trashed=str(item["trashed"]),
                        index=int(item["index"]),
                        created=float(item["created"]),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return records

    def _write_manifest(self) -> None:
        if not self.pending:
            with contextlib.suppress(OSError):
                self.manifest_path.unlink()
            return

        payload = {
            "version": 1,
            "items": [asdict(record) for record in self.pending],
        }
        with contextlib.suppress(OSError):
            self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.manifest_path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(self.manifest_path)

    @staticmethod
    def _cleanup_dir(directory: Path) -> None:
        with contextlib.suppress(OSError):
            if directory.name == TRASH_DIR_NAME and not any(directory.iterdir()):
                directory.rmdir()
