# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
COMPOSE_DIR = REPO_ROOT / "deploy" / "compose"
MAIN_COMPOSE = COMPOSE_DIR / "docker-compose.yml"
TEST_COMPOSE = COMPOSE_DIR / "docker-compose.test.yml"
ENV_EXAMPLE = COMPOSE_DIR / ".env.example"

DATA_SERVICES = {"postgres", "pgbouncer", "rabbitmq", "redis", "minio"}
BACKEND_SERVICES = {
    "api",
    "worker-orch",
    "worker-llm",
    "worker-moderation",
    "worker-audio",
    "worker-render",
    "beat",
}
ALL_SERVICES = DATA_SERVICES | BACKEND_SERVICES | {"nginx"}

SECRET_ENV_KEYS = {
    "POSTGRES_PASSWORD",
    "REDIS_PASSWORD",
    "RABBITMQ_PASSWORD",
    "MINIO_ROOT_PASSWORD",
    "MEDIA_SIGN_SECRET",
    "JWT_SECRET",
}

SETTINGS_ENV_KEYS = {
    "APP_ENV",
    "DATABASE_URL",
    "REDIS_URL",
    "RABBITMQ_URL",
    "S3_ENDPOINT",
    "S3_ACCESS_KEY",
    "S3_SECRET_KEY",
    "S3_BUCKET",
    "MEDIA_SIGN_SECRET",
    "JWT_SECRET",
}


class _ComposeLoader(yaml.SafeLoader):
    """SafeLoader that tolerates compose's !override tag."""


def _construct_override(loader: yaml.SafeLoader, node: yaml.Node) -> Any:
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node)
    return loader.construct_scalar(node)


_ComposeLoader.add_constructor("!override", _construct_override)


