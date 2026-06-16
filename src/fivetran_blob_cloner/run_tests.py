from __future__ import annotations

import argparse

from .client import FivetranClient
from .exceptions import FivetranCloneError
from .utils import env_required, load_project_env, project_root, redact, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Fivetran setup tests for an existing connection.")
    parser.add_argument("--connection-id", required=True, help="Connection ID to test.")
    parser.add_argument(
        "--name",
        default="connection",
        help="Name used for the output file, e.g. dev or tst. Default: connection.",
    )
    return parser.parse_args()


def main() -> None:
    load_project_env()
    args = parse_args()

    client = FivetranClient(env_required("FIVETRAN_API_KEY"), env_required("FIVETRAN_API_SECRET"))
    result = client.run_setup_tests(args.connection_id)

    out_path = project_root() / "artifacts" / f"setup_tests_{args.name}_sanitized.json"
    write_json(out_path, redact(result))

    print("✅ Setup test request completed")
    print(f"   Connection ID: {args.connection_id}")
    print(f"   Saved response: {out_path}")
    status = result.get("status") or {}
    if status:
        print(f"   Setup state: {status.get('setup_state')}")
        for test in result.get("setup_tests") or []:
            print(f"   - {test.get('status')}: {test.get('title')} | {test.get('message') or ''}")


if __name__ == "__main__":
    try:
        main()
    except FivetranCloneError as exc:
        print(f"❌ {exc}")
        raise SystemExit(1)
