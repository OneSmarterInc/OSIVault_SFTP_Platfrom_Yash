"""
Persistent Transfer Settings & Workspace Bookmarks Store (~/.onesmarter_sftp/preferences.json).
Controls overwrite conflict policy, bandwidth throttling, mtime preservation, keepalive,
and saved local/remote favorite directory pairs.
"""

import os
import json
import uuid
import logging
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional
from ..security.host_keys import default_client_data_dir
from ..security.path_guard import sanitize_remote_path
from .storage_utils import atomic_write_json

logger = logging.getLogger("sftp_client.preferences")

OVERWRITE_MODES = ("overwrite", "ask", "if_newer", "skip", "rename_auto")


@dataclass
class TransferSettings:
    overwrite_mode: str = "overwrite"  # overwrite | skip | if_newer | rename_auto
    speed_limit_kbps: int = 0          # 0 = unlimited
    max_workers: int = 2               # 1..4 concurrent queue workers
    preserve_mtime: bool = True
    keepalive_sec: int = 30

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "TransferSettings":
        mode = str(raw.get("overwrite_mode") or "overwrite")
        if mode not in OVERWRITE_MODES:
            mode = "overwrite"
        return cls(
            overwrite_mode=mode,
            speed_limit_kbps=max(0, int(raw.get("speed_limit_kbps") or 0)),
            max_workers=max(1, min(4, int(raw.get("max_workers") or 2))),
            preserve_mtime=bool(raw.get("preserve_mtime", True)),
            keepalive_sec=max(5, min(300, int(raw.get("keepalive_sec") or 30))),
        )


@dataclass
class DirectoryBookmark:
    id: str
    name: str
    local_dir: str
    remote_dir: str = "/"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> "DirectoryBookmark":
        return cls(
            id=str(raw.get("id") or uuid.uuid4().hex[:10]),
            name=str(raw.get("name") or "Bookmark"),
            local_dir=str(raw.get("local_dir") or os.path.expanduser("~")),
            remote_dir=sanitize_remote_path(str(raw.get("remote_dir") or "/")),
        )


class PreferencesStore:
    """Manages persistent TransferSettings and DirectoryBookmarks safely on disk."""

    def __init__(self, prefs_path: Optional[str] = None):
        if not prefs_path:
            prefs_path = os.path.join(default_client_data_dir(), "preferences.json")
        self.prefs_path = os.path.abspath(prefs_path)
        os.makedirs(os.path.dirname(self.prefs_path), exist_ok=True)

    def _load_raw(self) -> Dict[str, Any]:
        if not os.path.exists(self.prefs_path):
            return {}
        try:
            with open(self.prefs_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except Exception as exc:
            logger.warning("Failed reading preferences: %s", exc)
            return {}

    def _save_raw(self, data: Dict[str, Any]):
        atomic_write_json(self.prefs_path, data)

    def get_settings(self) -> TransferSettings:
        raw = self._load_raw()
        sec = raw.get("transfer_settings")
        return TransferSettings.from_dict(sec if isinstance(sec, dict) else {})

    def save_settings(self, settings: TransferSettings) -> TransferSettings:
        raw = self._load_raw()
        clean = TransferSettings.from_dict(settings.to_dict())
        raw["transfer_settings"] = clean.to_dict()
        self._save_raw(raw)
        return clean

    def list_bookmarks(self) -> List[DirectoryBookmark]:
        raw = self._load_raw()
        items = raw.get("bookmarks")
        if not isinstance(items, list):
            return []
        return [DirectoryBookmark.from_dict(b) for b in items if isinstance(b, dict)]

    def add_bookmark(self, name: str, local_dir: str, remote_dir: str) -> DirectoryBookmark:
        bm = DirectoryBookmark(
            id=uuid.uuid4().hex[:10],
            name=name.strip() or os.path.basename(local_dir.rstrip("/\\")) or "Bookmark",
            local_dir=os.path.abspath(local_dir),
            remote_dir=sanitize_remote_path(remote_dir),
        )
        raw = self._load_raw()
        current = self.list_bookmarks()
        current.append(bm)
        raw["bookmarks"] = [b.to_dict() for b in current]
        self._save_raw(raw)
        return bm

    def delete_bookmark(self, bookmark_id: str) -> bool:
        current = self.list_bookmarks()
        filtered = [b for b in current if b.id != bookmark_id]
        if len(filtered) == len(current):
            return False
        raw = self._load_raw()
        raw["bookmarks"] = [b.to_dict() for b in filtered]
        self._save_raw(raw)
        return True
