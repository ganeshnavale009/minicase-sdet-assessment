"""Checks an HTTP response against openapi.yaml: documented status, content type and schema."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from openapi_schema_validator import OAS30Validator, oas30_format_checker

ROOT = Path(__file__).resolve().parents[1]


@lru_cache
def spec() -> dict:
    return yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))


def _resolve(node: dict) -> dict:
    while "$ref" in node:
        target = spec()
        for part in node["$ref"].lstrip("#/").split("/"):
            target = target[part]
        node = target
    return node


def schema_errors(schema: dict, document) -> list[str]:
    validator = OAS30Validator({**schema, "components": spec()["components"]}, format_checker=oas30_format_checker)
    return sorted(f"{'/'.join(map(str, e.absolute_path)) or '<root>'}: {e.message}"
                  for e in validator.iter_errors(document))


def component(name: str) -> dict:
    return {"$ref": f"#/components/schemas/{name}"}


def contract_errors(resp, path: str, method: str) -> list[str]:
    """Every way the response differs from the contract for this operation. Empty when it conforms."""
    operation = spec()["paths"][path][method.lower()]
    code = str(resp.status_code)
    if code not in operation["responses"]:
        return [f"{method.upper()} {path} returned {code}; the contract allows {sorted(operation['responses'])}"]
    documented = _resolve(operation["responses"][code])
    content = documented.get("content")
    if not content:
        return [] if not resp.content else [f"{code} must have no body, got {resp.text[:200]!r}"]
    media = resp.headers.get("content-type", "").split(";")[0].strip()
    if media not in content:
        return [f"content type {media!r} is not one of {sorted(content)}"]
    try:
        body = resp.json()
    except ValueError:
        return [f"body is not JSON: {resp.text[:200]!r}"]
    return schema_errors(content[media]["schema"], body)


def assert_contract(resp, path: str, method: str, status: int) -> dict | None:
    assert resp.status_code == status, f"expected {status}, got {resp.status_code}: {resp.text[:300]}"
    errors = contract_errors(resp, path, method)
    assert not errors, "response breaks openapi.yaml:\n" + "\n".join(errors)
    return resp.json() if resp.content else None
