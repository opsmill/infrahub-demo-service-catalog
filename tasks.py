import json
import os
import sys
import time
from pathlib import Path

import httpx
from invoke import Context, Exit, task

CURRENT_DIRECTORY = Path(__file__).resolve()
DOCUMENTATION_DIRECTORY = CURRENT_DIRECTORY.parent / "docs"
BACKSTAGE_DIRECTORY = CURRENT_DIRECTORY.parent / "backstage"
MAIN_DIRECTORY_PATH = Path(__file__).parent

infrahub_address = os.getenv("INFRAHUB_ADDRESS")

INFRAHUB_VERSION = os.getenv("INFRAHUB_VERSION", "stable")
INFRAHUB_ENTERPRISE = os.getenv("INFRAHUB_ENTERPRISE", "false").lower() == "true"
INFRAHUB_PROJECT_NAME = os.getenv("INFRAHUB_PROJECT_NAME", MAIN_DIRECTORY_PATH.name)
# Build the portal and Semaphore images from this checkout instead of pulling the
# published ones, and bind-mount their sources for live editing.
INFRAHUB_SERVICE_CATALOG_BUILD = os.getenv("INFRAHUB_SERVICE_CATALOG_BUILD", "false").lower() == "true"


def get_compose_command(local_build: bool = False) -> str:
    """Build the ``docker compose`` command with layered compose-file support.

    Resolution order for the base stack definition:
    1. Local ``docker-compose.yml`` (committed) when it exists.
    2. Otherwise a fresh base stack is downloaded from infrahub.opsmill.io and
       piped to ``docker compose`` over stdin.

    ``docker-compose.override.yml`` is always layered on top when present; in
    this repo it wires the Infrahub services to the custom image built from the
    local ``Dockerfile`` and the portal and Semaphore to the published images.
    ``docker-compose.catalog-dev.yml`` is layered last, only with ``local_build``:
    it builds the portal and Semaphore images from this checkout and mounts their
    sources. The
    Compose project name is controlled by ``INFRAHUB_PROJECT_NAME`` and defaults
    to the directory name.

    Args:
        local_build: Build the portal and Semaphore images from this checkout instead of
            pulling them.

    Returns:
        The ``docker compose`` command prefix, ready for a subcommand suffix.
    """
    local_compose_file = MAIN_DIRECTORY_PATH / "docker-compose.yml"
    override_file = MAIN_DIRECTORY_PATH / "docker-compose.override.yml"
    catalog_dev_file = MAIN_DIRECTORY_PATH / "docker-compose.catalog-dev.yml"

    base_cmd = f"docker compose -p {INFRAHUB_PROJECT_NAME}"

    if local_compose_file.exists():
        cmd = f"{base_cmd} -f {local_compose_file}"
    else:
        edition = "enterprise/" if INFRAHUB_ENTERPRISE else ""
        base_url = f"https://infrahub.opsmill.io/{edition}{INFRAHUB_VERSION}"
        cmd = f"curl -s {base_url} | {base_cmd} -f -"

    if override_file.exists():
        cmd += f" -f {override_file}"
    if local_build and catalog_dev_file.exists():
        cmd += f" -f {catalog_dev_file}"
    return cmd


def get_compose_source() -> str:
    """Describe where the base compose definition comes from.

    Returns:
        A short human-readable description of the compose source.
    """
    if (MAIN_DIRECTORY_PATH / "docker-compose.yml").exists():
        return "Local (docker-compose.yml)"

    edition = "Enterprise" if INFRAHUB_ENTERPRISE else "Community"
    return f"infrahub.opsmill.io ({edition} {INFRAHUB_VERSION})"


COMPOSE_COMMAND = get_compose_command()
COMPOSE_SOURCE = get_compose_source()

# Defaults match the local Semaphore container. A public sandbox sets its own through the environment.
SEMAPHORE_URL = os.getenv("SEMAPHORE_URL", "http://localhost:3000")
SEMAPHORE_ADMIN = os.getenv("SEMAPHORE_ADMIN", "admin")
SEMAPHORE_ADMIN_PASSWORD = os.getenv("SEMAPHORE_ADMIN_PASSWORD", "semaphore")
SEMAPHORE_PLAYBOOK_PATH = os.getenv("SEMAPHORE_PLAYBOOK_PATH", "/opt/semaphore/playbooks")

