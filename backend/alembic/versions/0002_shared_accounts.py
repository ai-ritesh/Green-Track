"""Shared accounts, sessions, bin inventory, and check-ins."""

from alembic import op

revision = "0002_shared_accounts"
down_revision = "0001_enable_postgis"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE accounts (
            id uuid PRIMARY KEY, email varchar(254) UNIQUE NOT NULL,
            display_name varchar(80) NOT NULL, password_hash text NOT NULL,
            role varchar(12) NOT NULL CHECK (role IN ('CITIZEN', 'ADMIN', 'COLLECTOR')),
            CHECK (email = lower(email))
        )
    """)
    op.execute("""
        CREATE TABLE web_sessions (
            id uuid PRIMARY KEY, token_hash varchar(64) UNIQUE NOT NULL,
            account_id uuid REFERENCES accounts(id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX web_sessions_expiry_idx ON web_sessions(expires_at)")
    op.execute("""
        CREATE TABLE auth_limits (
            key varchar(64) PRIMARY KEY, window_start timestamptz NOT NULL,
            attempts integer NOT NULL
        )
    """)
    op.execute("CREATE INDEX auth_limits_window_idx ON auth_limits(window_start)")
    op.execute("""
        CREATE TABLE zones (
            id uuid PRIMARY KEY, name varchar(120) NOT NULL,
            description varchar(1000), status varchar(12) NOT NULL DEFAULT 'ACTIVE',
            center jsonb
        )
    """)
    op.execute("""
        CREATE TABLE bins (
            id uuid PRIMARY KEY, bin_code varchar(80) UNIQUE NOT NULL,
            zone_id uuid NOT NULL REFERENCES zones(id), category_code varchar(16) NOT NULL,
            capacity_litres double precision NOT NULL CHECK (capacity_litres > 0),
            location jsonb NOT NULL, status varchar(16) NOT NULL DEFAULT 'ACTIVE',
            qr_token varchar(64) UNIQUE NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE check_ins (
            id uuid PRIMARY KEY, actor_id uuid NOT NULL, account_id uuid REFERENCES accounts(id) ON DELETE CASCADE,
            bin_id uuid NOT NULL REFERENCES bins(id), bin_code varchar(80) NOT NULL,
            accepted_at timestamptz NOT NULL DEFAULT now(), declared_category_code varchar(16),
            idempotency_key varchar(128) NOT NULL, UNIQUE (actor_id, idempotency_key)
        )
    """)
    op.execute("CREATE INDEX check_ins_history_idx ON check_ins(account_id, accepted_at DESC)")
    op.execute("CREATE INDEX check_ins_cooldown_idx ON check_ins(actor_id, bin_id, accepted_at DESC)")


def downgrade():
    for table in ("check_ins", "bins", "zones", "auth_limits", "web_sessions", "accounts"):
        op.drop_table(table)
