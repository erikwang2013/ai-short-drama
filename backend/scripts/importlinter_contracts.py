# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Custom import-linter contracts for the backend architecture boundaries."""

from __future__ import annotations

from typing import Any

from grimp import ImportGraph
from importlinter import Contract, ContractCheck, fields, output
from importlinter.application import contract_utils
from importlinter.domain import helpers


class ModuleModelsContract(Contract):
    """Forbid direct imports of ``<module>.models`` from sibling modules.

    ``app.modules.v1.<module>/models.py`` belongs to its own module; crossing a
    module boundary goes through the owning module's service. Imports within the
    same module and from outside the matched module group (``app.core``,
    ``app.models``, ``app.workers``) are allowed. Only direct imports are checked
    so calling another module's service (which may use its own models) stays
    allowed.
    """

    type_name = "module_models_private"

    module_pattern = fields.ModuleExpressionField()
    models_module_name = fields.StringField(required=False, default="models")
    ignored_imports = fields.SetField(subfield=fields.ImportExpressionField(), required=False)
    unmatched_ignored_imports_alerting = fields.EnumField(
        contract_utils.AlertLevel, default=contract_utils.AlertLevel.ERROR
    )
    broken_contract_guidance = fields.TextField(required=False)

    def check(self, graph: ImportGraph, verbose: bool, **kwargs: Any) -> ContractCheck:
        import_removal = contract_utils.remove_ignored_imports_and_report(
            graph=graph,
            ignored_imports=self.ignored_imports,  # type: ignore[arg-type]
            unmatched_alerting=self.unmatched_ignored_imports_alerting,  # type: ignore[arg-type]
        )
        modules = helpers.module_expression_to_modules(
            graph, self.module_pattern  # type: ignore[arg-type]
        )
        module_names = sorted(module.name for module in modules)
        if not module_names:
            raise ValueError(f"The expression '{self.module_pattern}' did not match any modules.")

        illegal_imports: list[dict[str, Any]] = []
        for module_name in module_names:
            models_name = f"{module_name}.{self.models_module_name}"
            if models_name not in graph.modules:
                continue
            protected = {models_name} | set(graph.find_descendants(models_name))
            importers = graph.find_modules_that_directly_import(models_name, as_package=True)
            for importer in sorted(importers):
                owner = next(
                    (
                        candidate
                        for candidate in module_names
                        if importer == candidate or importer.startswith(f"{candidate}.")
                    ),
                    None,
                )
                if owner in (None, module_name):
                    continue
                imported_targets = graph.find_modules_directly_imported_by(importer) & protected
                for imported in sorted(imported_targets):
                    details = graph.get_import_details(importer=importer, imported=imported)
                    illegal_imports.append(
                        {
                            "importer": importer,
                            "imported": imported,
                            "line_numbers": tuple(
                                detail["line_number"] for detail in details
                            ),
                        }
                    )

        return ContractCheck(
            kept=not illegal_imports,
            warnings=list(import_removal.warnings),
            ignored_import_count=import_removal.ignored_import_count,
            metadata={"illegal_imports": illegal_imports},
        )

    def render_broken_contract(self, check: ContractCheck) -> None:
        illegal_imports: list[dict[str, Any]] = check.metadata["illegal_imports"]
        if illegal_imports:
            output.print_error("Cross-module imports of another module's models:", bold=False)
            output.new_line()
        for illegal_import in illegal_imports:
            line_numbers = ", ".join(map(str, illegal_import["line_numbers"]))
            output.print_error(
                f"- {illegal_import['importer']} -> {illegal_import['imported']}"
                f" (l.{line_numbers})",
                bold=False,
            )
            output.new_line()
        output.new_line()
        contract_utils.render_broken_contract_guidance(self.broken_contract_guidance)  # type: ignore[arg-type]
