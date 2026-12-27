"""Restricted BrainVault API. Keep the underlying HippocampAI service private."""

import os
import secrets

import requests
from fastapi import FastAPI, Header, HTTPException


def create_app():
    owner = os.environ["BRAINVAULT_OWNER"].strip()
    token = os.environ["BRAINVAULT_TOKEN"].strip()
    if not owner or owner == "*" or len(token) < 32 or not token.isascii():
        raise ValueError("Set a specific owner and a long random ASCII token")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post("/v1/memories:{operation}")
    def forward(operation: str, body: dict, authorization: str = Header(default="")):
        if not secrets.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
            raise HTTPException(401)
        if operation not in ("get", "remember") or body.get("user_id") != owner:
            raise HTTPException(403)
        if operation == "get" and set(body) - {"user_id", "limit"}:
            raise HTTPException(403)
        try:
            response = requests.post(
                "http://127.0.0.1:8000/v1/memories:" + operation,
                json=body,
                timeout=25,
                allow_redirects=False,
            )
            if response.status_code // 100 != 2:
                raise HTTPException(502)
            data = response.json()
        except requests.RequestException:
            raise HTTPException(502) from None
        rows = data if isinstance(data, list) else [data]
        if any(not isinstance(row, dict) or row.get("user_id") != owner for row in rows):
            raise HTTPException(502)
        return data

    return app
