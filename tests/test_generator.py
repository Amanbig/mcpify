"""Tests for OpenAPI parsing and request building."""

import os

from mcpify.generator import Operation, parse_spec

SPEC = os.path.join(os.path.dirname(__file__), "..", "examples", "petstore-mini.yaml")


def test_parse_spec_finds_all_operations():
    base, ops = parse_spec(SPEC)
    assert base == "https://petstore.example.com/v1"
    names = {op.name for op in ops}
    assert names == {"listPets", "createPet", "getPet"}


def test_input_schema_marks_required_path_param():
    _, ops = parse_spec(SPEC)
    get_pet = next(op for op in ops if op.name == "getPet")
    schema = get_pet.input_schema()
    assert schema["properties"]["petId"]["type"] == "string"
    assert "petId" in schema["required"]


def test_request_body_becomes_required_body_arg():
    _, ops = parse_spec(SPEC)
    create = next(op for op in ops if op.name == "createPet")
    schema = create.input_schema()
    assert "body" in schema["properties"]
    assert "body" in schema["required"]


def test_build_request_substitutes_path_and_query():
    op = Operation(
        name="getPet", method="get", path="/pets/{petId}", description="x",
        parameters={
            "petId": {"in": "path", "required": True, "schema": {"type": "string"}},
            "limit": {"in": "query", "schema": {"type": "integer"}},
        },
    )
    req = op.build_request("https://api.example.com/v1", {"petId": "42", "limit": 5})
    assert str(req.url) == "https://api.example.com/v1/pets/42?limit=5"
    assert req.method == "GET"


def test_build_request_sends_json_body():
    op = Operation(
        name="createPet", method="post", path="/pets", description="x",
        request_body_schema={"type": "object"},
    )
    req = op.build_request("https://api.example.com/v1", {"body": {"name": "Rex"}})
    assert req.method == "POST"
    assert b"Rex" in req.content
