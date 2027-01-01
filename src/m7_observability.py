"""M7 security response headers and low-cardinality Prometheus metrics."""
from __future__ import annotations
import hmac, os, threading, time
from collections import Counter, defaultdict
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse
_lock=threading.Lock()
_counts: Counter[tuple[str,str,str]]=Counter()
_duration: dict[tuple[str,str,str],float]=defaultdict(float)

class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self,request:Request,call_next):
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["X-Frame-Options"]="DENY"
        response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"]="default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        response.headers["Cache-Control"]="no-store"
        if request.url.scheme=="https":
            response.headers["Strict-Transport-Security"]="max-age=31536000; includeSubDomains"
        return response

class MetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self,request:Request,call_next):
        started=time.perf_counter()
        try: response=await call_next(request)
        except Exception:
            _record(request.method,getattr(request.scope.get("route"),"path","unmatched"),500,time.perf_counter()-started)
            raise
        _record(request.method,getattr(request.scope.get("route"),"path","unmatched"),response.status_code,time.perf_counter()-started)
        return response

def _record(method,route,status,duration):
    key=(method,route,str(status))
    with _lock:
        _counts[key]+=1
        _duration[key]+=duration

def reset_metrics_for_tests():
    with _lock:
        _counts.clear(); _duration.clear()

async def metrics_endpoint(request:Request)->PlainTextResponse:
    configured=os.getenv("M7_METRICS_TOKEN","").strip()
    if not configured: return PlainTextResponse("metrics unavailable\n",status_code=404)
    scheme,sep,supplied=request.headers.get("authorization","").partition(" ")
    if scheme.lower()!="bearer" or not sep or not hmac.compare_digest(supplied,configured):
        return PlainTextResponse("unauthorized\n",status_code=401)
    with _lock: snapshot=[(key,count,_duration[key]) for key,count in _counts.items()]
    lines=[]
    for (method,route,status),count,total in sorted(snapshot):
        safe=route.replace("\\","\\\\").replace('"','\\"')
        labels=f'method="{method}",route="{safe}",status="{status}"'
        lines.extend((f"awd_http_requests_total{{{labels}}} {count}",
          f"awd_http_request_duration_seconds_sum{{{labels}}} {total:.6f}",
          f"awd_http_request_duration_seconds_count{{{labels}}} {count}"))
    return PlainTextResponse("\n".join(lines)+"\n",media_type="text/plain; version=0.0.4; charset=utf-8")
