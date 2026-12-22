"""The `sandbox-setup` task, which the public sandbox pipeline runs, and the Semaphore client it uses.

No test contacts Infrahub or Semaphore: the steps of the task are replaced, and the Semaphore
client talks to a fake transport.
"""

from __future__ import annotations

import importlib.util
import json
from unittest.mock import MagicMock

import httpx
import pytest
from invoke import Context, Exit

import tasks
from service_catalog.business_impact import seed as seed_steps

SEMAPHORE_URL = "http://semaphore.test"


def _context() -> MagicMock:
    """A context that records every call, and that invoke accepts as a Context."""
    return MagicMock(spec=Context)


@pytest.fixture
def steps(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Replace the steps of `sandbox_setup` with recorders, and return the list they append to."""
    recorded: list[str] = []
    monkeypatch.setattr(tasks, "_register_repository", lambda: recorded.append("repository"))
    monkeypatch.setattr(tasks, "init_semaphore", lambda _context: recorded.append("semaphore"))
    monkeypatch.setattr(tasks, "seed", lambda _context: recorded.append("seed"))
    monkeypatch.setenv("INFRAHUB_ADDRESS", "https://infrahub.test")
    monkeypatch.delenv("SEMAPHORE_URL", raising=False)
    monkeypatch.delenv("SEMAPHORE_ADMIN_PASSWORD", raising=False)
    for name in tasks.SEMAPHORE_INFRAHUB_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return recorded


def test_sets_up_the_repository_then_semaphore_then_seeds(steps: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """With a Semaphore to configure, the three steps run in this order."""
    monkeypatch.setenv("SEMAPHORE_URL", SEMAPHORE_URL)
    monkeypatch.setenv("SEMAPHORE_ADMIN_PASSWORD", "not-the-default")

    tasks.sandbox_setup(_context())

    assert steps == ["repository", "semaphore", "seed"]


def test_loads_no_demo_account(steps: list[str]) -> None:
    """The task itself runs no command: the accounts of `bootstrap/permissions.yml` stay out of a sandbox."""
    context = _context()

    tasks.sandbox_setup(context)

    assert steps == ["repository", "seed"]
    assert context.mock_calls == []


def test_leaves_semaphore_out_without_its_address(steps: list[str]) -> None:
    """Without SEMAPHORE_URL, Semaphore is not configured and the rest still runs."""
    tasks.sandbox_setup(_context())

    assert "semaphore" not in steps
    assert steps[-1] == "seed"


def test_stops_without_the_infrahub_address(steps: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    """Nothing is changed when INFRAHUB_ADDRESS is missing."""
    monkeypatch.delenv("INFRAHUB_ADDRESS")

    with pytest.raises(Exit) as stopped:
        tasks.sandbox_setup(_context())

    assert stopped.value.code == 1
    assert steps == []


@pytest.mark.parametrize("password", [None, ""])
def test_requires_the_semaphore_password_with_its_address(
    steps: list[str], monkeypatch: pytest.MonkeyPatch, password: str | None
) -> None:
    """A Semaphore address without a password never falls back to the published default, and nothing is changed first.

    GitHub gives a secret that does not exist to a job as an empty string, so an empty password counts as missing.
    """
    monkeypatch.setenv("SEMAPHORE_URL", SEMAPHORE_URL)
    if password is not None:
        monkeypatch.setenv("SEMAPHORE_ADMIN_PASSWORD", password)

    with pytest.raises(Exit) as stopped:
        tasks.sandbox_setup(_context())

    assert stopped.value.code == 1
    assert "SEMAPHORE_ADMIN_PASSWORD" in str(stopped.value.message)
    assert steps == []


def test_registers_the_repository_read_only_under_the_name_that_seed_waits_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The repository is a read-only one at the given URL and ref, saved as an upsert, named as `seed` looks it up."""
    client = MagicMock()
    monkeypatch.setattr(seed_steps, "build_client", lambda: client)
    monkeypatch.setattr(tasks, "INFRAHUB_REPO_URL", "https://github.com/example/fork.git")
    monkeypatch.setattr(tasks, "INFRAHUB_REPO_REF", "a-branch")

    tasks._register_repository()  # noqa: SLF001

    client.create.assert_called_once_with(
        kind="CoreReadOnlyRepository",
        name=seed_steps.REPOSITORY_NAME,
        location="https://github.com/example/fork.git",
        ref="a-branch",
    )
    client.create.return_value.save.assert_called_once_with(allow_upsert=True)


def test_registers_this_repository_on_main_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without INFRAHUB_REPO_URL and INFRAHUB_REPO_REF, the task registers this repository at `main`."""
    monkeypatch.delenv("INFRAHUB_REPO_URL", raising=False)
    monkeypatch.delenv("INFRAHUB_REPO_REF", raising=False)
    # A fresh copy of tasks.py, so that its module constants are read again from this environment.
    spec = importlib.util.spec_from_file_location("tasks_defaults", tasks.__file__)
    assert spec is not None
    assert spec.loader is not None
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)

    assert fresh.INFRAHUB_REPO_URL == "https://github.com/opsmill/infrahub-demo-service-catalog.git"
    assert fresh.INFRAHUB_REPO_REF == "main"


def _semaphore(handler: httpx.MockTransport) -> tasks._SemaphoreClient:
    """A Semaphore client whose requests go to `handler`."""
    api = tasks._SemaphoreClient(SEMAPHORE_URL)  # noqa: SLF001
    api._client = httpx.Client(base_url=SEMAPHORE_URL, transport=handler)  # noqa: SLF001
    return api


def test_creates_a_resource_when_semaphore_answers_null_for_an_empty_list() -> None:
    """Semaphore 2.17 answers null, not [], for a list with no item yet."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, content=b"null", headers={"content-type": "application/json"})
        return httpx.Response(201, json={"id": 7})

    api = _semaphore(httpx.MockTransport(handler))

    assert api.find_or_create("/api/projects", "/api/projects", "Service Catalog", {"name": "Service Catalog"}) == 7


def test_waits_while_semaphore_answers_with_an_error_status(monkeypatch: pytest.MonkeyPatch) -> None:
    """A proxy that answers 503 while Semaphore starts is not ready: the check tries again."""
    answers = iter([503, 502, 200])
    pauses: list[float] = []
    monkeypatch.setattr("tasks.time.sleep", pauses.append)

    api = _semaphore(httpx.MockTransport(lambda _request: httpx.Response(next(answers))))
    api.wait_until_ready()

    assert pauses == [2, 4]


def test_stops_when_semaphore_never_answers_with_a_success_status(monkeypatch: pytest.MonkeyPatch) -> None:
    """After 8 attempts that all get a 503, the task stops with an error."""
    pauses: list[float] = []
    monkeypatch.setattr("tasks.time.sleep", pauses.append)

    api = _semaphore(httpx.MockTransport(lambda _request: httpx.Response(503)))
    with pytest.raises(SystemExit) as stopped:
        api.wait_until_ready()

    assert stopped.value.code == 1
    assert len(pauses) == 8


INFRAHUB_FOR_SEMAPHORE = "http://infrahub:8000"
GUEST_TOKEN = "18ecd758-0000-0000-0000-000000000000"


@pytest.mark.parametrize("missing", list(tasks.SEMAPHORE_INFRAHUB_VARIABLES))
def test_stops_with_only_one_of_the_semaphore_infrahub_variables(
    steps: list[str], monkeypatch: pytest.MonkeyPatch, missing: str
) -> None:
    """The address without the token, or the token without the address, stops the task before the repository is registered."""
    monkeypatch.setenv("SEMAPHORE_URL", SEMAPHORE_URL)
    monkeypatch.setenv("SEMAPHORE_ADMIN_PASSWORD", "not-the-default")
    for name in tasks.SEMAPHORE_INFRAHUB_VARIABLES:
        if name != missing:
            monkeypatch.setenv(name, "set")

    with pytest.raises(Exit) as stopped:
        tasks.sandbox_setup(_context())

    assert stopped.value.code == 1
    assert (
        stopped.value.message
        == "Set both SEMAPHORE_INFRAHUB_ADDRESS and SEMAPHORE_INFRAHUB_API_TOKEN, or neither of them"
    )
    assert steps == []


class _FakeSemaphore:
    """A Semaphore that keeps the resources it is sent, by list URL, and records the writes."""

    def __init__(self) -> None:
        self.items: dict[str, list[dict[str, object]]] = {}
        self.writes: list[tuple[str, str, dict[str, object]]] = []
        self.next_id = 1

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path in {"/api/ping", "/api/auth/login"}:
            return httpx.Response(204)
        if request.method == "GET":
            list_url, _, rid = path.rpartition("/")
            if rid.isdigit():
                return httpx.Response(200, json=next(item for item in self.items[list_url] if item["id"] == int(rid)))
            # Semaphore 2.17 answers null for a list with no item yet
            return httpx.Response(200, content=json.dumps(self.items.get(path) or None).encode())
        body = json.loads(request.content)
        self.writes.append((request.method, path, body))
        if request.method == "PUT":
            list_url, _, rid = path.rpartition("/")
            self.items[list_url] = [body if item["id"] == int(rid) else item for item in self.items[list_url]]
            return httpx.Response(204)
        created = {**body, "id": self.next_id}
        self.next_id += 1
        self.items.setdefault(path, []).append(created)
        return httpx.Response(201, json=created)

    def environment(self, name: str) -> dict[str, object]:
        return next(item for item in self.items["/api/project/1/environment"] if item["name"] == name)

    def template(self) -> dict[str, object]:
        return next(item for item in self.items["/api/project/1/templates"] if item["name"] == "Deploy")


@pytest.fixture
def semaphore(monkeypatch: pytest.MonkeyPatch) -> _FakeSemaphore:
    """`init_semaphore` talks to a fake Semaphore, with none of the Infrahub variables set."""
    fake = _FakeSemaphore()
    real_client = tasks._SemaphoreClient  # noqa: SLF001

    def client(_url: str) -> tasks._SemaphoreClient:
        api = real_client(SEMAPHORE_URL)
        api._client = httpx.Client(base_url=SEMAPHORE_URL, transport=httpx.MockTransport(fake))  # noqa: SLF001
        return api

    monkeypatch.setattr(tasks, "_SemaphoreClient", client)
    for name in tasks.SEMAPHORE_INFRAHUB_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return fake


def test_local_semaphore_keeps_the_empty_environment(semaphore: _FakeSemaphore) -> None:
    """Without the Infrahub variables, as in the local installation, the template uses an environment with no variable."""
    tasks.init_semaphore(_context())

    empty = semaphore.environment(tasks.SEMAPHORE_DEFAULT_ENVIRONMENT)
    assert empty["env"] == "{}"
    assert semaphore.template()["environment_id"] == empty["id"]
    assert all(
        item["name"] != tasks.SEMAPHORE_INFRAHUB_ENVIRONMENT for item in semaphore.items["/api/project/1/environment"]
    )


def test_sandbox_semaphore_gets_the_infrahub_address_and_token(
    semaphore: _FakeSemaphore, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With the Infrahub variables, the template uses an environment that holds them, and the token is never printed."""
    monkeypatch.setenv("SEMAPHORE_INFRAHUB_ADDRESS", INFRAHUB_FOR_SEMAPHORE)
    monkeypatch.setenv("SEMAPHORE_INFRAHUB_API_TOKEN", GUEST_TOKEN)

    tasks.init_semaphore(_context())

    environment = semaphore.environment(tasks.SEMAPHORE_INFRAHUB_ENVIRONMENT)
    assert json.loads(str(environment["env"])) == {
        "INFRAHUB_ADDRESS": INFRAHUB_FOR_SEMAPHORE,
        "INFRAHUB_API_TOKEN": GUEST_TOKEN,
    }
    assert semaphore.template()["environment_id"] == environment["id"]
    assert GUEST_TOKEN not in capsys.readouterr().out


def test_a_new_run_writes_the_new_token(semaphore: _FakeSemaphore, monkeypatch: pytest.MonkeyPatch) -> None:
    """A sandbox built again has a new token: the next run replaces the one in Semaphore, in the same environment."""
    monkeypatch.setenv("SEMAPHORE_INFRAHUB_ADDRESS", INFRAHUB_FOR_SEMAPHORE)
    monkeypatch.setenv("SEMAPHORE_INFRAHUB_API_TOKEN", "old-token-0000-0000-000000000000")
    tasks.init_semaphore(_context())
    first = semaphore.environment(tasks.SEMAPHORE_INFRAHUB_ENVIRONMENT)

    monkeypatch.setenv("SEMAPHORE_INFRAHUB_API_TOKEN", GUEST_TOKEN)
    tasks.init_semaphore(_context())

    second = semaphore.environment(tasks.SEMAPHORE_INFRAHUB_ENVIRONMENT)
    assert second["id"] == first["id"]
    assert json.loads(str(second["env"]))["INFRAHUB_API_TOKEN"] == GUEST_TOKEN
    assert ("PUT", f"/api/project/1/environment/{first['id']}") in [
        (method, path) for method, path, _ in semaphore.writes
    ]
    assert len([item for item in semaphore.items["/api/project/1/templates"] if item["name"] == "Deploy"]) == 1


def test_a_template_made_without_the_infrahub_variables_moves_to_their_environment(
    semaphore: _FakeSemaphore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Semaphore set up first without the variables keeps its Deploy template, which then uses the "Infrahub" environment."""
    tasks.init_semaphore(_context())
    assert semaphore.template()["environment_id"] == semaphore.environment(tasks.SEMAPHORE_DEFAULT_ENVIRONMENT)["id"]

    monkeypatch.setenv("SEMAPHORE_INFRAHUB_ADDRESS", INFRAHUB_FOR_SEMAPHORE)
    monkeypatch.setenv("SEMAPHORE_INFRAHUB_API_TOKEN", GUEST_TOKEN)
    tasks.init_semaphore(_context())

    assert semaphore.template()["environment_id"] == semaphore.environment(tasks.SEMAPHORE_INFRAHUB_ENVIRONMENT)["id"]
    assert semaphore.template()["playbook"] == "deploy.yml", "the other settings of the template are kept"
    assert len([item for item in semaphore.items["/api/project/1/templates"] if item["name"] == "Deploy"]) == 1