# The Infrahub address and API token that the playbooks use. The local Semaphore container passes its own
# INFRAHUB_ADDRESS and INFRAHUB_API_TOKEN to the playbooks (SEMAPHORE_FORWARDED_ENV_VARS in
# docker-compose.override.yml), so a local installation leaves these two unset. A public sandbox sets both:
# its pipeline makes the API token only after Semaphore has started, so `init-semaphore` writes the token
# into the environment of the Semaphore project instead. They are read when the task runs, never as task
# options, so the token is never shown in `invoke --help`.
SEMAPHORE_INFRAHUB_VARIABLES = ("SEMAPHORE_INFRAHUB_ADDRESS", "SEMAPHORE_INFRAHUB_API_TOKEN")
SEMAPHORE_DEFAULT_ENVIRONMENT = "Empty"
SEMAPHORE_INFRAHUB_ENVIRONMENT = "Infrahub"

# Repository that `sandbox-setup` registers read-only. A fork sets its own.
INFRAHUB_REPO_URL = os.getenv("INFRAHUB_REPO_URL", "https://github.com/opsmill/infrahub-demo-service-catalog.git")
INFRAHUB_REPO_REF = os.getenv("INFRAHUB_REPO_REF", "main")


@task
def build(context: Context, cache: bool = True) -> None:
    """Build the Docker Compose images for the service catalog stack, the portal and Semaphore included."""
    compose_cmd = get_compose_command(local_build=True) + " build"
    if not cache:
        compose_cmd += " --no-cache"
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(compose_cmd, pty=True)


@task
def start(context: Context, build: bool = False) -> None:
    """Start the service catalog stack in the background via Docker Compose.

    The portal and Semaphore run the published images from registry.opsmill.io. Use --build (or set
    INFRAHUB_SERVICE_CATALOG_BUILD=true) to build the images from this checkout instead.
    """
    print(f"Compose source: {COMPOSE_SOURCE}")
    local_build = build or INFRAHUB_SERVICE_CATALOG_BUILD
    base_cmd = get_compose_command(local_build)
    with context.cd(MAIN_DIRECTORY_PATH):
        if not local_build:
            # The images use a moving tag, so refresh them. An offline run keeps the local copies.
            context.run(f"{base_cmd} pull --quiet --ignore-pull-failures service-catalog semaphore", pty=True)
        context.run(f"{base_cmd} up -d{' --build' if local_build else ''}", pty=True)


@task
def stop(context: Context) -> None:
    """Stop the service catalog stack and remove containers."""
    compose_cmd = COMPOSE_COMMAND + " down"
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(compose_cmd, pty=True)


@task
def destroy(context: Context) -> None:
    """Stop the stack and delete all associated volumes (irreversible)."""
    compose_cmd = COMPOSE_COMMAND + " down -v"
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(compose_cmd, pty=True)


@task
def restart(context: Context) -> None:
    """Restart all running containers in the service catalog stack."""
    compose_cmd = COMPOSE_COMMAND + " restart"
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(compose_cmd, pty=True)


@task
def format_python(context: Context) -> None:
    """Run ruff to format all Python files."""
    exec_cmds = ["ruff format .", "ruff check . --fix"]
    with context.cd(MAIN_DIRECTORY_PATH):
        for cmd in exec_cmds:
            context.run(cmd, pty=True)


@task
def format_markdown(context: Context) -> None:
    """Run rumdl to format all Markdown files."""
    exec_cmd = "rumdl check --fix ."
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(exec_cmd, pty=True)


@task(name="format")
def format_all(context: Context) -> None:
    """Run all code formatters (ruff for Python, rumdl for Markdown)."""
    format_python(context)
    format_markdown(context)


@task
def lint_yaml(context: Context) -> None:
    """Lint all YAML files with yamllint."""
    print(" - Check code with yamllint")
    exec_cmd = "yamllint -s ."
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(exec_cmd, pty=True)


@task
def lint_mypy(context: Context) -> None:
    """Type-check the entire repository with mypy."""
    print(" - Check code with mypy")
    exec_cmd = "mypy --show-error-codes ."
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(exec_cmd, pty=True)


@task
def lint_ruff(context: Context) -> None:
    """Lint all Python files with ruff and check that they are formatted."""
    print(" - Check code with ruff")
    exec_cmds = ["ruff check .", "ruff format --check --diff"]
    with context.cd(MAIN_DIRECTORY_PATH):
        for cmd in exec_cmds:
            context.run(cmd, pty=True)


