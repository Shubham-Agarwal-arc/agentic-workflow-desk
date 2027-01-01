"""M7 authorized export and delayed account/organization lifecycle services."""
from __future__ import annotations
from typing import Any
from uuid import UUID
from src.m3_services import ServiceError,_audit,_json,_membership,_require_role
from src.tenant_db import TenantConnectionPool

class LifecycleService:
    EXPORT_TABLES=("memberships","invitations","conversations","messages","pending_actions",
      "tickets","ticket_comments","kb_documents","kb_document_versions","kb_chunks",
      "idempotency_keys","audit_events","usage_daily","email_outbox")
    MAX_EXPORT_ROWS=100000
    def __init__(self,pool:TenantConnectionPool): self.pool=pool

    def export_organization(self,user_id:UUID,org_id:UUID,*,request_id:str|None=None)->dict[str,Any]:
        with self.pool.transaction(user_id,org_id) as conn:
            _require_role(_membership(conn,user_id,org_id),"admin")
            org=conn.execute("""SELECT id,name,slug,settings,created_at,updated_at
              FROM public.organizations WHERE id=%s AND deleted_at IS NULL""",(org_id,)).fetchone()
            if org is None: raise ServiceError("not_found","Organization not found.",404)
            datasets={}; total=0
            for table in self.EXPORT_TABLES:
                rows=conn.execute(f"""SELECT to_jsonb(t)-ARRAY['embedding','token_hash']::text[] AS item
                  FROM public.{table} t WHERE org_id=%s LIMIT %s""",
                  (org_id,self.MAX_EXPORT_ROWS+1)).fetchall()
                if len(rows)>self.MAX_EXPORT_ROWS:
                    raise ServiceError("export_too_large","Export exceeds the synchronous safety limit; contact support for a managed export.",413)
                datasets[table]=[r["item"] for r in rows]; total+=len(rows)
                if total>self.MAX_EXPORT_ROWS:
                    raise ServiceError("export_too_large","Export exceeds the synchronous safety limit; contact support for a managed export.",413)
            _audit(conn,org_id,user_id,"organization.exported","organization",str(org_id),request_id)
            return {"schema_version":1,"organization":_json(org),"exported_by":str(user_id),
                    "row_count":total,"datasets":datasets}

    def request_account_deletion(self,user_id:UUID)->dict[str,Any]:
        with self.pool.transaction(user_id,None) as conn:
            memberships=conn.execute("SELECT * FROM app.list_my_memberships()").fetchall()
            if any(r["role"]=="owner" and r["status"]=="active" for r in memberships):
                raise ServiceError("owner_transfer_required","Transfer ownership or schedule deletion of each owned organization before requesting account deletion.",409)
            existing=conn.execute("""SELECT id,status,scheduled_for FROM public.data_lifecycle_requests
              WHERE kind='account_delete' AND requester_id=%s AND status IN ('pending','processing')
              ORDER BY created_at DESC LIMIT 1""",(user_id,)).fetchone()
            if existing: return _json(existing)
            row=conn.execute("""INSERT INTO public.data_lifecycle_requests
              (kind,requester_id,target_user_id,scheduled_for)
              VALUES ('account_delete',%s,%s,now()+interval '7 days')
              RETURNING id,status,scheduled_for""",(user_id,user_id)).fetchone()
            return _json(row)

    def cancel_account_deletion(self,user_id:UUID)->dict[str,Any]:
        with self.pool.transaction(user_id,None) as conn:
            row=conn.execute("""UPDATE public.data_lifecycle_requests
              SET status='cancelled',updated_at=now()
              WHERE kind='account_delete' AND requester_id=%s AND status='pending'
              RETURNING id,status,scheduled_for""",(user_id,)).fetchone()
            if row is None: raise ServiceError("not_found","Pending account deletion request not found.",404)
            return _json(row)

    def request_organization_deletion(self,user_id:UUID,org_id:UUID,*,confirmation_name:str,
                                      request_id:str|None=None)->dict[str,Any]:
        name=confirmation_name.strip() if isinstance(confirmation_name,str) else ""
        if not name: raise ServiceError("validation_error","Organization name confirmation is required.",422)
        with self.pool.transaction(user_id,org_id) as conn:
            _require_role(_membership(conn,user_id,org_id),"owner")
            org=conn.execute("SELECT name,deleted_at FROM public.organizations WHERE id=%s FOR UPDATE",(org_id,)).fetchone()
            if org is None or org["deleted_at"] is not None: raise ServiceError("not_found","Organization not found.",404)
            if name!=org["name"]: raise ServiceError("confirmation_mismatch","Organization name does not match.",409)
            existing=conn.execute("""SELECT id,status,scheduled_for FROM public.data_lifecycle_requests
              WHERE kind='organization_delete' AND org_id=%s AND status IN ('pending','processing')
              ORDER BY created_at DESC LIMIT 1""",(org_id,)).fetchone()
            if existing: return _json(existing)
            row=conn.execute("""INSERT INTO public.data_lifecycle_requests
              (kind,org_id,requester_id,confirmation_name,scheduled_for)
              VALUES ('organization_delete',%s,%s,%s,now()+interval '7 days')
              RETURNING id,status,scheduled_for""",(org_id,user_id,org["name"])).fetchone()
            conn.execute("UPDATE public.organizations SET deleted_at=now(),updated_at=now() WHERE id=%s",(org_id,))
            _audit(conn,org_id,user_id,"organization.deletion.scheduled","organization",str(org_id),request_id)
            return _json(row)

    def cancel_organization_deletion(self,user_id:UUID,org_id:UUID)->dict[str,Any]:
        with self.pool.transaction(user_id,org_id) as conn:
            _require_role(_membership(conn,user_id,org_id),"owner")
            row=conn.execute("""UPDATE public.data_lifecycle_requests SET status='cancelled',updated_at=now()
              WHERE kind='organization_delete' AND org_id=%s AND requester_id=%s AND status='pending'
              RETURNING id,status,scheduled_for""",(org_id,user_id)).fetchone()
            if row is None: raise ServiceError("not_found","Pending organization deletion request not found.",404)
            conn.execute("UPDATE public.organizations SET deleted_at=NULL,updated_at=now() WHERE id=%s",(org_id,))
            return _json(row)