def _load(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.load(fh, Loader=_ComposeLoader)
    assert isinstance(data, dict)
    return data


def _services(path: Path) -> dict[str, dict[str, Any]]:
    services = _load(path)["services"]
    assert isinstance(services, dict)
    return services


def _env(service: dict[str, Any]) -> dict[str, str]:
    environment = service.get("environment", {})
    assert isinstance(environment, dict)
    return {key: str(value) for key, value in environment.items()}


def _depends_on(service: dict[str, Any]) -> dict[str, dict[str, Any]]:
    depends_on = service.get("depends_on", {})
    assert isinstance(depends_on, dict)
    return depends_on


def test_all_expected_services_defined() -> None:
    services = _services(MAIN_COMPOSE)
    assert ALL_SERVICES <= set(services)


def test_only_nginx_publishes_ports_in_main_compose() -> None:
    services = _services(MAIN_COMPOSE)
    for name, service in services.items():
        if name == "nginx":
            continue
        assert not service.get("ports"), f"{name} must not publish host ports"
    assert services["nginx"].get("ports"), "nginx is the single public entry point"


def test_network_segmentation() -> None:
    compose = _load(MAIN_COMPOSE)
    networks = compose["networks"]
    assert {"edge", "app", "data"} <= set(networks)
    assert networks["data"].get("internal") is True

    services = compose["services"]
    for name in DATA_SERVICES:
        nets = services[name]["networks"]
        assert "data" in nets, f"{name} must be on internal data network"
        assert "edge" not in nets, f"{name} must not be on edge network"
    for name in BACKEND_SERVICES:
        assert "app" in services[name]["networks"]
    for name in ("api", "nginx"):
        assert "edge" in services[name]["networks"]
    assert "data" in services["nginx"]["networks"], "media gateway must reach minio"


def test_key_images_and_tags() -> None:
    services = _services(MAIN_COMPOSE)
    assert services["postgres"]["image"] == "postgres:18"
    assert services["rabbitmq"]["image"] == "rabbitmq:4-management"
    assert services["minio"]["image"].startswith("minio/minio:")
    assert services["redis"]["image"].startswith("redis:")
    assert "pgbouncer" in services["pgbouncer"]["image"]
    for name, service in services.items():
        image = service.get("image", "")
        assert not image.endswith(":latest"), f"{name} must pin an image tag"


def test_every_service_has_healthcheck() -> None:
    services = _services(MAIN_COMPOSE)
    for name, service in services.items():
        healthcheck = service.get("healthcheck") or {}
        assert healthcheck.get("test"), f"{name} is missing a healthcheck"


def test_depends_on_uses_service_healthy() -> None:
    services = _services(MAIN_COMPOSE)
    for name, service in services.items():
        for target, condition in _depends_on(service).items():
            assert target in services, f"{name} depends on unknown service {target}"
            assert isinstance(condition, dict)
            assert condition.get("condition") == "service_healthy"

    api_deps = _depends_on(services["api"])
    assert {"pgbouncer", "rabbitmq", "redis", "minio"} <= set(api_deps)
    assert "api" in _depends_on(services["nginx"])
    assert {"rabbitmq", "redis"} <= set(_depends_on(services["worker-orch"]))
    assert {"rabbitmq", "redis"} <= set(_depends_on(services["beat"]))


def test_pgbouncer_transaction_pooling_points_at_postgres() -> None:
    env = _env(_services(MAIN_COMPOSE)["pgbouncer"])
    assert env["DB_HOST"] == "postgres"
    assert env["DB_PORT"] == "5432"
    assert env["POOL_MODE"] == "transaction"
    assert env["MAX_CLIENT_CONN"] == "200"
    assert "app" in env["DB_USER"]
    assert "postgres" in env["DB_NAME"]


def test_backend_services_run_as_non_root() -> None:
    services = _services(MAIN_COMPOSE)
    for name in BACKEND_SERVICES:
        user = str(services[name].get("user", ""))
        assert user, f"{name} must run as a non-root user"
        assert user not in {"root", "0", "0:0"}, f"{name} runs as root"


def test_backend_services_share_one_image() -> None:
    services = _services(MAIN_COMPOSE)
    images = {services[name].get("image") for name in BACKEND_SERVICES}
    assert len(images) == 1 and None not in images
    assert services["api"].get("build"), "api builds the shared backend image"


def test_backend_env_matches_settings_and_service_hosts() -> None:
    services = _services(MAIN_COMPOSE)
    for name in BACKEND_SERVICES:
        env = _env(services[name])
        assert SETTINGS_ENV_KEYS <= set(env), f"{name} env missing settings keys"
    api_env = _env(services["api"])
    assert "@pgbouncer:6432/" in api_env["DATABASE_URL"]
    assert "@redis:6379/" in api_env["REDIS_URL"]
    assert "@rabbitmq:5672/" in api_env["RABBITMQ_URL"]
    assert api_env["S3_ENDPOINT"] == "${S3_ENDPOINT:-http://minio:9000}"


def test_nginx_mounts_config_file() -> None:
    nginx = _services(MAIN_COMPOSE)["nginx"]
    volumes = nginx.get("volumes", [])
    assert any(str(volume).split(":")[0].endswith("nginx/nginx.conf") for volume in volumes)


def test_env_example_has_no_real_secrets() -> None:
    values: dict[str, str] = {}
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        values[key] = value
    assert SECRET_ENV_KEYS <= set(values)
    for key in SECRET_ENV_KEYS:
        assert values[key] in {"", "change-me"}, f"{key} must be a placeholder"
    for key, value in values.items():
        if any(word in key for word in ("SECRET", "PASSWORD", "TOKEN")):
            assert value in {"", "change-me"}, f"{key} must be a placeholder"


def test_test_override_binds_ports_to_loopback_only() -> None:
    services = _services(TEST_COMPOSE)
    expected = {
        "pgbouncer": ["6432"],
        "redis": ["6379"],
        "rabbitmq": ["5672"],
        "minio": ["9000"],
        "nginx": ["8080", "8090"],
    }
    assert set(services) == set(expected) | BACKEND_SERVICES
    for name, host_ports in expected.items():
        ports = services[name]["ports"]
        assert ports, f"{name} must publish a port for local tests"
        assert len(ports) == len(host_ports), f"{name} ports {ports} != {host_ports}"
        for port, host_port in zip(ports, host_ports):
            assert str(port).startswith(f"127.0.0.1:{host_port}:"), (
                f"{name} port {port} must bind 127.0.0.1:{host_port}"
            )
    # postgres itself stays private; tests connect through pgbouncer.
    assert "postgres" not in services
    # The test Redis is passwordless, so backend containers must not keep the base credentials.
    for name in BACKEND_SERVICES:
        service = services[name]
        assert not service.get("ports"), f"{name} must not publish ports in test override"
        assert _env(service).get("REDIS_URL") == "redis://redis:6379/0"

def test_clamav_pgbouncer_nginx_wiring() -> None:
    services = _services(MAIN_COMPOSE)
    assert {"app", "data"} <= set(services["clamav"]["networks"])
    assert services["clamav"]["healthcheck"]["test"] == ["CMD", "/usr/local/bin/clamdcheck.sh"]
    pg = services["pgbouncer"]
    assert _env(pg)["LISTEN_PORT"] == "6432"
    assert "-p 6432" in " ".join(str(part) for part in pg["healthcheck"]["test"])
    nginx_conf = (COMPOSE_DIR.parent / "nginx" / "nginx.conf").read_text(encoding="utf-8")
    assert "location /api/" in nginx_conf
    assert "proxy_pass http://api:8000;" in nginx_conf
    assert "location = /readyz" in nginx_conf
    assert "X-Forwarded-For $remote_addr;" in nginx_conf
    assert "TRUSTED_PROXIES" in _env(_services(MAIN_COMPOSE)["api"])
    assert "172.16.0.0/12" in _env(_services(MAIN_COMPOSE)["api"])["TRUSTED_PROXIES"]
    api_health = " ".join(str(part) for part in services["api"]["healthcheck"]["test"])
    assert "/readyz" in api_health
    nginx_health = " ".join(str(part) for part in services["nginx"]["healthcheck"]["test"])
    assert "/readyz" in nginx_health
    test_pg = _services(TEST_COMPOSE)["pgbouncer"]
    assert test_pg["ports"] == ["127.0.0.1:6432:6432"]
    api_env = _env(_services(MAIN_COMPOSE)["api"])
    assert api_env.get("PLATFORM_ADMIN_BOOTSTRAP_TOKEN") is not None
    assert "PLATFORM_ADMIN_BOOTSTRAP_TOKEN" not in _env(services["worker-orch"])
    dockerfile = (REPO_ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "http://127.0.0.1:8000/healthz" in dockerfile


def test_every_service_restarts_and_rotates_logs() -> None:
    services = _services(MAIN_COMPOSE)
    for name, service in services.items():
        assert service.get("restart") == "unless-stopped", f"{name} must restart on failure"
        logging = service.get("logging") or {}
        options = logging.get("options") or {}
        assert options.get("max-size"), f"{name} must cap log size"
        assert options.get("max-file"), f"{name} must cap log files"
    render = services["worker-render"]
    assert render.get("mem_limit") and render.get("cpus"), "render worker needs resource limits"


def test_nginx_removes_unsigned_upload_route_and_restricts_proxy_reads() -> None:
    nginx_conf = (COMPOSE_DIR.parent / "nginx" / "nginx.conf").read_text(encoding="utf-8")
    assert "location /upload/" not in nginx_conf
    assert "if ($request_method !~ ^(POST|PUT)$)" in nginx_conf
    assert "return 403;" in nginx_conf
