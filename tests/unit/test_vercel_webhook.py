from __future__ import annotations

import json

import pytest

from api.telegram import _start_update_details, parse_update_body, webhook_secret_matches


def test_webhook_requires_configured_secret() -> None:
    assert webhook_secret_matches("safe-secret", "safe-secret") is True
    assert webhook_secret_matches("safe-secret", "wrong-secret") is False
    assert webhook_secret_matches(None, "safe-secret") is False


def test_parse_update_body_accepts_one_json_object() -> None:
    assert parse_update_body(b'{"update_id": 1}') == {"update_id": 1}


def test_start_update_details_extracts_only_the_fast_path_fields() -> None:
    payload = {
        "message": {
            "text": "/start welcome",
            "from": {
                "id": 101,
                "username": "reader",
                "first_name": "Reader",
            },
            "chat": {"id": 101},
        }
    }

    assert _start_update_details(payload) == {
        "chat_id": 101,
        "user_id": 101,
        "username": "reader",
        "first_name": "Reader",
        "last_name": None,
    }


def test_start_update_details_ignores_other_messages() -> None:
    assert _start_update_details({"message": {"text": "hello"}}) is None


@pytest.mark.parametrize("body", [b"", b"[]", b"not-json"])
def test_parse_update_body_rejects_invalid_payloads(body: bytes) -> None:
    with pytest.raises((ValueError, json.JSONDecodeError)):
        parse_update_body(body)