@task(name="lint-markdown")
def lint_markdown(context: Context) -> None:
    """Lint all Markdown files with rumdl."""
    print(" - Check code with rumdl")
    exec_cmd = "rumdl check ."
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(exec_cmd, pty=True)


@task(name="lint")
def lint_all(context: Context) -> None:
    """Run all linters (yamllint, ruff, mypy, rumdl)."""
    lint_yaml(context)
    lint_ruff(context)
    lint_mypy(context)
    lint_markdown(context)


PROTOCOL_SCHEMAS = [
    "schemas/base",
    "schemas/location_minimal",
    "schemas/vlan",
    "schemas/service",
    "schemas/circuit",
]


@task
def protocols(context: Context) -> None:
    """Regenerate the Python protocols of the portal from the schema files.

    Writes ``service_catalog/protocols_sync.py`` and
    ``service_catalog/protocols_async.py``. Needs a running Infrahub
    (``INFRAHUB_ADDRESS``), because ``infrahubctl protocols`` reads the core
    schema from the server.

    ``generators/protocols.py`` is not written by this task. It is a copy of
    the async protocols trimmed by hand to the types the generators use (see
    its header). After a schema change, regenerate it with
    ``infrahubctl protocols`` and trim it again by hand.
    """
    schemas = " ".join(f"--schemas {path}" for path in PROTOCOL_SCHEMAS)
    targets = {
        "--sync": "service_catalog/protocols_sync.py",
        "--no-sync": "service_catalog/protocols_async.py",
    }
    with context.cd(MAIN_DIRECTORY_PATH):
        for flag, out in targets.items():
            print(f" - Generate {out}")
            context.run(f"uv run infrahubctl protocols {schemas} {flag} --out {out}", pty=True)


@task(name="test-unit")
def test_unit(context: Context) -> None:
    """Run every test that needs no Infrahub deployment."""
    exec_cmds = ["pytest tests/unit", "pytest tests/integration -m offline"]
    with context.cd(MAIN_DIRECTORY_PATH):
        for cmd in exec_cmds:
            context.run(cmd, pty=True)


@task(
    name="test-integration",
    help={"tier": "core (default) runs everything but the extended tier; full runs all of it."},
)
def test_integration(context: Context, tier: str = "core") -> None:
    """Run the integration test suite against a Dockerized Infrahub instance."""
    if tier not in {"core", "full"}:
        raise Exit(f"tier must be 'core' or 'full', got {tier!r}")
    marker = "" if tier == "full" else ' -m "not extended"'
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(f"pytest tests/integration{marker}", pty=True)


@task(name="test")
def test_all(context: Context) -> None:
    """Run the full test suite (unit and integration)."""
    with context.cd(MAIN_DIRECTORY_PATH):
        context.run("pytest tests", pty=True)


@task(name="backstage-install")
def backstage_install(context: Context) -> None:
    """Install the Backstage portal's Node dependencies (yarn install)."""
    with context.cd(BACKSTAGE_DIRECTORY):
        context.run("yarn install", pty=True)


@task(name="backstage")
def backstage(context: Context) -> None:
    """Run the Backstage portal on http://localhost:3001 (Ctrl-C to stop).

    Reads ``INFRAHUB_ADDRESS`` and ``INFRAHUB_API_TOKEN`` from the environment,
    so start the Infrahub stack with ``invoke start`` first.
    """
    if not (BACKSTAGE_DIRECTORY / "node_modules").exists():
        message = "Run `invoke backstage-install` first."
        raise Exit(message, code=1)

    with context.cd(BACKSTAGE_DIRECTORY):
        context.run("yarn start", pty=True)


@task(name="backstage-build")
def backstage_build(context: Context) -> None:
    """Build the Backstage bundle on the host, then its Docker image.

    The image copies a bundle built on the host, so this has to run before
    ``invoke start`` can bring the ``backstage`` service up with a fresh build.
    """
    with context.cd(BACKSTAGE_DIRECTORY):
        context.run("yarn tsc", pty=True)
        context.run("yarn build:backend", pty=True)

    with context.cd(MAIN_DIRECTORY_PATH):
        context.run(COMPOSE_COMMAND + " build backstage", pty=True)


