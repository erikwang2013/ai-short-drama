# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Import boundary guardrails: import-linter run, contract config and rule behaviour."""

import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import grimp

BACKEND_DIR = Path(__file__).resolve().parents[2]
PYPROJECT = BACKEND_DIR / "pyproject.toml"

REQUIRED_IGNORED_IMPORTS = {
    "app.modules.v1.auth.service -> app.modules.v1.tenant.models",
    "app.modules.v1.tenant.service -> app.modules.v1.auth.models",
}


def _config() -> dict[str, Any]:
    with PYPROJECT.open("rb") as fh:
        data = tomllib.load(fh)
    return data


def _importlinter() -> dict[str, Any]:
    section = _config()["tool"]["importlinter"]
    assert isinstance(section, dict)
    return section


def _contracts() -> list[dict[str, Any]]:
    contracts = _importlinter()["contracts"]
    assert isinstance(contracts, list)
    return contracts


def _contract_of_type(type_name: str) -> dict[str, Any]:
    matches = [c for c in _contracts() if c.get("type") == type_name]
    assert len(matches) == 1, f"expected one {type_name!r} contract, got {matches}"
    return matches[0]


def test_lint_imports_exits_zero() -> None:
    lint_imports = Path(sys.executable).with_name("lint-imports")
    result = subprocess.run(
        [str(lint_imports), "--no-cache", "--no-logo"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "BROKEN" not in result.stdout


def test_importlinter_uses_app_root_and_external_packages() -> None:
    section = _importlinter()
    assert section["root_packages"] == ["app"]
    assert section["include_external_packages"] is True


def test_cross_module_models_contract_is_configured() -> None:
    section = _importlinter()
    contract_types = section["contract_types"]
    assert any(
        entry.startswith("module_models_private: ")
        and entry.endswith(".ModuleModelsContract")
        for entry in contract_types
    )
    contract = _contract_of_type("module_models_private")
    assert contract["module_pattern"] == "app.modules.v1.*"
    assert set(contract["ignored_imports"]) == REQUIRED_IGNORED_IMPORTS
    # Exceptions self-expire: fixing the debt makes the unmatched ignore fail.
    assert contract["unmatched_ignored_imports_alerting"] == "error"


def test_providers_must_not_import_modules_contract_is_configured() -> None:
    providers = [
        c
        for c in _contracts()
        if c.get("source_modules") == ["app.providers"]
        and c.get("forbidden_modules") == ["app.modules"]
    ]
    assert len(providers) == 1, f"expected one providers contract, got {providers}"
    # import-linter fails loudly on missing modules, so the placeholder must exist.
    assert (BACKEND_DIR / "app" / "providers" / "__init__.py").exists()


def test_modules_must_not_import_vendor_sdks_contract_is_configured() -> None:
    sdk_contracts = [
        c
        for c in _contracts()
        if c.get("source_modules") == ["app.modules"]
        and {"boto3", "botocore"} <= set(c.get("forbidden_modules", []))
    ]
    assert len(sdk_contracts) == 1, f"expected one vendor SDK contract, got {sdk_contracts}"
    # Indirect imports are allowed so modules can use core.storage as the SDK boundary.
    assert sdk_contracts[0]["allow_indirect_imports"] is True


def _check_contract(graph: grimp.ImportGraph) -> Any:
    from scripts.importlinter_contracts import ModuleModelsContract

    contract = ModuleModelsContract(
        name="modules do not import other modules' models",
        session_options={"root_packages": ["app"], "include_external_packages": False},
        contract_options={"module_pattern": "app.modules.v1.*", "ignored_imports": []},
    )
    return contract.check(graph, verbose=False)


def _synthetic_graph() -> grimp.ImportGraph:
    graph = grimp.ImportGraph()
    for name in (
        "app",
        "app.core",
        "app.core.audit",
        "app.modules",
        "app.modules.v1",
        "app.modules.v1.auth",
        "app.modules.v1.auth.models",
        "app.modules.v1.auth.service",
        "app.modules.v1.tenant",
        "app.modules.v1.tenant.models",
        "app.modules.v1.tenant.service",
    ):
        graph.add_module(name)
    return graph


def _import(graph: grimp.ImportGraph, importer: str, imported: str, line: int) -> None:
    graph.add_import(
        importer=importer,
        imported=imported,
        line_number=line,
        line_contents=f"from {imported} import something",
    )


def test_module_models_contract_allows_same_module_and_external_importers() -> None:
    graph = _synthetic_graph()
    _import(graph, "app.modules.v1.auth.service", "app.modules.v1.auth.models", 1)
    _import(graph, "app.modules.v1.tenant.service", "app.modules.v1.tenant.models", 2)
    _import(graph, "app.core.audit", "app.modules.v1.tenant.models", 3)
    check = _check_contract(graph)
    assert check.kept is True


def test_module_models_contract_catches_cross_module_models_import() -> None:
    graph = _synthetic_graph()
    _import(graph, "app.modules.v1.auth.service", "app.modules.v1.tenant.models", 4)
    check = _check_contract(graph)
    assert check.kept is False
    links = check.metadata["illegal_imports"]
    assert [(link["importer"], link["imported"]) for link in links] == [
        ("app.modules.v1.auth.service", "app.modules.v1.tenant.models")
    ]
