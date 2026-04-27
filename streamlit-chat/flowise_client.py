from __future__ import annotations

from typing import Any

import requests

from config import Settings


class FlowiseClient:
    def __init__(self, settings: Settings) -> None:
        self.api_url = settings.flowise_api_url
        self.timeout = settings.request_timeout
        self.headers = {"Content-Type": "application/json"}
        if settings.flowise_bearer_token.strip():
            self.headers["Authorization"] = f"Bearer {settings.flowise_bearer_token}"

    def query(self, question: str) -> dict[str, Any]:
        response = requests.post(
            self.api_url,
            headers=self.headers,
            json={"question": question},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()


def extract_answer(payload: Any) -> str:
    if isinstance(payload, dict):
        for key in ("text", "response", "answer", "output", "message"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        if "data" in payload:
            nested = extract_answer(payload["data"])
            if nested:
                return nested

    if isinstance(payload, list):
        for item in payload:
            nested = extract_answer(item)
            if nested:
                return nested

    if isinstance(payload, str) and payload.strip():
        return payload.strip()

    return "O Flowise respondeu, mas o formato nao pode ser interpretado pelo chat."
