# Fivetran Azure Blob → Snowflake Connection Cloner

This utility copies the **file mapping part** of an existing PROD Fivetran Azure Blob Storage connection and creates DEV/TST connections with new credentials and destination settings.

It is designed for your use case:

- PROD already has the correct Excel/spreadsheet mappings.
- The connector has around 21 files.
- Each file has a `file_pattern`, `selected_range`, and `table_name`.
- DEV/TST should reuse the same file structure but use different Azure Blob credentials, Fivetran group, Snowflake schema, and table group name.

The tool is safe by default: it creates dry-run payloads first, and the sample DEV/TST configs use `paused=true` and `schedule_type=manual`.

---

## Folder structure

```text
fivetran-blob-cloner/
├─ .env.template
├─ README.md
├─ requirements.txt
├─ pyproject.toml
├─ config/
│  └─ envs/
│     ├─ dev.json
│     ├─ tst.json
│     └─ dev.service-principal.example.json
├─ artifacts/
│  └─ .gitkeep
└─ src/
   └─ fivetran_blob_cloner/
      ├─ __init__.py
      ├─ client.py
      ├─ clone.py
      ├─ exceptions.py
      ├─ export_prod.py
      ├─ payload_builder.py
      ├─ print_mappings.py
      ├─ run_tests.py
      └─ utils.py
```

---

## What you need to replace

### 1. `.env`

Copy `.env.template` to `.env`.

```bash
cp .env.template .env
```

Replace these:

```env
FIVETRAN_API_KEY=REPLACE_WITH_FIVETRAN_API_KEY
FIVETRAN_API_SECRET=REPLACE_WITH_FIVETRAN_API_SECRET
PROD_CONNECTION_ID=REPLACE_WITH_PROD_CONNECTION_ID
DEV_AZURE_BLOB_CONNECTION_STRING=REPLACE_WITH_DEV_AZURE_BLOB_CONNECTION_STRING
TST_AZURE_BLOB_CONNECTION_STRING=REPLACE_WITH_TST_AZURE_BLOB_CONNECTION_STRING
```

Never commit `.env`.

### 2. `config/envs/dev.json`

Replace:

```json
{
  "group_id": "REPLACE_WITH_DEV_FIVETRAN_GROUP_ID",
  "schema": "REPLACE_WITH_DEV_DESTINATION_SCHEMA",
  "table_group_name": "REPLACE_WITH_DEV_TABLE_GROUP_NAME",
  "container_name": "REPLACE_WITH_DEV_AZURE_CONTAINER_NAME",
  "prefix": "REPLACE_WITH_DEV_BASE_FOLDER_PATH_OR_EMPTY_STRING"
}
```

If you do not need a folder prefix, use:

```json
"prefix": ""
```

If your DEV connection should not specify a Snowflake warehouse at connector level, delete this block:

```json
"destination_configuration": {
  "virtual_warehouse": "REPLACE_WITH_DEV_SNOWFLAKE_WAREHOUSE_OR_DELETE_THIS_FIELD"
}
```

### 3. `config/envs/tst.json`

Do the same replacement for TST.

---

## Install and run

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

### macOS/Linux/Git Bash

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

---

## Step 1: Export PROD mapping

```bash
python -m fivetran_blob_cloner.export_prod
```

This creates:

```text
artifacts/prod_connection_sanitized.json
artifacts/clone_base_config.json
artifacts/file_mappings.json
```

Check the mappings:

```bash
python -m fivetran_blob_cloner.print_mappings
```

You should see 21 rows like:

```text
01. table=abc | pattern=abc.*\.xlsx | range='Sheet1'!A1
02. table=xyz | pattern=xyz.*\.xlsx | range='Data'!B3
```

If this step fails, it usually means one of these:

- The PROD connection ID is wrong.
- Your API key does not have access to that connection.
- The PROD connection is not `azure_blob_storage`.
- The PROD connector does not expose `config.files` through the API.
- The connection is using dynamic table extraction instead of `DEFINE_PER_TABLE`.

---

## Step 2: Dry-run DEV payload

```bash
python -m fivetran_blob_cloner.clone --env dev
```

This does **not** create anything in Fivetran. It writes:

```text
artifacts/create_payload_dev_sanitized.json
```

Open it and verify:

- Correct DEV `group_id`
- Correct DEV `schema`
- Correct DEV `table_group_name`
- Correct DEV `container_name`
- Correct DEV `prefix`
- 21 file mappings
- `paused=true`
- `schedule_type=manual`

---

## Step 3: Create DEV connection

Only after reviewing the dry-run payload:

```bash
python -m fivetran_blob_cloner.clone --env dev --create
```

The response is saved here:

```text
artifacts/created_connection_dev_sanitized.json
```

Keep the connection paused/manual until you validate the setup tests and Snowflake target objects.

---

## Step 4: Dry-run and create TST

```bash
python -m fivetran_blob_cloner.clone --env tst
python -m fivetran_blob_cloner.clone --env tst --create
```

---

## Optional: Run setup tests again

```bash
python -m fivetran_blob_cloner.run_tests --connection-id NEW_DEV_CONNECTION_ID --name dev
```

---

## Connection String vs Service Principal

The default `dev.json` and `tst.json` use this method:

```json
"auth_method": "CONNECTION_STRING"
```

That expects this in `.env`:

```env
DEV_AZURE_BLOB_CONNECTION_STRING=...
TST_AZURE_BLOB_CONNECTION_STRING=...
```

If your company uses Microsoft Entra/service principal auth instead, use `config/envs/dev.service-principal.example.json` as a reference and provide:

```env
DEV_AZURE_CLIENT_ID=...
DEV_AZURE_CLIENT_SECRET=...
DEV_AZURE_TENANT_ID=...
```

---

## What gets copied from PROD

Copied from PROD:

- `file_type`
- `file_mapping_method`
- `files[]`
  - `file_pattern`
  - `selected_range`
  - `table_name`
  - `archive_pattern`, if present
- Parsing behavior such as compression, delimiter, skip rows, quote settings, and error behavior when present.

Not copied from PROD:

- Azure credentials
- PROD container name
- PROD schema
- PROD table group name
- PROD group ID
- PROD folder prefix
- PROD secret values

---

## Suggested workflow before unpausing

1. Create DEV as paused/manual.
2. Check setup tests in Fivetran UI/API.
3. Confirm Preview Files is finding the correct DEV files.
4. Trigger one manual sync from UI after approval.
5. Validate row counts in Snowflake.
6. Repeat for TST.
7. Only then change scheduling/unpause based on team process.

---

## Notes

- Fivetran's API uses Basic Auth with API key and secret.
- `destination_schema_names` is included because Fivetran says it will soon become required for creating connections.
- The Azure Blob Storage API config supports `files[].file_pattern`, `files[].selected_range`, and `files[].table_name`, which is the main reason this approach can avoid manual 21-file setup.
