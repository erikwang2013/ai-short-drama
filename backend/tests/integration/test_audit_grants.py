# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Integration tests verifying 0003 audit_log grants and widened quota precision."""

import uuid
from decimal import Decimal
from types import ModuleType

from sqlalchemy import text


def test_app_rls_audit_log_privileges(app_db: ModuleType) -> None:
    expected = {"SELECT": True, "INSERT": True, "UPDATE": False, "DELETE": False}
    with app_db.engine.connect() as conn:
        for privilege, allowed in expected.items():
            value = conn.execute(
                text("SELECT has_table_privilege('app_rls', 'erik_audit_log', :p)"),
                {"p": privilege},
            ).scalar_one()
            assert value is allowed, privilege


def test_quota_usage_accepts_values_above_old_precision(app_db: ModuleType) -> None:
    with app_db.engine.connect() as conn:
        columns = conn.execute(
            text(
                "SELECT column_name, data_type, numeric_precision, numeric_scale "
                "FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = 'erik_quota_usage' "
                "AND column_name IN ('used', 'limit_value') ORDER BY column_name"
            )
        ).all()
        assert [
            (row.column_name, row.data_type, row.numeric_precision, row.numeric_scale)
            for row in columns
        ] == [
            ("limit_value", "numeric", 20, 2),
            ("used", "numeric", 20, 2),
        ]

    tenant_id = uuid.uuid4()
    insert_used = Decimal("1234567890123.45")
    insert_limit = Decimal("9876543210987.65")
    update_used = Decimal("123456789012345678.90")
    with app_db.engine.connect() as conn:
        trans = conn.begin()
        try:
            conn.execute(
                text(
                    "INSERT INTO erik_tenant (id, name, type, plan_code) "
                    "VALUES (:id, :name, 'personal', 'personal_free')"
                ),
                {"id": tenant_id, "name": f"quota-precision-{tenant_id.hex}"},
            )
            conn.execute(
                text(
                    "INSERT INTO erik_quota_usage "
                    "(tenant_id, metric, period_start, used, limit_value) "
                    "VALUES (:tid, 'shots_month', DATE '2026-12-01', :used, :limit)"
                ),
                {"tid": tenant_id, "used": insert_used, "limit": insert_limit},
            )
            row = conn.execute(
                text(
                    "SELECT used, limit_value FROM erik_quota_usage "
                    "WHERE tenant_id = :tid AND metric = 'shots_month'"
                ),
                {"tid": tenant_id},
            ).one()
            assert Decimal(str(row.used)) == insert_used
            assert Decimal(str(row.limit_value)) == insert_limit
            conn.execute(
                text(
                    "UPDATE erik_quota_usage SET used = :used "
                    "WHERE tenant_id = :tid AND metric = 'shots_month'"
                ),
                {"tid": tenant_id, "used": update_used},
            )
            updated = conn.execute(
                text(
                    "SELECT used FROM erik_quota_usage "
                    "WHERE tenant_id = :tid AND metric = 'shots_month'"
                ),
                {"tid": tenant_id},
            ).scalar_one()
            assert Decimal(str(updated)) == update_used
        finally:
            trans.rollback()
