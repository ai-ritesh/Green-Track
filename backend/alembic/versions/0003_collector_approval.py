"""Add admin workspaces and collector approval requests."""

from alembic import op

revision = "0003_collector_approval"
down_revision = "0002_shared_accounts"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE accounts
            ADD COLUMN workspace_name varchar(120),
            ADD COLUMN join_code varchar(16) UNIQUE,
            ADD COLUMN legacy_inventory_access boolean NOT NULL DEFAULT false
    """)
    op.execute("""
        UPDATE accounts SET workspace_name = display_name,
            join_code = upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 16)),
            legacy_inventory_access = true
        WHERE role = 'ADMIN'
    """)
    op.execute("""
        ALTER TABLE accounts ADD CONSTRAINT admin_workspace_fields CHECK (
            (role = 'ADMIN' AND workspace_name IS NOT NULL AND join_code IS NOT NULL)
            OR (role <> 'ADMIN' AND workspace_name IS NULL AND join_code IS NULL
                AND NOT legacy_inventory_access)
        )
    """)
    op.execute("ALTER TABLE zones ADD COLUMN owner_id uuid REFERENCES accounts(id)")
    op.execute("CREATE INDEX zones_owner_idx ON zones(owner_id)")
    op.execute("""
        CREATE TABLE collector_memberships (
            collector_id uuid PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
            admin_id uuid NOT NULL REFERENCES accounts(id),
            status varchar(8) NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPROVED', 'DECLINED')),
            requested_at timestamptz NOT NULL DEFAULT now(),
            decided_at timestamptz,
            CHECK (collector_id <> admin_id),
            CHECK ((status = 'PENDING') = (decided_at IS NULL))
        )
    """)
    op.execute("CREATE INDEX collector_memberships_admin_idx ON collector_memberships(admin_id, requested_at DESC)")


def downgrade():
    op.drop_table("collector_memberships")
    op.drop_column("zones", "owner_id")
    op.drop_constraint("admin_workspace_fields", "accounts", type_="check")
    for column in ("legacy_inventory_access", "join_code", "workspace_name"):
        op.drop_column("accounts", column)