@task(name="backstage-test")
def backstage_test(context: Context) -> None:
    """Run the Backstage portal's unit tests."""
    with context.cd(BACKSTAGE_DIRECTORY):
        context.run("yarn test --watch=false", pty=True)


@task(name="docs")
def docs_build(context: Context) -> None:
    """Build the documentation website with Docusaurus (npm run build)."""
    exec_cmd = "npm run build"

    with context.cd(DOCUMENTATION_DIRECTORY):
        output = context.run(exec_cmd)

    if output is not None and output.exited != 0:
        sys.exit(-1)


class _SemaphoreClient:
    """Thin wrapper around httpx.Client for Semaphore API calls."""

    def __init__(self, base_url: str) -> None:
        self._client = httpx.Client(base_url=base_url, timeout=10)

    def wait_until_ready(self) -> None:
        delay = 2
        for attempt in range(1, 9):
            try:
                # A proxy or tunnel can answer 502 or 503 while Semaphore starts: that is not ready yet.
                self._client.get("/api/ping").raise_for_status()
                print("Semaphore is reachable.")
                return
            except httpx.HTTPError:
                print(f"Waiting for Semaphore (attempt {attempt}/8, retry in {delay}s)...")
                time.sleep(delay)
                delay = min(delay * 2, 60)
        print("ERROR: Semaphore not reachable after 8 attempts.")
        sys.exit(1)

    def login(self, admin: str, password: str) -> None:
        resp = self._client.post("/api/auth/login", json={"auth": admin, "password": password})
        if resp.status_code not in {200, 204}:
            print(f"ERROR: Login failed (status={resp.status_code}).")
            sys.exit(1)
        print("Authenticated successfully.")

    def find_or_create(
        self,
        list_url: str,
        create_url: str,
        name: str,
        payload: dict[str, object],
    ) -> int:
        """Find an existing resource by name or create it. Returns the resource id."""
        # Semaphore 2.17 answers null, not [], for a list that has no item yet
        items: list[dict[str, object]] = self._client.get(list_url).json() or []
        for item in items:
            if item.get("name") == name:
                rid = int(str(item["id"]))
                print(f"  '{name}' already exists (id={rid}).")
                return rid

        resp = self._client.post(create_url, json=payload)
        resp.raise_for_status()
        rid = int(resp.json()["id"])
        print(f"  '{name}' created (id={rid}).")
        return rid

    def create_or_update(self, list_url: str, name: str, payload: dict[str, object]) -> int:
        """Create the resource named `name`, or replace the settings of the one that exists. Returns the resource id.

        The output names the resource only: the payload can hold a token.
        """
        listed = self._client.get(list_url)
        listed.raise_for_status()
        items: list[dict[str, object]] = listed.json() or []
        for item in items:
            if item.get("name") == name:
                rid = int(str(item["id"]))
                self._client.put(f"{list_url}/{rid}", json={**payload, "id": rid}).raise_for_status()
                print(f"  '{name}' updated (id={rid}).")
                return rid

        resp = self._client.post(list_url, json=payload)
        resp.raise_for_status()
        rid = int(resp.json()["id"])
        print(f"  '{name}' created (id={rid}).")
        return rid

    def use_environment(self, template_url: str, env_id: int) -> None:
        """Make the template at `template_url` use the environment `env_id`.

        A template that an earlier run made keeps the environment it was made with, so a Semaphore set up
        without the Infrahub variables and then with them would otherwise keep running without them.
        """
        resp = self._client.get(template_url)
        resp.raise_for_status()
        template: dict[str, object] = resp.json()
        if template.get("environment_id") == env_id:
            return
        self._client.put(template_url, json={**template, "environment_id": env_id}).raise_for_status()
        print(f"  '{template.get('name')}' now uses the environment id={env_id}.")


def _semaphore_infrahub_env() -> dict[str, str] | None:
    """The Infrahub address and token to write into the Semaphore project, or None to leave them to the container.

    Both variables or neither: one without the other stops the task before it changes anything.
    """
    address, token = (os.getenv(name, "") for name in SEMAPHORE_INFRAHUB_VARIABLES)
    if not address and not token:
        return None
    if not address or not token:
        message = f"Set both {' and '.join(SEMAPHORE_INFRAHUB_VARIABLES)}, or neither of them"
        raise Exit(message, code=1)
    return {"INFRAHUB_ADDRESS": address, "INFRAHUB_API_TOKEN": token}


