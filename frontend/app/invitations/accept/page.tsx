"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import { ApiError, apiRequest, newIdempotencyKey } from "@/lib/api";
import { supabase } from "@/lib/supabase";

export default function AcceptInvitationPage() {
  const [token, setToken] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [email, setEmail] = useState("");
  const [notice, setNotice] = useState("");
  const [state, setState] = useState<"waiting" | "accepting" | "accepted" | "error">("waiting");
  const attempted = useRef(false);

  useEffect(() => {
    setToken(new URLSearchParams(window.location.search).get("token") ?? "");
    supabase.auth.getSession().then(({ data }) => {
      setSession(data.session);
      setSessionReady(true);
    }).catch(() => setSessionReady(true));
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      setSession(nextSession);
      setSessionReady(true);
    });
    return () => subscription.unsubscribe();
  }, []);

  useEffect(() => {
    if (!session || !token || attempted.current) return;
    attempted.current = true;
    setState("accepting");
    apiRequest<{ org_id?: string }>("/v1/invitations/accept", {
      accessToken: session.access_token,
      method: "POST",
      body: { token },
      idempotencyKey: newIdempotencyKey(),
    }).then(() => setState("accepted"))
      .catch((error: unknown) => {
        setNotice(error instanceof ApiError ? error.message : "The invitation could not be accepted. Try again.");
        setState("error");
      });
  }, [session, token]);

  async function signIn(event: FormEvent) {
    event.preventDefault();
    setNotice("");
    const { error } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { emailRedirectTo: window.location.href },
    });
    setNotice(error ? "We could not send a sign-in link. Check the address and try again."
      : "Check your email for a secure sign-in link. It will return here to finish accepting the invitation.");
  }

  if (!sessionReady || state === "accepting") {
    return <main className="auth-shell"><section className="auth-card" aria-live="polite">
      <div className="mark">WD</div><p className="eyebrow">AGENTIC WORKSPACE</p>
      <h1>{state === "accepting" ? "Accepting your invitation…" : "Checking your session…"}</h1>
      <p className="muted">Please keep this page open.</p><div className="loading-bar" />
    </section></main>;
  }

  if (!token) {
    return <main className="auth-shell"><section className="auth-card">
      <div className="mark">WD</div><p className="eyebrow">INVITATION</p>
      <h1>Invitation link<br /><span>is incomplete.</span></h1>
      <p className="muted">Open the full invitation link from your email, or ask the workspace owner to send another invitation.</p>
      <a className="button-link" href="/">Return to workspace</a>
    </section></main>;
  }

  if (state === "accepted") {
    return <main className="auth-shell"><section className="auth-card" aria-live="polite">
      <div className="mark">WD</div><p className="eyebrow">INVITATION ACCEPTED</p>
      <h1>You’re in.<br /><span>Welcome aboard.</span></h1>
      <p className="muted">Your workspace membership is active.</p>
      <a className="button-link" href="/">Open workspace</a>
    </section></main>;
  }

  if (!session) {
    return <main className="auth-shell"><section className="auth-card">
      <div className="mark">WD</div><p className="eyebrow">INVITATION</p>
      <h1>Join your<br /><span>workspace.</span></h1>
      <p className="muted">Sign in with the email address that received this invitation. We’ll return you here after verification.</p>
      <form onSubmit={signIn} className="auth-form">
        <label htmlFor="invitation-email">Work email</label>
        <input id="invitation-email" type="email" autoComplete="email" required value={email}
          onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" />
        <button type="submit">Send secure sign-in link <span>→</span></button>
      </form>
      {notice && <p className="notice" role="status">{notice}</p>}
    </section></main>;
  }

  return <main className="auth-shell"><section className="auth-card" aria-live="polite">
    <div className="mark">WD</div><p className="eyebrow">INVITATION</p>
    <h1>Couldn’t accept<br /><span>this invitation.</span></h1>
    <p className="muted">{notice || "The invitation could not be accepted."}</p>
    <a className="button-link" href="/">Return to workspace</a>
  </section></main>;
}
