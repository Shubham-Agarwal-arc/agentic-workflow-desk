"""M7 retention, export and delayed-deletion acceptance tests."""
from __future__ import annotations
import os, secrets, uuid
from datetime import datetime, timezone
from urllib.parse import urlparse
import pytest
psycopg=pytest.importorskip("psycopg")
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from src.m3_services import ServiceError
from src.m7_lifecycle import LifecycleService
from src.tenant_db import TenantConnectionPool

def _database_url():
    value=os.getenv("AWD_TEST_DATABASE_URL","").strip()
    if not value: pytest.skip("AWD_TEST_DATABASE_URL is required for M7 PostgreSQL acceptance")
    if urlparse(value).hostname not in {"localhost","127.0.0.1","::1"}:
        pytest.fail("M7 tests refuse to connect to a non-loopback database")
    return value

def test_m7_export_authorization_delayed_deletion_and_worker_purge():
    admin_url=_database_url(); suffix=uuid.uuid4().hex[:12]
    org_id,worker_org_id=uuid.uuid4(),uuid.uuid4()
    owner_id,admin_id,requester_id,worker_owner_id=[uuid.uuid4() for _ in range(4)]
    app_password,worker_password=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
    with psycopg.connect(admin_url,autocommit=True) as admin:
        admin.execute(sql.SQL("ALTER ROLE app_api PASSWORD {}").format(sql.Literal(app_password)))
        admin.execute(sql.SQL("ALTER ROLE app_worker PASSWORD {}").format(sql.Literal(worker_password)))
    pool=TenantConnectionPool(make_conninfo(admin_url,user="app_api",password=app_password),
                              min_size=1,max_size=4,sslmode="disable")
    service=LifecycleService(pool)
    try:
        with psycopg.connect(admin_url,row_factory=dict_row) as admin:
            users=((owner_id,f"m7-owner-{suffix}@example.test"),
                   (admin_id,f"m7-admin-{suffix}@example.test"),
                   (requester_id,f"m7-requester-{suffix}@example.test"),
                   (worker_owner_id,f"m7-worker-owner-{suffix}@example.test"))
            for user_id,email in users:
                admin.execute("""INSERT INTO auth.users
                  (id,aud,role,email,email_confirmed_at,created_at,updated_at)
                  VALUES (%s,'authenticated','authenticated',%s,now(),now(),now())""",(user_id,email))
            admin.execute("""INSERT INTO public.organizations(id,name,slug)
              VALUES (%s,'M7 Alpha',%s),(%s,'M7 Worker',%s)""",
              (org_id,f"m7-alpha-{suffix}",worker_org_id,f"m7-worker-{suffix}"))
            admin.cursor().executemany("""INSERT INTO public.memberships(org_id,user_id,role,status)
              VALUES (%s,%s,%s,'active')""",
              [(org_id,owner_id,"owner"),(org_id,admin_id,"admin"),
               (org_id,requester_id,"requester"),(worker_org_id,worker_owner_id,"owner")])
            admin.execute("""INSERT INTO public.tickets
              (org_id,number,requester_id,title,description)
              VALUES (%s,701,%s,'M7 retained ticket','Requester deletion must preserve this ticket.')""",
              (org_id,requester_id))
            admin.execute("""INSERT INTO public.email_outbox
              (org_id,to_user_id,to_email,template,payload)
              VALUES (%s,%s,%s,'ticket_created','{"ticket_number":701}'::jsonb)""",
              (org_id,requester_id,f"m7-requester-{suffix}@example.test"))
            admin.execute("""INSERT INTO public.invitations
              (org_id,email,role,token_hash,expires_at)
              VALUES (%s,'new@example.test','requester',%s,now()+interval '7 days')""",
              (org_id,secrets.token_hex(32)))
        exported=service.export_organization(admin_id,org_id)
        assert exported["organization"]["name"]=="M7 Alpha"
        assert exported["row_count"]>=3
        assert "token_hash" not in exported["datasets"]["invitations"][0]
        with pytest.raises(ServiceError) as denied:
            service.export_organization(requester_id,org_id)
        assert denied.value.status==403

        with pytest.raises(ServiceError) as owner_block:
            service.request_account_deletion(owner_id)
        assert owner_block.value.status == 409

        account=service.request_account_deletion(requester_id)
        assert account["status"]=="pending"
        scheduled=account["scheduled_for"]
        if isinstance(scheduled,str): scheduled=datetime.fromisoformat(scheduled.replace("Z","+00:00"))
        assert scheduled>datetime.now(timezone.utc)
        assert service.cancel_account_deletion(requester_id)["status"]=="cancelled"

        with pytest.raises(ServiceError) as mismatch:
            service.request_organization_deletion(owner_id,org_id,confirmation_name="wrong")
        assert mismatch.value.status==409
        pending=service.request_organization_deletion(owner_id,org_id,confirmation_name="M7 Alpha")
        assert pending["status"]=="pending"
        assert service.cancel_organization_deletion(owner_id,org_id)["status"]=="cancelled"

        with psycopg.connect(make_conninfo(admin_url,user="app_worker",password=worker_password),
                             row_factory=dict_row) as worker:
            purged=worker.execute("SELECT * FROM app_worker.purge_expired_data()").fetchone()
            assert purged["conversations_deleted"]>=0
            assert purged["audit_events_deleted"]>=0
            assert purged["email_outbox_deleted"]>=0
            removed_email=worker.execute("DELETE FROM public.email_outbox WHERE to_user_id=%s RETURNING id",(requester_id,)).fetchone()
            assert removed_email is not None
            due=service.request_organization_deletion(worker_owner_id,worker_org_id,
                                                       confirmation_name="M7 Worker")
            worker.execute("""UPDATE public.data_lifecycle_requests
              SET scheduled_for=now()-interval '1 minute', created_at=now()-interval '2 minutes' WHERE id=%s""",(uuid.UUID(due["id"]),))
            assert worker.execute("SELECT app_worker.delete_due_organizations() AS count").fetchone()["count"]==1
        with psycopg.connect(admin_url,row_factory=dict_row) as admin:
            admin.execute("DELETE FROM auth.users WHERE id=%s",(requester_id,))
            retained=admin.execute("SELECT requester_id FROM public.tickets WHERE org_id=%s AND number=701",(org_id,)).fetchone()
            assert retained["requester_id"] is None
            assert admin.execute("SELECT 1 FROM public.organizations WHERE id=%s",
                                 (worker_org_id,)).fetchone() is None
            completed=admin.execute("SELECT status FROM public.data_lifecycle_requests WHERE id=%s",
                                    (uuid.UUID(due["id"]),)).fetchone()
            assert completed["status"]=="completed"
    finally:
        pool.close()
        try:
            with psycopg.connect(admin_url) as admin:
                admin.execute("DELETE FROM public.organizations WHERE id IN (%s,%s)",(org_id,worker_org_id))
                admin.execute("DELETE FROM auth.users WHERE id IN (%s,%s,%s,%s)",
                              (owner_id,admin_id,requester_id,worker_owner_id))
        except Exception:
            pass
