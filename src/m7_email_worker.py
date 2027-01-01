"""M7 transactional email outbox worker (Resend-compatible API)."""
from __future__ import annotations
import html, json, os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

def _render_message(template: str, payload: dict, *, frontend_base_url: str = ""):
    if template == "ticket_created":
        number=html.escape(str(payload.get("ticket_number","unknown")))
        subject=f"Support ticket #{number} created"
        text=f"Your support ticket #{number} has been created."
        body=f"<p>Your support ticket <strong>#{number}</strong> has been created.</p>"
    elif template == "ticket_updated":
        number=html.escape(str(payload.get("ticket_number","unknown")))
        status=html.escape(str(payload.get("status","updated")))
        subject=f"Support ticket #{number} updated"
        text=f"Your support ticket #{number} is now {status}."
        body=f"<p>Your support ticket <strong>#{number}</strong> is now {status}.</p>"
    elif template == "ticket_comment":
        number=html.escape(str(payload.get("ticket_number","unknown")))
        subject=f"New reply on support ticket #{number}"
        text=f"There is a new reply on support ticket #{number}."
        body=f"<p>There is a new reply on support ticket <strong>#{number}</strong>.</p>"
    elif template == "invitation":
        token=payload.get("token")
        if not isinstance(token,str) or not token: raise ValueError("invitation_token_missing")
        if not frontend_base_url: raise ValueError("invitation_url_not_configured")
        role=html.escape(str(payload.get("role","member")))
        url=frontend_base_url.rstrip("/")+"/invitations/accept?token="+quote(token,safe="")
        subject="You have been invited to Agentic Workflow Desk"
        text=f"You have been invited as {role}. Accept your invitation: {url}"
        body=f'<p>You have been invited as <strong>{role}</strong>.</p><p><a href="{html.escape(url,quote=True)}">Accept invitation</a></p>'
    else:
        raise ValueError("unsupported_email_template")
    return subject,body,text

def _send_email(to_email,subject,body_html,body_text,*,api_key,from_email,api_url):
    payload={"from":from_email,"to":[to_email],"subject":subject,"html":body_html,"text":body_text}
    req=Request(api_url,data=json.dumps(payload).encode(),method="POST",
      headers={"Authorization":f"Bearer {api_key}","Content-Type":"application/json","Accept":"application/json"})
    try:
        with urlopen(req,timeout=10) as response:
            if not 200<=response.status<300: raise RuntimeError("email_provider_unexpected_status")
    except HTTPError as error: raise RuntimeError(f"email_provider_http_{error.code}") from error
    except (URLError,TimeoutError,OSError) as error: raise RuntimeError("email_provider_unavailable") from error

def run_email_worker(database_url: str | None=None)->dict[str,int]:
    import psycopg
    from psycopg.rows import dict_row
    database_url=database_url or os.getenv("M7_WORKER_DATABASE_URL","").strip()
    api_key=os.getenv("EMAIL_API_KEY","").strip()
    from_email=os.getenv("EMAIL_FROM","").strip()
    if not database_url: raise RuntimeError("M7_WORKER_DATABASE_URL must be configured")
    if not api_key or not from_email: return {"emails_sent":0,"emails_failed":0,"emails_skipped":1}
    api_url=os.getenv("EMAIL_API_URL","https://api.resend.com/emails").strip()
    frontend=os.getenv("FRONTEND_BASE_URL","").strip()
    counts={"emails_sent":0,"emails_failed":0,"emails_skipped":0}
    with psycopg.connect(database_url,row_factory=dict_row) as conn:
        rows=conn.execute("""SELECT id,to_email,template,payload,attempts
          FROM public.email_outbox WHERE sent_at IS NULL AND failed_at IS NULL AND next_attempt_at<=now()
          ORDER BY created_at,id LIMIT 50 FOR UPDATE SKIP LOCKED""").fetchall()
        for row in rows:
            attempt=row["attempts"]+1
            try:
                subject,body_html,body_text=_render_message(row["template"],row["payload"],frontend_base_url=frontend)
                _send_email(row["to_email"],subject,body_html,body_text,api_key=api_key,from_email=from_email,api_url=api_url)
            except (RuntimeError,ValueError) as error:
                delay=min(21600,60*(2**min(attempt,8)))
                conn.execute("""UPDATE public.email_outbox SET attempts=%s,last_error_code=%s,
                  failed_at=CASE WHEN %s>=10 THEN now() ELSE NULL END,
                  next_attempt_at=now()+make_interval(secs=>%s) WHERE id=%s""",
                  (attempt,str(error)[:80],attempt,delay,row["id"]))
                counts["emails_failed"]+=1
            else:
                conn.execute("""UPDATE public.email_outbox SET attempts=%s,sent_at=now(),
                  last_error_code=NULL,failed_at=NULL WHERE id=%s""",(attempt,row["id"]))
                counts["emails_sent"]+=1
    return counts
