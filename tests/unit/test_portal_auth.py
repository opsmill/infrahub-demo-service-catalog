from unittest.mock import AsyncMock, patch

import pytest

from service_catalog import infrahub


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


def test_visitor_reads_of_the_same_branch_are_not_shared(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(infrahub, "VISITOR_AUTH", True)
    state = {infrahub.VISITOR_AUTH_FIELD: "visitor-one"}
    monkeypatch.setattr(infrahub.st, "session_state", state)

    @infrahub.cache_local_read(ttl=10)
    def read(branch: str) -> tuple[str, str]:
        return branch, infrahub.st.session_state[infrahub.VISITOR_AUTH_FIELD]

    assert read("main") == ("main", "visitor-one")
    monkeypatch.setattr(infrahub.st, "session_state", {infrahub.VISITOR_AUTH_FIELD: "visitor-two"})
    assert read("main") == ("main", "visitor-two")
