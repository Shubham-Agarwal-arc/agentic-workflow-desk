from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient
from src.m7_observability import MetricsMiddleware,SecurityHeadersMiddleware,metrics_endpoint,reset_metrics_for_tests

async def home(_:Request): return JSONResponse({"ok":True})

def test_security_headers_and_authenticated_metrics(monkeypatch):
    reset_metrics_for_tests()
    monkeypatch.setenv("M7_METRICS_TOKEN","test-secret")
    app=Starlette(routes=[Route("/",home),Route("/internal/metrics",metrics_endpoint)])
    app.add_middleware(MetricsMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    client=TestClient(app)
    response=client.get("/")
    assert response.status_code==200
    assert response.headers["x-content-type-options"]=="nosniff"
    assert response.headers["x-frame-options"]=="DENY"
    assert response.headers["cache-control"]=="no-store"
    assert client.get("/internal/metrics").status_code==401
    metrics=client.get("/internal/metrics",headers={"Authorization":"Bearer test-secret"})
    assert metrics.status_code==200
    assert "awd_http_requests_total" in metrics.text
    assert "test-secret" not in metrics.text
