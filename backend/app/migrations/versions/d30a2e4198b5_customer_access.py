"""Invitation-linked customer access. Existing customers remain unprovisioned."""
from alembic import op
import sqlalchemy as sa

revision = "d30a2e4198b5"
down_revision = "c2f91d3087a4"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("\nCREATE TABLE customer_portal_accounts (\n\tid UUID NOT NULL, \n\torganization_id UUID NOT NULL, \n\tcustomer_id UUID NOT NULL, \n\tusername VARCHAR(64), \n\tpassword_hash VARCHAR(255), \n\trecovery_code_hash VARCHAR(64), \n\trecovery_email VARCHAR(320), \n\trecovery_email_verified_at TIMESTAMP WITH TIME ZONE, \n\tstatus VARCHAR(20) NOT NULL, \n\tgeneration INTEGER NOT NULL, \n\tcreated_by_user_id UUID NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_portal_account_customer FOREIGN KEY(customer_id, organization_id) REFERENCES customers (id, organization_id), \n\tCONSTRAINT fk_portal_account_creator FOREIGN KEY(created_by_user_id, organization_id) REFERENCES users (id, organization_id), \n\tCONSTRAINT uq_portal_account_scope UNIQUE (id, organization_id), \n\tCONSTRAINT uq_portal_customer_account UNIQUE (customer_id, organization_id), \n\tCONSTRAINT uq_portal_username UNIQUE (organization_id, username), \n\tCONSTRAINT ck_portal_account_state CHECK (status IN ('INVITED','ACTIVE','DISABLED') AND generation > 0), \n\tCONSTRAINT ck_portal_account_credentials CHECK (status <> 'ACTIVE' OR (username IS NOT NULL AND password_hash IS NOT NULL AND recovery_code_hash IS NOT NULL)), \n\tCONSTRAINT ck_portal_verified_email CHECK ((recovery_email IS NULL) = (recovery_email_verified_at IS NULL))\n)\n\n")
    op.execute('\nCREATE TABLE customer_portal_sessions (\n\tid UUID NOT NULL, \n\torganization_id UUID NOT NULL, \n\taccount_id UUID NOT NULL, \n\tgeneration INTEGER NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_portal_session_account FOREIGN KEY(account_id, organization_id) REFERENCES customer_portal_accounts (id, organization_id), \n\tCONSTRAINT ck_portal_session_generation CHECK (generation > 0)\n)\n\n')
    op.execute('CREATE INDEX ix_customer_portal_sessions_account_id ON customer_portal_sessions (account_id)')
    op.execute('CREATE INDEX ix_customer_portal_sessions_expires_at ON customer_portal_sessions (expires_at)')
    op.execute("\nCREATE TABLE customer_portal_challenges (\n\tid UUID NOT NULL, \n\torganization_id UUID NOT NULL, \n\taccount_id UUID NOT NULL, \n\tkind VARCHAR(30) NOT NULL, \n\tstatus VARCHAR(20) NOT NULL, \n\tgeneration INTEGER NOT NULL, \n\ttoken_hash VARCHAR(64) NOT NULL, \n\temail_target VARCHAR(320), \n\trequested_by_user_id UUID, \n\tapproved_by_user_id UUID, \n\treason VARCHAR(500), \n\texpires_at TIMESTAMP WITH TIME ZONE NOT NULL, \n\tconsumed_at TIMESTAMP WITH TIME ZONE, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_portal_challenge_account FOREIGN KEY(account_id, organization_id) REFERENCES customer_portal_accounts (id, organization_id), \n\tCONSTRAINT fk_portal_challenge_requester FOREIGN KEY(requested_by_user_id, organization_id) REFERENCES users (id, organization_id), \n\tCONSTRAINT fk_portal_challenge_approver FOREIGN KEY(approved_by_user_id, organization_id) REFERENCES users (id, organization_id), \n\tCONSTRAINT ck_portal_challenge_kind CHECK (kind IN ('ACTIVATE','REMOTE_RECOVERY','IN_PERSON_RECOVERY','EMAIL_VERIFY','EMAIL_RESET')), \n\tCONSTRAINT ck_portal_challenge_state CHECK (status IN ('PENDING_APPROVAL','APPROVED','CONSUMED','REVOKED') AND generation > 0), \n\tCONSTRAINT ck_portal_recovery_approval CHECK (kind NOT IN ('REMOTE_RECOVERY','IN_PERSON_RECOVERY') OR status NOT IN ('APPROVED','CONSUMED') OR approved_by_user_id IS NOT NULL), \n\tCONSTRAINT uq_portal_challenge_secret UNIQUE (token_hash)\n)\n\n")
    op.execute('CREATE INDEX ix_customer_portal_challenges_account_id ON customer_portal_challenges (account_id)')
    op.execute("CREATE INDEX ix_portal_pending_recovery ON customer_portal_challenges (organization_id, created_at) WHERE kind = 'REMOTE_RECOVERY' AND status = 'PENDING_APPROVAL'")

    op.execute("ALTER TABLE configuration_audit_events ADD COLUMN actor_customer_account_id UUID")
    op.execute("ALTER TABLE configuration_audit_events ADD CONSTRAINT fk_audit_customer_actor FOREIGN KEY(actor_customer_account_id,organization_id) REFERENCES customer_portal_accounts(id,organization_id)")
    op.execute("ALTER TABLE configuration_audit_events ADD CONSTRAINT ck_audit_actor_kind CHECK(actor_user_id IS NULL OR actor_customer_account_id IS NULL)")
    op.execute("""CREATE FUNCTION protect_customer_access_identity() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP='DELETE' THEN
            RAISE EXCEPTION 'Customer access identity is retained; disable access instead' USING ERRCODE='23514';
        END IF;
        IF (NEW.id,NEW.organization_id,NEW.customer_id,NEW.created_by_user_id,NEW.created_at)
            IS DISTINCT FROM (OLD.id,OLD.organization_id,OLD.customer_id,OLD.created_by_user_id,OLD.created_at)
            OR (OLD.username IS NOT NULL AND NEW.username IS DISTINCT FROM OLD.username)
            OR NEW.generation < OLD.generation THEN
            RAISE EXCEPTION 'Customer access identity cannot be replaced' USING ERRCODE='23514';
        END IF;
        IF (NEW.password_hash,NEW.recovery_code_hash,NEW.recovery_email,NEW.recovery_email_verified_at,NEW.status)
            IS DISTINCT FROM (OLD.password_hash,OLD.recovery_code_hash,OLD.recovery_email,OLD.recovery_email_verified_at,OLD.status)
            AND NEW.generation <= OLD.generation THEN
            RAISE EXCEPTION 'Credential changes must invalidate earlier sessions and challenges' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END $$""")
    op.execute("CREATE TRIGGER protect_customer_access_identity BEFORE UPDATE OR DELETE ON customer_portal_accounts FOR EACH ROW EXECUTE FUNCTION protect_customer_access_identity()")
    op.execute("""CREATE FUNCTION protect_customer_access_challenge() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF TG_OP='DELETE' THEN
            RAISE EXCEPTION 'Customer access challenge evidence is retained' USING ERRCODE='23514';
        END IF;
        IF OLD.status IN ('CONSUMED','REVOKED') OR
            (NEW.id,NEW.organization_id,NEW.account_id,NEW.kind,NEW.generation,NEW.token_hash,NEW.email_target,NEW.requested_by_user_id,NEW.expires_at,NEW.created_at)
            IS DISTINCT FROM (OLD.id,OLD.organization_id,OLD.account_id,OLD.kind,OLD.generation,OLD.token_hash,OLD.email_target,OLD.requested_by_user_id,OLD.expires_at,OLD.created_at)
            OR (OLD.status='APPROVED' AND NEW.status NOT IN ('CONSUMED','REVOKED'))
            OR (OLD.status='PENDING_APPROVAL' AND NEW.status NOT IN ('APPROVED','REVOKED'))
            OR (NEW.status='CONSUMED' AND NEW.consumed_at IS NULL) THEN
            RAISE EXCEPTION 'Invalid customer challenge transition' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END $$""")
    op.execute("CREATE TRIGGER protect_customer_access_challenge BEFORE UPDATE OR DELETE ON customer_portal_challenges FOR EACH ROW EXECUTE FUNCTION protect_customer_access_challenge()")
    op.execute("""CREATE FUNCTION retain_customer_access_audit() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF OLD.details->>'domain'='customer_access' THEN
            RAISE EXCEPTION 'Customer security audit is immutable' USING ERRCODE='23514';
        END IF;
        IF TG_OP='DELETE' THEN RETURN OLD; END IF;
        RETURN NEW;
    END $$""")
    op.execute("CREATE TRIGGER retain_customer_access_audit BEFORE UPDATE OR DELETE ON configuration_audit_events FOR EACH ROW EXECUTE FUNCTION retain_customer_access_audit()")
    op.execute("""CREATE FUNCTION revoke_inactive_customer_access() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF NEW.merged_into_customer_id IS NOT NULL AND EXISTS (
            SELECT 1 FROM customer_portal_accounts WHERE customer_id=NEW.id AND organization_id=NEW.organization_id
        ) THEN
            RAISE EXCEPTION 'A customer access identity cannot be merged into another person' USING ERRCODE='23514';
        END IF;
        IF NEW.status <> 'ACTIVE' AND NEW.status IS DISTINCT FROM OLD.status THEN
            UPDATE customer_portal_accounts SET status='DISABLED',generation=generation+1,updated_at=clock_timestamp()
                WHERE customer_id=NEW.id AND organization_id=NEW.organization_id;
            DELETE FROM customer_portal_sessions WHERE account_id IN (
                SELECT id FROM customer_portal_accounts WHERE customer_id=NEW.id AND organization_id=NEW.organization_id);
            UPDATE customer_portal_challenges SET status='REVOKED' WHERE status IN ('PENDING_APPROVAL','APPROVED')
                AND account_id IN (SELECT id FROM customer_portal_accounts WHERE customer_id=NEW.id AND organization_id=NEW.organization_id);
        END IF;
        RETURN NEW;
    END $$""")
    op.execute("CREATE TRIGGER revoke_inactive_customer_access BEFORE UPDATE ON customers FOR EACH ROW EXECUTE FUNCTION revoke_inactive_customer_access()")
    for code,name in (("CUSTOMER_ACCESS_MANAGE","Invite customers to portal"),("CUSTOMER_ACCESS_RECOVER","Recover and control customer access")):
        op.get_bind().execute(sa.text("""INSERT INTO permissions(id,code,name,module,status)
            VALUES(gen_random_uuid(),:code,:name,'CUSTOMER_ACCESS','ACTIVE') ON CONFLICT(code) DO NOTHING"""), {"code":code,"name":name})
    op.execute("""INSERT INTO roles(id,organization_id,code,name,role_type,status)
        VALUES(gen_random_uuid(),NULL,'PLATFORM_OWNER_CUSTOMER_ACCESS','Owner customer access controls','SYSTEM','ACTIVE')""")
    op.execute("""INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_CUSTOMER_ACCESS'
        AND p.code IN ('CUSTOMER_ACCESS_MANAGE','CUSTOMER_ACCESS_RECOVER')""")
    op.execute("""INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),o.id,u.id,r.id,'ACTIVE' FROM organizations o
        JOIN users u ON u.id=o.administrator_user_id AND u.organization_id=o.id CROSS JOIN roles r
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_CUSTOMER_ACCESS'""")


def downgrade():
    raise RuntimeError("Customer access audit must be retained. Use a forward fix or an isolated pre-upgrade restore.")

