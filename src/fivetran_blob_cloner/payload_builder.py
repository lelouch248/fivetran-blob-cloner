from __future__ import annotations

import copy
import os
from typing import Any

from .exceptions import FivetranCloneError
from .utils import env_required, remove_none_values

# These are source/file parsing settings that are safe and useful to copy from PROD.
# Do NOT copy credentials, destination schema, container, or environment-specific source path here.
SAFE_CONFIG_KEYS_TO_COPY_FROM_PROD = [
    "append_file_option",
    "compression",
    "connection_method",
    "delimiter",
    "empty_header",
    "escape_char",
    "extraction_pattern",
    "file_mapping_method",
    "file_type",
    "files",
    "json_delivery_mode",
    "line_separator",
    "null_sequence",
    "on_error",
    "quote_char",
    "quote_character_enabled",
    "selected_range",
    "skip_after",
    "skip_before",
    "use_pgp_encryption_options",
]

REQUIRED_FILE_KEYS = ["file_pattern", "table_name"]


def extract_clone_base(prod_connection: dict[str, Any]) -> dict[str, Any]:
    service = prod_connection.get("service")
    if service != "azure_blob_storage":
        raise FivetranCloneError(
            f"Expected service `azure_blob_storage`, but PROD connection service is `{service}`."
        )

    prod_config = prod_connection.get("config") or {}
    files = prod_config.get("files")
    if not isinstance(files, list) or not files:
        raise FivetranCloneError(
            "PROD config does not contain config.files. "
            "Check if your connector uses DEFINE_PER_TABLE mapping or if the API returned the expected config."
        )

    clone_config = {
        key: copy.deepcopy(prod_config[key])
        for key in SAFE_CONFIG_KEYS_TO_COPY_FROM_PROD
        if key in prod_config
    }

    # If PROD is not explicitly set, use the expected values for Excel/spreadsheet per-table mapping.
    clone_config.setdefault("file_type", "spreadsheet")
    clone_config.setdefault("file_mapping_method", "DEFINE_PER_TABLE")

    return {
        "source_connection_id": prod_connection.get("id"),
        "source_schema": prod_connection.get("schema"),
        "service": service,
        "sync_frequency": prod_connection.get("sync_frequency", 1440),
        "schedule_type": prod_connection.get("schedule_type", "manual"),
        "destination_schema_names": prod_connection.get("destination_schema_names", "SOURCE_NAMING"),
        "destination_configuration": copy.deepcopy(prod_connection.get("destination_configuration") or {}),
        "config": clone_config,
    }


def validate_file_mappings(files: list[dict[str, Any]], expected_file_count: int | None = None) -> None:
    if expected_file_count is not None and len(files) != expected_file_count:
        raise FivetranCloneError(
            f"Expected {expected_file_count} file mappings but found {len(files)}. "
            "Review artifacts/file_mappings.json before creating the connection."
        )

    seen_tables: set[str] = set()
    for index, file_map in enumerate(files, start=1):
        for key in REQUIRED_FILE_KEYS:
            if not file_map.get(key):
                raise FivetranCloneError(f"files[{index}] is missing required key `{key}`: {file_map}")

        # For spreadsheets, selected_range should normally be present.
        if not file_map.get("selected_range"):
            raise FivetranCloneError(
                f"files[{index}] is missing `selected_range`. "
                "Since you are using Excel/spreadsheet files, this is usually required."
            )

        table_name = file_map["table_name"]
        if table_name in seen_tables:
            raise FivetranCloneError(f"Duplicate table_name found in files mapping: {table_name}")
        seen_tables.add(table_name)


def _env_value_from_config(env_config: dict[str, Any], field_name: str) -> str | None:
    env_var_name = env_config.get(f"{field_name}_env_var")
    if env_var_name:
        return env_required(env_var_name)
    return env_config.get(field_name)


