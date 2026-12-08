"""A successful mutation response must not race its own commit over real HTTP."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


@pytest.mark.parametrize("fail_commit", [False, True])
def test_mutation_commits_before_asgi_response_start(client, fail_commit):
    committed = []
    responses = []

    def after_commit(session):
        committed.append(True)

    def before_commit(session):
        if fail_commit:
            raise IntegrityError("synthetic conflict", {}, Exception("fixture"))

    async def run_request():
        body = json.dumps({"name": "Response ordering fixture"}).encode()
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/projects",
            "raw_path": b"/api/v1/projects",
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"authorization", client.headers["authorization"].encode()),
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
        }
        sent = False

        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message):
            if message["type"] == "http.response.start":
                responses.append((message["status"], bool(committed)))

        await client.app(scope, receive, send)

    event.listen(Session, "after_commit", after_commit)
    event.listen(Session, "before_commit", before_commit)
    try:
        client.portal.call(run_request)
    finally:
        event.remove(Session, "after_commit", after_commit)
        event.remove(Session, "before_commit", before_commit)
    assert responses == ([(409, False)] if fail_commit else [(201, True)]), "Mutation success reached the client before the database commit"
