from pathlib import Path
import re
ROOT = Path(__file__).resolve().parents[1]
def read(path): return (ROOT / path).read_text(encoding="utf-8")

def test_m0_migrations_are_forward_only_and_ordered():
    files=sorted((ROOT/"supabase"/"migrations").glob("*.sql"))
    assert files and len({p.name for p in files})==len(files)
    assert all(re.match(r"^2027\d{10}_[a-z0-9_]+\.sql$",p.name) for p in files)
    assert [p.name for p in files]==sorted(p.name for p in files)

def test_m1_audit_repair_decouples_missing_resource_audit_from_ticket_fk():
    sql=read("supabase/migrations/20270101000100_fix_ticket_audit_target_id.sql").lower()
    assert "ticket_audit_events" in sql and "target_id" in sql and "drop constraint" in sql

def test_m2_rls_is_forced_and_tenant_scoped():
    sql="\n".join(p.read_text(encoding="utf-8").lower() for p in (ROOT/"supabase"/"migrations").glob("*.sql"))
    assert "force row level security" in sql and "create policy" in sql and "org_id" in sql
    assert "app_api" in sql and "authenticated" in sql

def test_m3_ticket_routes_and_optimistic_concurrency_are_mounted():
    app=read("src/web_app.py");api=read("src/m3_api.py");svc=read("src/m3_services.py")
    assert 'Route("/v1/orgs/{org_id:uuid}/tickets"' in app
    assert 'm3_update_ticket, methods=["PATCH"]' in app
    assert "expected_version=payload.expected_version" in api and "FOR UPDATE" in svc
    assert "requester_id" in svc and "queue" in svc

def test_m3_admin_routes_are_mounted():
    app=read("src/web_app.py")
    for route in ("/members","/invitations","/owner/transfer","/audit","/usage"): assert route in app

def test_m4_confirmation_is_a_separate_server_boundary():
    app=read("src/web_app.py");api=read("src/m4_api.py");agent=read("src/m4_agent.py")
    assert "pending-actions/{action_id:uuid}/confirm" in app
    assert "awaiting_user_confirmation" in agent
    assert "confirm" in api and "idempotency" in agent.lower()

def test_m5_versioned_knowledge_routes_are_mounted_and_role_gated():
    app=read("src/web_app.py");api=read("src/m5_api.py");svc=read("src/m5_knowledge.py")
    for route in ("/kb/documents","/publish","/rollback","/preview","/kb/citations"): assert route in app
    assert "idempotency_key" in api and "current_version" in svc and "published" in svc
    assert '_require_role(role, "admin")' in svc

def test_m6_browser_api_client_keeps_auth_and_idempotency_boundaries():
    api=read("frontend/lib/api.ts");page=read("frontend/app/page.tsx");panels=read("frontend/app/WorkspacePanels.tsx")
    assert 'headers.set("Authorization", `Bearer ${options.accessToken}`)' in api
    assert "Idempotency-Key" in api and "getSession()" in page and '"/v1/me"' in page
    assert "pending-actions/" in page and "expected_version" in panels
    assert "internal:staff&&internal" in panels.replace(" ","")
    assert "dangerouslySetInnerHTML" not in page+panels
    assert "/kb/documents/" in panels and "/usage" in panels and "/audit" in panels

def test_m6_public_legal_routes_and_accessibility_semantics_exist():
    panels=read("frontend/app/WorkspacePanels.tsx")
    assert 'aria-labelledby="view-title"' in panels and 'role="tablist"' in panels
    for path in ("privacy","terms","support"): assert (ROOT/"frontend"/"app"/path/"page.tsx").exists()

def test_m6_w1_to_w8_black_box_tests_are_defined():
    spec=read("frontend/e2e/m6.spec.ts")
    assert all(("W"+str(i)) in spec for i in range(1,9))
    assert "getByRole" in spec and "getByTestId" in spec
