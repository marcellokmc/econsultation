"""Row Level Security policies, application role grants, append-only stock ledger.

Revision ID: a1b2c3d4e5f6
Revises: e6dd8ca62588
Create Date: 2026-12-05

Every tenant-scoped table gets:
  - ENABLE + FORCE ROW LEVEL SECURITY
  - policy tenant_isolation: tenant_id = app.tenant_id (transaction-local setting)
The application connects as `asf_app` (not owner, NOBYPASSRLS) so policies always apply.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a1b2c3d4e5f6"
down_revision: str | Sequence[str] | None = "e6dd8ca62588"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TENANT_TABLES = [
    "ai_audit_logs",
    "ai_conversations",
    "ai_messages",
    "attendances",
    "corrective_actions",
    "customer_complaints",
    "customer_prices",
    "customers",
    "document_access_logs",
    "document_sequences",
    "document_versions",
    "documents",
    "employees",
    "energy_readings",
    "haccp_monitoring_records",
    "haccp_points",
    "inventory_count_lines",
    "inventory_counts",
    "invoice_lines",
    "invoices",
    "item_categories",
    "item_unit_conversions",
    "items",
    "lot_release_decisions",
    "machines",
    "maintenance_orders",
    "maintenance_part_usages",
    "maintenance_plans",
    "non_conformities",
    "notifications",
    "positions",
    "production_consumptions",
    "production_lines",
    "production_losses",
    "production_operators",
    "production_orders",
    "production_records",
    "purchase_order_lines",
    "purchase_orders",
    "qualifications",
    "quality_audits",
    "quality_check_results",
    "quality_checkpoints",
    "quality_checks",
    "quality_plans",
    "receipt_lines",
    "receipts",
    "recipe_lines",
    "recipe_versions",
    "recipes",
    "sales_order_lines",
    "sales_orders",
    "shipment_lines",
    "shipments",
    "sites",
    "stock_lots",
    "stock_movements",
    "suppliers",
    "sync_operations",
    "teams",
    "traceability_events",
    "training_participations",
    "trainings",
    "units",
    "warehouses",
    "waste_records",
]

TENANT_EXPR = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.execute(
        """
        DO $$ BEGIN
          IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'asf_app') THEN
            CREATE ROLE asf_app NOLOGIN NOBYPASSRLS;
          END IF;
        END $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO asf_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO asf_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO asf_app")
    # The ledger and audit journals are append-only for the application role.
    op.execute(
        "REVOKE UPDATE, DELETE ON stock_movements, audit_logs, traceability_events, "
        "lot_release_decisions, ai_audit_logs FROM asf_app"
    )
    op.execute("REVOKE ALL ON alembic_version FROM asf_app")

    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            f"USING (tenant_id = {TENANT_EXPR}) WITH CHECK (tenant_id = {TENANT_EXPR})"
        )

    # Defense in depth: forbid modification of ledger rows even by a mistaken owner session.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION forbid_ledger_mutation() RETURNS trigger AS $$
        BEGIN
          RAISE EXCEPTION 'stock_movements is append-only (use an adjustment movement)';
        END $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        "CREATE TRIGGER stock_movements_append_only BEFORE UPDATE OR DELETE ON stock_movements "
        "FOR EACH ROW EXECUTE FUNCTION forbid_ledger_mutation()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS stock_movements_append_only ON stock_movements")
    op.execute("DROP FUNCTION IF EXISTS forbid_ledger_mutation()")
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
