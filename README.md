# pyascendio

Unofficial Python client for Gen2 Ascend.io API.

`pyascendio` is a lightweight, community-maintained wrapper around Ascend.io Gen2 REST endpoints. It handles token exchange, auth headers, and request plumbing so you can call APIs through a Python interface.

**This project is not affiliated with or endorsed by Ascend.io.**

## Requirements

- Python `>=3.11`
- `requests>=2.31.0`

## Installation

Install dependencies for local development:

```bash
pip install git+https://github.com/indierodo/pyascendio.git
```

Then import:

```python
from pyascendio import AscendioClient
```


## Usage

This is a very lightweight wrapper. For usage, see [Ascend.io's official documentation](https://developer.ascend.io/docs/python-sdk-client-ref).


## Authentication

`AscendioClient` expects:

- `hostname`: Ascend host, for example `trial.ascend.io` (no scheme)
- `access_key`: API access key
- `secret_key`: API secret key

The client exchanges keys for bearer tokens and refreshes when expired.

## Quick Start

```python
from pyascendio import AscendioClient

client = AscendioClient(
    hostname="your-ascend-hostname",
    access_key="your-access-key",
    secret_key="your-secret-key",
)

# Example: list all data services (organizations)
resp = client.list_data_services()
print(resp.status_code)
print(resp.json())
```

## Generic HTTP Methods

Use low-level helpers for any endpoint:

```python
resp = client.get("/api/v1/version")
print(resp.json())

resp = client.post("/api/v1/organizations", json={"name": "example-org"})
print(resp.json())
```

Available generic methods:

- `client.get(path, **kwargs)`
- `client.post(path, data=None, json=None, **kwargs)`
- `client.patch(path, data=None, json=None, **kwargs)`
- `client.delete(path, **kwargs)`

All methods return a `requests.Response` and raise on non-2xx (`raise_for_status()`).

## Common Convenience Methods

The client includes many generated endpoint helpers. Common groups:

- Data services: `list_data_services`, `get_data_service`, `create_data_service`, `update_data_service`, `delete_data_service`
- Dataflows: `list_dataflows`, `get_dataflow`, `create_dataflow`, `update_dataflow`, `delete_dataflow`
- Connectors:
  - Read connectors (`sources`): `list_read_connectors`, `create_read_connector`, `get_read_connector`, `update_read_connector`, `delete_read_connector`
  - Write connectors (`sinks`): `list_write_connectors`, `create_write_connector`, `get_write_connector`, `update_write_connector`, `delete_write_connector`
- Transforms (`views`): `list_transforms`, `create_transform`, `get_transform`, `update_transform`, `delete_transform`
- Connections and credentials: `list_connections`, `create_connection`, `update_connection`, `delete_connection`, `list_site_credentials`, `create_site_credentials`

See `pyascendio/client.py` for the complete method list.

## Logging

By default the client uses `logging.getLogger(__name__)`. You can pass your own logger:

```python
import logging
from pyascendio import AscendioClient

log = logging.getLogger("pyascendio")
logging.basicConfig(level=logging.INFO)

client = AscendioClient(
    hostname="your-ascend-hostname",
    access_key="your-access-key",
    secret_key="your-secret-key",
    logger=log,
)
```

## Development Notes

- Project metadata and dependencies are defined in `pyproject.toml`.

## Build and Publish

Build distributions:

```bash
python -m build
```

Validate package metadata and files:

```bash
python -m twine check dist/*
```

Upload to TestPyPI first:

```bash
python -m twine upload --repository testpypi dist/*
```

Upload to PyPI:

```bash
python -m twine upload dist/*
```