def _build_auth(env_config: dict[str, Any]) -> dict[str, Any] | None:
    auth_method = env_config.get("auth_method", "CONNECTION_STRING")
    if auth_method != "SERVICE_PRINCIPAL_SECRET":
        return None

    auth_config = env_config.get("auth") or {}
    client_id = os.getenv(auth_config.get("client_id_env_var", "")) or auth_config.get("client_id")
    client_secret = os.getenv(auth_config.get("client_secret_env_var", "")) or auth_config.get("client_secret")
    tenant_id = os.getenv(auth_config.get("tenant_id_env_var", "")) or auth_config.get("tenant_id")

    missing = [
        name
        for name, value in {
            "client_id": client_id,
            "client_secret": client_secret,
            "tenant_id": tenant_id,
        }.items()
        if not value
    ]
    if missing:
        raise FivetranCloneError(
            "SERVICE_PRINCIPAL_SECRET auth selected, but these auth values are missing: "
            + ", ".join(missing)
        )

    return {
        "client_id": client_id,
        "client_secret": client_secret,
        "tenant_id": tenant_id,
    }


def build_create_payload(base: dict[str, Any], env_config: dict[str, Any]) -> dict[str, Any]:
    config = copy.deepcopy(base.get("config") or {})

    files = config.get("files")
    if not isinstance(files, list):
        raise FivetranCloneError("clone_base_config.json does not have config.files list.")

    expected_file_count = env_config.get("expected_file_count")
    validate_file_mappings(files, expected_file_count=expected_file_count)

    # Environment-specific source and destination values.
    config["schema"] = env_config["schema"]
    config["table_group_name"] = env_config["table_group_name"]
    config["container_name"] = env_config["container_name"]
    config["prefix"] = env_config.get("prefix", "")
    config["auth_method"] = env_config.get("auth_method", "CONNECTION_STRING")

    if env_config.get("connection_method"):
        config["connection_method"] = env_config["connection_method"]

    if config["auth_method"] == "CONNECTION_STRING":
        config["connection_string"] = _env_value_from_config(env_config, "connection_string")
    elif config["auth_method"] == "SERVICE_PRINCIPAL_SECRET":
        config["storage_account_name"] = env_config.get("storage_account_name")
        if not config["storage_account_name"]:
            raise FivetranCloneError(
                "SERVICE_PRINCIPAL_SECRET auth selected, but `storage_account_name` is missing in env JSON."
            )
    else:
        raise FivetranCloneError(
            "Unsupported auth_method. Use CONNECTION_STRING or SERVICE_PRINCIPAL_SECRET. "
            f"Got: {config['auth_method']}"
        )

    # Optional override bucket. Use this for rare connector-specific settings.
    config.update(env_config.get("config_overrides") or {})

    # Optional secrets injected from env vars, e.g. PGP passphrase.
    for config_key, env_var_name in (env_config.get("config_secret_env_vars") or {}).items():
        config[config_key] = env_required(env_var_name)

    payload: dict[str, Any] = {
        "group_id": env_config["group_id"],
        "service": base.get("service", "azure_blob_storage"),
        "paused": env_config.get("paused", True),
        "pause_after_trial": env_config.get("pause_after_trial", False),
        "run_setup_tests": env_config.get("run_setup_tests", True),
        "sync_frequency": env_config.get("sync_frequency", base.get("sync_frequency", 1440)),
        "schedule_type": env_config.get("schedule_type", "manual"),
        "destination_schema_names": env_config.get(
            "destination_schema_names", base.get("destination_schema_names", "SOURCE_NAMING")
        ),
        "config": config,
    }

    destination_configuration = env_config.get("destination_configuration")
    if destination_configuration:
        # Remove placeholder warehouse if user deleted or left blank.
        if destination_configuration.get("virtual_warehouse"):
            payload["destination_configuration"] = destination_configuration

    auth = _build_auth(env_config)
    if auth:
        payload["auth"] = auth

    return remove_none_values(payload)
