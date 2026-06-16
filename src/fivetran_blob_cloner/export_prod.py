from __future__ import annotations

import argparse
from pathlib import Path

from .client import FivetranClient
from .exceptions import FivetranCloneError
from .payload_builder import extract_clone_base, validate_file_mappings
from .utils import env_required, load_project_env, project_root, redact, write_json


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(
        description="Export PROD Fivetran Azure Blob connector file mappings into local JSON artifacts."
    )
    parser.add_argument(
        "--connection-id",
        default=None,
        help="PROD connection ID. Defaults to PROD_CONNECTION_ID from .env.",
    )
    parser.add_argument(
        "--expected-file-count",
        type=int,
        default=21,
        help="Expected number of mapped files. Default: 21.",
    )
    parser.add_argument(
        "--artifacts-dir",
        default=str(root / "artifacts"),
        help="Where output JSON files will be written.",
    )
    return parser.parse_args()


def main() -> None:
    load_project_env()
    args = parse_args()

    api_key = env_required("FIVETRAN_API_KEY")
    api_secret = env_required("FIVETRAN_API_SECRET")
    connection_id = args.connection_id or env_required("PROD_CONNECTION_ID")

    client = FivetranClient(api_key, api_secret)
    prod_connection = client.get_connection(connection_id)

    clone_base = extract_clone_base(prod_connection)
    files = clone_base["config"].get("files") or []
    validate_file_mappings(files, expected_file_count=args.expected_file_count)

    out_dir = Path(args.artifacts_dir)
    write_json(out_dir / "prod_connection_sanitized.json", redact(prod_connection))
    write_json(out_dir / "clone_base_config.json", clone_base)
    write_json(out_dir / "file_mappings.json", files)

    print("✅ PROD export complete")
    print(f"   Source connection: {connection_id}")
    print(f"   File mappings found: {len(files)}")
    print(f"   Wrote: {out_dir / 'prod_connection_sanitized.json'}")
    print(f"   Wrote: {out_dir / 'clone_base_config.json'}")
    print(f"   Wrote: {out_dir / 'file_mappings.json'}")


if __name__ == "__main__":
    try:
        main()
    except FivetranCloneError as exc:
        print(f"❌ {exc}")
        raise SystemExit(1)
