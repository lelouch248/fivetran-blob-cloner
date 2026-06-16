from __future__ import annotations

import argparse
from pathlib import Path

from .client import FivetranClient
from .exceptions import FivetranCloneError
from .payload_builder import build_create_payload
from .utils import (
    env_required,
    fail_on_placeholders,
    load_project_env,
    project_root,
    read_json,
    redact,
    write_json,
)


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(
        description="Build or create a DEV/TST Fivetran connection by cloning PROD file mappings."
    )
    parser.add_argument(
        "--env",
        required=True,
        choices=["dev", "tst"],
        help="Target environment config to use from config/envs/<env>.json.",
    )
    parser.add_argument(
        "--base-config",
        default=str(root / "artifacts" / "clone_base_config.json"),
        help="Path to clone_base_config.json produced by export_prod.",
    )
    parser.add_argument(
        "--env-config",
        default=None,
        help="Optional explicit path to env JSON. Defaults to config/envs/<env>.json.",
    )
    parser.add_argument(
        "--create",
        action="store_true",
        help="Actually call Fivetran POST /v1/connections. Without this, only writes dry-run payload.",
    )
    parser.add_argument(
        "--skip-placeholder-check",
        action="store_true",
        help="Do not fail if REPLACE_WITH_* placeholders remain. Not recommended.",
    )
    return parser.parse_args()


def main() -> None:
    load_project_env()
    args = parse_args()
    root = project_root()

    base_config = read_json(args.base_config)
    env_config_path = Path(args.env_config) if args.env_config else root / "config" / "envs" / f"{args.env}.json"
    env_config = read_json(env_config_path)

    if not args.skip_placeholder_check:
        fail_on_placeholders(env_config)

    payload = build_create_payload(base_config, env_config)

    dry_run_payload_path = root / "artifacts" / f"create_payload_{args.env}_sanitized.json"
    write_json(dry_run_payload_path, redact(payload))

    print(f"✅ Payload built for {args.env.upper()}")
    print(f"   Dry-run sanitized payload: {dry_run_payload_path}")
    print(f"   File mappings: {len(payload['config'].get('files', []))}")
    print(f"   Target group_id: {payload['group_id']}")
    print(f"   Target schema: {payload['config']['schema']}")
    print(f"   Target table_group_name: {payload['config']['table_group_name']}")
    print(f"   Paused: {payload.get('paused')} | Schedule: {payload.get('schedule_type')}")

    if not args.create:
        print("\n🧪 Dry run only. Review the payload, then rerun with --create when ready.")
        return

    api_key = env_required("FIVETRAN_API_KEY")
    api_secret = env_required("FIVETRAN_API_SECRET")
    client = FivetranClient(api_key, api_secret)
    created = client.create_connection(payload)

    created_path = root / "artifacts" / f"created_connection_{args.env}_sanitized.json"
    write_json(created_path, redact(created))

    print("\n🚀 Connection created")
    print(f"   New connection ID: {created.get('id')}")
    print(f"   Setup state: {(created.get('status') or {}).get('setup_state')}")
    print(f"   Sync state: {(created.get('status') or {}).get('sync_state')}")
    print(f"   Saved response: {created_path}")
    print("\nKeep it paused/manual until you validate setup tests and Snowflake output.")


if __name__ == "__main__":
    try:
        main()
    except FivetranCloneError as exc:
        print(f"❌ {exc}")
        raise SystemExit(1)
