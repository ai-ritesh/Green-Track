"""Enforce bin code uniqueness within each workspace."""

from alembic import op
import sqlalchemy as sa

revision = "0004_workspace_bin_codes"
down_revision = "0003_collector_approval"
branch_labels = depends_on = None


def upgrade():
    op.add_column("bins", sa.Column("workspace_owner_id", sa.Uuid(), nullable=True))
    op.execute("""
        UPDATE bins SET workspace_owner_id = zones.owner_id
        FROM zones WHERE zones.id = bins.zone_id AND zones.owner_id IS NOT NULL
    """)
    op.execute("""
        CREATE FUNCTION set_bin_workspace_owner() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            SELECT owner_id INTO NEW.workspace_owner_id FROM zones WHERE id = NEW.zone_id;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER bin_workspace_owner BEFORE INSERT OR UPDATE OF zone_id ON bins
        FOR EACH ROW EXECUTE FUNCTION set_bin_workspace_owner()
    """)
    # Legacy inventory shares the unowned namespace. Partial indexes also work on older PostgreSQL.
    op.execute("""
        CREATE UNIQUE INDEX bins_workspace_code_unique ON bins(workspace_owner_id, bin_code)
        WHERE workspace_owner_id IS NOT NULL
    """)
    op.execute("""
        CREATE UNIQUE INDEX bins_legacy_code_unique ON bins(bin_code) WHERE workspace_owner_id IS NULL
    """)
    op.drop_constraint("bins_bin_code_key", "bins", type_="unique")


def downgrade():
    # Refuse downgrade if separate workspaces have since registered matching codes.
    op.create_unique_constraint("bins_bin_code_key", "bins", ["bin_code"])
    op.drop_index("bins_legacy_code_unique", table_name="bins")
    op.drop_index("bins_workspace_code_unique", table_name="bins")
    op.execute("DROP TRIGGER bin_workspace_owner ON bins")
    op.execute("DROP FUNCTION set_bin_workspace_owner()")
    op.drop_column("bins", "workspace_owner_id")
