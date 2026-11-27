"""AUTH_LOCAL_USER: one fixed identity for a machine with no Entra login.

History and feedback need an owner, and with auth off there is no token to take
one from. The local user is that owner — for development only, since anyone
who reaches the port *is* that user.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from docquery.api.app import app
from docquery.config import Settings, get_settings
from tests.test_history import InMemoryStore, _pipeline_result

DSN = "mysql://unused:unused@localhost/unused"


def test_history_boots_with_a_local_user_instead_of_auth():
    settings = Settings(history_enabled=True, history_dsn=DSN, auth_local_user="admin")
    assert settings.history_enabled is True


def test_feedback_boots_with_a_local_user_instead_of_auth():
    settings = Settings(feedback_enabled=True, history_dsn=DSN, auth_local_user="admin")
    assert settings.feedback_enabled is True


def test_history_without_auth_or_a_local_user_still_fails():
    """The local user is an explicit choice, never a silent fallback."""
    with pytest.raises(ValueError, match="auth_local_user"):
        Settings(history_enabled=True, history_dsn=DSN)


def test_a_local_user_with_auth_on_is_refused():
    """With auth on the token decides who you are. Accepting both would leave
    an operator guessing which identity a request ran as."""
    with pytest.raises(ValueError, match="auth_local_user"):
        Settings(
            auth_enabled=True,
            azure_tenant_id="11111111-1111-1111-1111-111111111111",
            azure_client_id="22222222-2222-2222-2222-222222222222",
            auth_local_user="admin",
        )


@pytest.fixture
def local_client():
    from docquery.api.routes import get_store

    store = InMemoryStore()
    app.dependency_overrides[get_settings] = lambda: Settings(
        history_enabled=True,
        history_dsn=DSN,
        auth_local_user="admin",
        openai_api_key="sk-test",
    )
    app.dependency_overrides[get_store] = lambda: store
    with patch("docquery.api.routes.query_pipeline", side_effect=_pipeline_result):
        yield TestClient(app), store
    app.dependency_overrides.clear()


def test_a_question_without_a_token_is_recorded_for_the_local_user(local_client):
    api, store = local_client

    cid = api.post("/query", json={"query": "Qual o prazo?"}).json()["conversation_id"]

    # Prefixed, so it can never be mistaken for an Entra oid (always a GUID):
    # conversations made locally stay out of reach of any real account.
    assert store.conversations[cid] == "local:admin"
    listed = api.get("/conversations").json()["conversations"]
    assert [c["id"] for c in listed] == [cid]


def test_config_names_the_local_user():
    """The browser shows who it is acting as, with no sign-in to learn it from."""
    app.dependency_overrides[get_settings] = lambda: Settings(
        openai_api_key="sk-test", auth_local_user="admin"
    )
    try:
        body = TestClient(app).get("/config").json()
    finally:
        app.dependency_overrides.clear()

    assert body["authEnabled"] is False
    assert body["localUser"] == "admin"
