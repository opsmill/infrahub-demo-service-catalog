from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, patch

import pytest
from streamlit.testing.v1 import AppTest

from service_catalog import infrahub
from service_catalog.business_impact import page_views

if TYPE_CHECKING:
    from collections.abc import Callable

ENTRY = str(Path(__file__).resolve().parents[2] / "service_catalog" / "portal.py")
HOME_TITLE = "# Welcome to Service Catalog! 👋"
TOKEN_PROMPT = "Enter the sandbox's guest API token to open the Service Catalogue."


def test_the_visitor_auth_flag_is_strict() -> None:
    assert infrahub.visitor_auth_flag("true") is True
    assert infrahub.visitor_auth_flag(" TRUE ") is True
    assert infrahub.visitor_auth_flag("false") is False
    assert infrahub.visitor_auth_flag(None) is False
    with pytest.raises(RuntimeError, match="PORTAL_VISITOR_AUTH"):
        infrahub.visitor_auth_flag("yes")


def test_sandbox_clients_use_the_current_sessions_token(monkeypatch: pytest.MonkeyPatch) -> None:
    state = {infrahub.VISITOR_AUTH_FIELD: "visitor-one"}
    monkeypatch.setattr(infrahub, "VISITOR_AUTH", True)
    monkeypatch.setattr(infrahub.st, "session_state", state)
    monkeypatch.setattr(infrahub, "get_instance_address", lambda: "http://infrahub:8000")

    with patch.object(infrahub, "InfrahubClientSync") as sync, patch.object(infrahub, "InfrahubClient") as async_client:
        infrahub.get_client("request-one")
        assert sync.call_args.kwargs["config"].api_token == "visitor-one"
        assert sync.call_args.kwargs["config"].default_branch == "request-one"

        state[infrahub.VISITOR_AUTH_FIELD] = "visitor-two"

        read = AsyncMock()
        infrahub.run_async(read)
        read.assert_awaited_once_with(async_client.return_value)
        assert async_client.call_args.kwargs["config"].api_token == "visitor-two"
        infrahub.get_client("request-one")
        assert sync.call_args.kwargs["config"].api_token == "visitor-two"

        state.clear()
        with pytest.raises(RuntimeError, match="visitor API token is required"):
            infrahub.get_client()

        state[infrahub.VISITOR_AUTH_FIELD] = "   "
        with pytest.raises(RuntimeError, match="visitor API token is required"):
            infrahub.get_client()


def test_local_async_client_keeps_sdk_default_branch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(infrahub, "VISITOR_AUTH", False)
    monkeypatch.setattr(infrahub, "get_instance_address", lambda: "http://localhost:8000")
    monkeypatch.setenv("INFRAHUB_DEFAULT_BRANCH", "review-branch")
    read = AsyncMock()
    infrahub.run_async(read)
    assert read.await_args is not None
    assert read.await_args.args[0].default_branch == "review-branch"


def _markdown(app: AppTest) -> list[str]:
    return [element.value for element in app.markdown]


def test_visitor_portal_opens_only_with_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(infrahub, "VISITOR_AUTH", True)
    app = AppTest.from_file(ENTRY).run(timeout=30)
    assert [element.value for element in app.info] == [TOKEN_PROMPT]
    assert HOME_TITLE not in _markdown(app)

    app.text_input(key=infrahub.VISITOR_AUTH_FIELD).input("   ").run(timeout=30)
    assert [element.value for element in app.info] == [TOKEN_PROMPT]
    assert HOME_TITLE not in _markdown(app)

    app.text_input(key=infrahub.VISITOR_AUTH_FIELD).input("visitor-token").run(timeout=30)
    assert not app.exception
    assert not app.info
    assert HOME_TITLE in _markdown(app)

    app.text_input(key=infrahub.VISITOR_AUTH_FIELD).input("").run(timeout=30)
    assert [element.value for element in app.info] == [TOKEN_PROMPT]
    assert HOME_TITLE not in _markdown(app)


def _load_page_views() -> ModuleType:
    """A new copy of `page_views`, so its readers are decorated with the visitor auth flag the test sets."""
    spec = importlib.util.spec_from_file_location(f"{page_views.__package__}.page_views_copy", page_views.__file__)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("visitor_auth", "second_session_reads"),
    [(True, "visitor-two"), (False, "visitor-one")],
    ids=["visitor-auth-reads-per-session", "local-mode-keeps-the-cache"],
)
def test_business_impact_reads_of_one_branch_per_session(
    monkeypatch: pytest.MonkeyPatch, replace_reads: Callable[..., None], visitor_auth: bool, second_session_reads: str
) -> None:
    monkeypatch.setattr(infrahub, "VISITOR_AUTH", visitor_auth)
    reads = _load_page_views()

    def token() -> str:
        return str(infrahub.st.session_state[infrahub.VISITOR_AUTH_FIELD])

    def run_query(**_: object) -> dict[str, Any]:
        return {"token": token()}

    def filter_nodes(**_: object) -> list[SimpleNamespace]:
        value = SimpleNamespace(value=token())
        return [SimpleNamespace(name=value, source_branch=value, state=value)]

    def run_async(_read: object, data: dict[str, Any], *_: object) -> dict[str, Any]:
        return data

    replace_reads(run_query=run_query, run_async=run_async, filter_nodes=filter_nodes)

    for session in ("visitor-one", "visitor-two"):
        monkeypatch.setattr(infrahub.st, "session_state", {infrahub.VISITOR_AUTH_FIELD: session})
        services = reads.read_services("main")
        changes = reads.read_proposed_changes("main")

    assert services == {"token": second_session_reads}
    assert [change["name"] for change in changes] == [second_session_reads]
