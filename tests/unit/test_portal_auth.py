from unittest.mock import AsyncMock, patch

import pytest

from service_catalog import infrahub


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