@task(name="init-semaphore")
def init_semaphore(
    context: Context,  # noqa: ARG001
    url: str = SEMAPHORE_URL,
    admin: str = SEMAPHORE_ADMIN,
    password: str = SEMAPHORE_ADMIN_PASSWORD,
    playbook_path: str = SEMAPHORE_PLAYBOOK_PATH,
) -> None:
    """Seed Semaphore with the project, repository, inventory, and task template.

    Fully idempotent — each resource is looked up by name before creation.
    Safe to run multiple times; existing resources are reused.

    With SEMAPHORE_INFRAHUB_ADDRESS and SEMAPHORE_INFRAHUB_API_TOKEN set, the template uses the "Infrahub"
    environment, which holds them, and a new run writes their current values into it. Without them, it
    uses the "Empty" environment and the playbooks get the variables of the Semaphore container.
    """
    infrahub_env = _semaphore_infrahub_env()
    print("=== Semaphore Init ===")
    api = _SemaphoreClient(url)
    api.wait_until_ready()
    api.login(admin, password)

    print("Project...")
    project_id = api.find_or_create(
        "/api/projects",
        "/api/projects",
        "Service Catalog",
        {"name": "Service Catalog", "alert": False, "max_parallel_tasks": 0},
    )

    print("Key store...")
    key_id = api.find_or_create(
        f"/api/project/{project_id}/keys",
        f"/api/project/{project_id}/keys",
        "None",
        {"name": "None", "type": "none", "project_id": project_id},
    )

    print("Repository...")
    repo_id = api.find_or_create(
        f"/api/project/{project_id}/repositories",
        f"/api/project/{project_id}/repositories",
        "Local",
        {
            "name": "Local",
            "project_id": project_id,
            "git_url": playbook_path,
            "git_branch": "",
            "ssh_key_id": key_id,
        },
    )

    print("Inventory...")
    inv_id = api.find_or_create(
        f"/api/project/{project_id}/inventory",
        f"/api/project/{project_id}/inventory",
        "Infrahub",
        {
            "name": "Infrahub",
            "project_id": project_id,
            "inventory": "inventory.yml",
            "type": "file",
            "ssh_key_id": key_id,
        },
    )

    print("Environment...")
    if infrahub_env is None:
        env_id = api.find_or_create(
            f"/api/project/{project_id}/environment",
            f"/api/project/{project_id}/environment",
            SEMAPHORE_DEFAULT_ENVIRONMENT,
            {"name": SEMAPHORE_DEFAULT_ENVIRONMENT, "project_id": project_id, "json": "{}", "env": "{}"},
        )
    else:
        # The token changes each time the sandbox is built again, so the values are written on every run
        env_id = api.create_or_update(
            f"/api/project/{project_id}/environment",
            SEMAPHORE_INFRAHUB_ENVIRONMENT,
            {
                "name": SEMAPHORE_INFRAHUB_ENVIRONMENT,
                "project_id": project_id,
                "json": "{}",
                "env": json.dumps(infrahub_env),
            },
        )

    print("Task template...")
    template_id = api.find_or_create(
        f"/api/project/{project_id}/templates",
        f"/api/project/{project_id}/templates",
        "Deploy",
        {
            "name": "Deploy",
            "project_id": project_id,
            "repository_id": repo_id,
            "inventory_id": inv_id,
            "environment_id": env_id,
            "playbook": "deploy.yml",
            "type": "task",
            "app": "ansible",
        },
    )
    api.use_environment(f"/api/project/{project_id}/templates/{template_id}", env_id)

    print("=== Semaphore init complete ===")


@task(name="init", pre=[init_semaphore])
def init(context: Context) -> None:
    """Initialize the demo: seed Semaphore, then load the repository and permissions into Infrahub."""
    exec_cmd = [
        "uv run infrahubctl object load bootstrap/repository.yaml",
        "uv run infrahubctl object load bootstrap/permissions.yml",
    ]
    with context.cd(MAIN_DIRECTORY_PATH):
        for cmd in exec_cmd:
            output = context.run(cmd)
            if output is not None and output.exited != 0:
                sys.exit(-1)


