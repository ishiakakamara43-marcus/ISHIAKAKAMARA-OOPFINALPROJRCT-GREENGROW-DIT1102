"""Persistent user-chosen pictures (pure Python, no Qt, so it can be unit-tested).

How it works
------------
* The pictures that ship with GreenGrow live in ``assets/images/`` and are never touched.
* When the user picks a new picture inside the application, the ORIGINAL file is copied byte-for-byte
  (no re-compression, so nothing gets blurred) into ``user_images/`` next to the application.
* ``user_images/manifest.json`` remembers which picture belongs to which "slot", for example::

      "banner:crops"      page banner of the Crops page
      "crop:7"            card picture of crop record #7
      "greenhouse:gh-01"  card picture of greenhouse GH-01
      "field:f-02"        card picture of field F-02
      "promo"             picture at the bottom of the sidebar
      "login"             background of the login window

* Because everything is stored in files, the pictures are still there after the application is restarted.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path

# .../greengrow/app/services/images.py -> parents[2] == .../greengrow
USER_IMAGES_DIR = Path(__file__).resolve().parents[2] / "user_images"
MANIFEST_NAME = "manifest.json"

ALLOWED_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
FILE_DIALOG_FILTER = "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
MAX_BYTES = 60 * 1024 * 1024  # 60 MB safety limit

# Who may replace pictures (checked with User.can(...)); set by the main window after login.
EDIT_PERMISSION = "edit"


class ImageError(ValueError):
    """Raised with a message that is safe to show to the user."""


# ----------------------------------------------------------------------------- slots
def entity_slot(entity) -> str | None:
    """Slot name for a Crop / Greenhouse / Field record (None for other record types or unsaved records)."""
    table = getattr(type(entity), "TABLE", "")
    if table == "crops":
        return f"crop:{entity.id}" if getattr(entity, "id", None) is not None else None
    if table == "greenhouses":
        return f"greenhouse:{(entity.code or '').strip().lower()}" if entity.code else None
    if table == "farm_fields":
        return f"field:{(entity.code or '').strip().lower()}" if entity.code else None
    if table == "workers":
        return f"worker:{entity.id}" if getattr(entity, "id", None) is not None else None
    if table == "farmers":
        return f"farmer:{entity.id}" if getattr(entity, "id", None) is not None else None
    return None


def supports_images(entity_cls) -> bool:
    return getattr(entity_cls, "TABLE", "") in ("crops", "greenhouses", "farm_fields")


def supports_profile_picture(entity_cls) -> bool:
    """Workers and Farmers have a round profile picture (stored in the same user_images/ folder)."""
    return getattr(entity_cls, "TABLE", "") in ("workers", "farmers")


def card_kind(entity_cls) -> str:
    return {"crops": "crop", "greenhouses": "greenhouse", "farm_fields": "field"}.get(
        getattr(entity_cls, "TABLE", ""), "crop"
    )


def card_key(entity) -> str:
    """The key the default (built-in) picture lookup uses: crop name, or greenhouse / field code."""
    if getattr(type(entity), "TABLE", "") == "crops":
        return (entity.name or "").strip()
    return (getattr(entity, "code", "") or "").strip()


# ----------------------------------------------------------------------------- manifest
def _manifest_path() -> Path:
    return USER_IMAGES_DIR / MANIFEST_NAME


def _read_manifest() -> dict[str, str]:
    try:
        data = json.loads(_manifest_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items()}
    except (OSError, ValueError):
        pass
    return {}


def _write_manifest(data: dict[str, str]) -> None:
    USER_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _manifest_path().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, _manifest_path())  # atomic: a crash can never leave a half-written manifest


def _safe_name(slot: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", slot.lower()).strip("_") or "image"


# ----------------------------------------------------------------------------- public API
def get_override(slot: str | None) -> Path | None:
    """Path of the user's picture for *slot*, or None if the user never replaced it (or the file vanished)."""
    if not slot:
        return None
    name = _read_manifest().get(slot)
    if not name:
        return None
    path = USER_IMAGES_DIR / name
    return path if path.is_file() else None


def has_override(slot: str | None) -> bool:
    return get_override(slot) is not None


def validate_source(source: str | os.PathLike) -> Path:
    path = Path(source)
    if not path.is_file():
        raise ImageError("That file could not be found.")
    if path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ImageError("Please choose a PNG, JPG, WEBP or BMP picture.")
    if path.stat().st_size > MAX_BYTES:
        raise ImageError("That picture is larger than 60 MB. Please choose a smaller file.")
    return path


def set_override(slot: str, source: str | os.PathLike) -> Path:
    """Copy *source* into user_images/ (unchanged) and make it the picture for *slot*."""
    src = validate_source(source)
    USER_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000)
    dest = USER_IMAGES_DIR / f"{_safe_name(slot)}_{stamp}{src.suffix.lower()}"
    while dest.exists():  # never overwrite an existing picture, even for two saves in the same millisecond
        stamp += 1
        dest = USER_IMAGES_DIR / f"{_safe_name(slot)}_{stamp}{src.suffix.lower()}"
    shutil.copyfile(src, dest)  # byte-for-byte copy: no re-encoding, so quality is untouched
    manifest = _read_manifest()
    old = manifest.get(slot)
    manifest[slot] = dest.name
    _write_manifest(manifest)
    _remove_if_unused(old, manifest)
    return dest


def clear_override(slot: str | None) -> bool:
    """Go back to the built-in picture for *slot*. Returns True if something was removed."""
    if not slot:
        return False
    manifest = _read_manifest()
    old = manifest.pop(slot, None)
    if old is None:
        return False
    _write_manifest(manifest)
    _remove_if_unused(old, manifest)
    return True


def rename_slot(old_slot: str | None, new_slot: str | None) -> None:
    """Keep a picture attached to a record whose code changed (e.g. greenhouse GH-01 -> GH-05)."""
    if not old_slot or not new_slot or old_slot == new_slot:
        return
    manifest = _read_manifest()
    if old_slot in manifest:
        manifest[new_slot] = manifest.pop(old_slot)
        _write_manifest(manifest)


def _remove_if_unused(name: str | None, manifest: dict[str, str]) -> None:
    if not name or name in manifest.values():
        return
    try:
        (USER_IMAGES_DIR / name).unlink()
    except OSError:
        pass


def all_files() -> list[Path]:
    """Every file that belongs to the user's pictures (used by the backup)."""
    if not USER_IMAGES_DIR.is_dir():
        return []
    return sorted(p for p in USER_IMAGES_DIR.iterdir() if p.is_file() and p.suffix != ".tmp")
