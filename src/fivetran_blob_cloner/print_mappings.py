from __future__ import annotations

import argparse

from .exceptions import FivetranCloneError
from .payload_builder import validate_file_mappings
from .utils import project_root, read_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Print exported file mappings in a readable format.")
    parser.add_argument(
        "--file",
        default=str(project_root() / "artifacts" / "file_mappings.json"),
        help="Path to file_mappings.json.",
    )
    parser.add_argument("--expected-file-count", type=int, default=21)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    files = read_json(args.file)
    if not isinstance(files, list):
        raise FivetranCloneError("file_mappings.json must contain a list.")
    validate_file_mappings(files, expected_file_count=args.expected_file_count)

    print(f"✅ {len(files)} mappings found")
    for idx, item in enumerate(files, start=1):
        print(
            f"{idx:02d}. table={item.get('table_name')} | "
            f"pattern={item.get('file_pattern')} | "
            f"range={item.get('selected_range')} | "
            f"archive={item.get('archive_pattern', '')}"
        )


if __name__ == "__main__":
    try:
        main()
    except FivetranCloneError as exc:
        print(f"❌ {exc}")
        raise SystemExit(1)