@task(name="seed")
def seed(context: Context) -> None:
    """Seed the business impact demo on main, then open the maintenance changes.

    Steps: the repository descriptions, the circuit schema and the upstream circuits, twelve services, a generator run for each, a second path for the
    three Paris Gold services, a request for the "Cost of service" artifact on main, the inactive outreach
    webhook, three maintenance proposed changes, then the wait for the artifact. Run after `invoke init`.
    Safe to run again: it creates only what is missing.
    """
    # Imported here so the other tasks do not load the SDK and the protocols.
    from service_catalog.business_impact import seed as seed_steps

    def run(command: str) -> None:
        result = context.run(f"uv run {command}", warn=True)
        if result is None or result.exited != 0:
            exit_code = "unknown" if result is None else result.exited
            raise seed_steps.SeedError(f"`{command}` exited with code {exit_code}")

    if not os.getenv("INFRAHUB_ADDRESS"):
        message = "Seed failed. Set INFRAHUB_ADDRESS to the Infrahub URL"
        raise Exit(message, code=1)
    client = seed_steps.build_client()
    with context.cd(MAIN_DIRECTORY_PATH):
        print(
            "Seed steps: wait for the repository, describe the repository items, load the circuit schema "
            "and the upstream circuits, create the services, "
            "run the generators, add the second paths of the Paris Gold services, request the cost of service "
            "artifact, create the outreach webhook, open the maintenance proposed changes, "
            "wait for the cost of service artifact"
        )
        try:
            seed_steps.run_all(client, run)
        except seed_steps.SeedError as exc:
            raise Exit(f"Seed failed. {exc}", code=1) from exc
    print("=== Seed complete ===")


def _register_repository() -> None:
    """Register INFRAHUB_REPO_URL at INFRAHUB_REPO_REF read-only, under the name that `seed` waits for."""
    from service_catalog.business_impact import seed as seed_steps

    client = seed_steps.build_client()
    repository = client.create(
        kind="CoreReadOnlyRepository",
        name=seed_steps.REPOSITORY_NAME,
        location=INFRAHUB_REPO_URL,
        ref=INFRAHUB_REPO_REF,
    )
    repository.save(allow_upsert=True)


@task(name="sandbox-setup")
def sandbox_setup(context: Context) -> None:
    """Build the whole demo on an Infrahub that already runs (the public sandbox entry point).

    The public sandbox pipeline runs this after it deploys an empty Infrahub. It reads only
    environment variables and starts no container:

    - INFRAHUB_ADDRESS and INFRAHUB_API_TOKEN: the Infrahub
    - INFRAHUB_REPO_URL and INFRAHUB_REPO_REF: the repository to register
    - SEMAPHORE_URL, SEMAPHORE_ADMIN and SEMAPHORE_ADMIN_PASSWORD: the Semaphore to configure.
      Without SEMAPHORE_URL, Semaphore is left out. With it, SEMAPHORE_ADMIN_PASSWORD is required,
      so that the task never tries the published default password on a remote Semaphore.
    - SEMAPHORE_INFRAHUB_ADDRESS and SEMAPHORE_INFRAHUB_API_TOKEN, optional, both or neither: the
      Infrahub address and token that the playbooks use, written into the Semaphore project. Without
      them, the playbooks use the variables of the Semaphore container.

    Steps: the repository, Semaphore, then `seed`. It loads no demo account: `bootstrap/permissions.yml`
    belongs to the local installation (`invoke init`), and the sandbox's visitor logins come from
    the pipeline. Registering the repository sets its location and ref again; the other steps
    create only what is missing. Safe to run again.
    """
    if not os.getenv("INFRAHUB_ADDRESS"):
        message = "Sandbox setup failed. Set INFRAHUB_ADDRESS to the Infrahub URL"
        raise Exit(message, code=1)
    if os.getenv("SEMAPHORE_URL") and not os.getenv("SEMAPHORE_ADMIN_PASSWORD"):
        message = "Sandbox setup failed. SEMAPHORE_URL is set: set SEMAPHORE_ADMIN_PASSWORD to the administrator password of that Semaphore"
        raise Exit(message, code=1)
    # Checked here too, so that a missing variable stops the task before the repository is registered
    if os.getenv("SEMAPHORE_URL"):
        _semaphore_infrahub_env()
    print(f"Registering the repository {INFRAHUB_REPO_URL} ({INFRAHUB_REPO_REF})...")
    _register_repository()
    if os.getenv("SEMAPHORE_URL"):
        init_semaphore(context)
    else:
        print("SEMAPHORE_URL is not set: Semaphore is not configured.")
    seed(context)
