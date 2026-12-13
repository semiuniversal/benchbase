"""Structured runner: parse JSON when models add commentary after fenced blocks."""

from benchbase.runners.structured import _parse_json_payload, _validate


def test_parse_json_inside_fence_ignores_trailing_prose():
    text = """```json
{
  "name": "Ada",
  "age": 36
}
```

This satisfies the schema."""
    obj, reason = _parse_json_payload(text)
    assert reason is None
    assert obj == {"name": "Ada", "age": 36}
    schema = {
        "type": "object",
        "required": ["name", "age"],
        "properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
    }
    assert _validate(obj, schema)


def test_parse_json_empty_is_unparseable():
    obj, reason = _parse_json_payload("   ")
    assert obj is None
    assert reason == "unparseable"