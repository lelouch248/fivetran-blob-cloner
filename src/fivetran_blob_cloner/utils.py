from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from .exceptions import FivetranCloneError


REDACTED = "***REDACTED***"
SENSITIVE_KEY_RE = re.compile(
    r"(secret|password|token|key|connection_string|sharedaccesssignature|pass_phrase|pgp_secret)",
    re.IGNORECASE,
)
SENSITIVE_VALUE_RE = re.compile(r"(SharedAccessSignature=)[^;]+", re.IGNORECASE)


def project_root() -> Path:
    # src/fivetran_blob_cloner/utils.py -> project root is parents[2]
    return Path(__file__).resolve().parents[2]


def load_project_env() -> None:
    load_dotenv(project_root() / ".env")


def env_required(name: str) -> str:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        raise FivetranCloneError(
            f"Missing environment variable: {name}. Add it to .env or your shell environment."
        )
    return value


def read_json(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise FivetranCloneError(f"JSON file not found: {path}")
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str | Path, data: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=False)
        f.write("\n")


def remove_none_values(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: remove_none_values(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, list):
        return [remove_none_values(v) for v in obj]
    return obj


def _redact_string(value: str) -> str:
    return SENSITIVE_VALUE_RE.sub(r"\1" + REDACTED, value)


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        redacted: dict[str, Any] = {}
        for key, value in obj.items():
            if SENSITIVE_KEY_RE.search(key):
                redacted[key] = REDACTED if value not in (None, "") else value
            else:
                redacted[key] = redact(value)
        return redacted
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return _redact_string(obj)
    return obj


def is_placeholder(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("REPLACE_WITH_")


def fail_on_placeholders(obj: Any, path: str = "") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            next_path = f"{path}.{key}" if path else key
            fail_on_placeholders(value, next_path)
    elif isinstance(obj, list):
        for idx, value in enumerate(obj):
            fail_on_placeholders(value, f"{path}[{idx}]")
    elif is_placeholder(obj):
        raise FivetranCloneError(f"Placeholder still present at `{path}`: {obj}")
