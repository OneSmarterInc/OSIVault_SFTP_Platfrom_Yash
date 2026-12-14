"""Shared atomic JSON persistence helper for client settings and site profiles."""

import os
import json
from typing import Any


def atomic_write_json(target_path: str, payload: Any, mode: int = 0o600):
    """Writes JSON atomically via a temporary file rename and restricts file permissions."""
    parent = os.path.dirname(os.path.abspath(target_path))
    os.makedirs(parent, exist_ok=True)
    tmp_path = f"{target_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    os.replace(tmp_path, target_path)
    try:
        os.chmod(target_path, mode)
    except OSError:
        pass
