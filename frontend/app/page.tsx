"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Session } from "@supabase/supabase-js";
import { ApiError, apiRequest, newIdempotencyKey } from "@/lib/api";
import { supabase } from "@/lib/supabase";

type Membership = {
  org_id: string;
  name: string;
  slug: string;
  role: "requester" | "agent" | "admin" | "owner";
  status: "active" | "suspended";
};
type MeResponse = { user_id: string; memberships: Membership[] };
type WorkspaceResponse = { org_id: string; name: string; slug: string; role: "owner" };

export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [membershipLoading, setMembershipLoading] = useState(false);
  const [email, setEmail] = useState("");
  const [notice, setNotice] = useState("");
  const [messages, setMessages] = useState<{ role: "user" | "assistant"; content: string }[]>([]);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [workspaceName, setWorkspaceName] = useState("");
  const [workspaceSlug, setWorkspaceSlug] = useState("");
  const [creatingWorkspace, setCreatingWorkspace] = useState(false);
  const apiConfigured = Boolean(process.env.NEXT_PUBLIC_API_URL);
  const activeMembership = memberships.find((item) => item.org_id === selectedOrgId)
    ?? memberships.find((item) => item.status === "active");

  useEffect(() => {
    let alive = true;
    supabase.auth.getSession().then(({ data, error }) => {
      if (!alive) return;
      if (error) setNotice("Your sign-in session could not be restored. Please sign in again.");
      setSession(data.session);
      setSessionReady(true);
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next);
      setMessages([]);
      setMemberships([]);
      setSelectedOrgId("");
      if (!next) setNotice("");
    });
    return () => {
      alive = false;
      listener.subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (!session || !apiConfigured) {
      setMemberships([]);
      setMembershipLoading(false);
      return;
    }
    let alive = true;
    setMembershipLoading(true);
    apiRequest<MeResponse>("/v1/me", { accessToken: session.access_token, method: "GET" })
      .then((data) => {
        if (!alive) return;
        const active = data.memberships.filter((item) => item.status === "active");
        setMemberships(active);
        setSelectedOrgId((current) =>
          active.some((item) => item.org_id === current) ? current : (active[0]?.org_id ?? ""));
      })
      .catch((error: unknown) => {
        if (!alive) return;
        setNotice(error instanceof ApiError ? error.message : "Could not load your workspaces.");
      })
      .finally(() => {
        if (alive) setMembershipLoading(false);
      });
    return () => { alive = false; };
  }, [session, apiConfigured]);

  async function signIn(event: FormEvent) {
    event.preventDefault();
    setNotice("");
    const { error } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { emailRedirectTo: window.location.origin },
    });
    setNotice(error ? "We could not send a sign-in link. Check the address and try again." : "Check your email for a secure sign-in link.");
  }

  async function createWorkspace(event: FormEvent) {
    event.preventDefault();
    if (!session || creatingWorkspace) return;
    setCreatingWorkspace(true);
    setNotice("");
    try {
      const result = await apiRequest<WorkspaceResponse>("/v1/orgs", {
        accessToken: session.access_token,
        method: "POST",
        body: { name: workspaceName.trim(), slug: workspaceSlug.trim().toLowerCase() },
        idempotencyKey: newIdempotencyKey(),
      });
      const membership: Membership = { ...result, status: "active" };
      setMemberships((current) => [...current, membership]);
      setSelectedOrgId(result.org_id);
      setWorkspaceName("");
      setWorkspaceSlug("");
      setNotice("Workspace created.");
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "Workspace creation failed. Please try again.");
    } finally {
      setCreatingWorkspace(false);
    }
  }

  async function sendMessage(event: FormEvent) {
    event.preventDefault();
    const text = prompt.trim();
    if (!text || !session || busy) return;
    const api = process.env.NEXT_PUBLIC_API_URL;
    if (!api) {
      setNotice("The API endpoint has not been configured yet.");
      return;
    }
    setPrompt("");
    setMessages((current) => [...current, { role: "user", content: text }]);
    setBusy(true);
    setNotice("");
    try {
      const response = await fetch(api.replace(/\/$/, "") + "/api/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${session.access_token}`,
        },
        body: JSON.stringify({ message: text }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error("The assistant could not complete that request.");
      setMessages((current) => [...current, { role: "assistant", content: String(data.answer ?? "No response returned.") }]);
    } catch {
      setMessages((current) => [...current, {
        role: "assistant",
        content: "The request could not be completed. Please retry shortly.",
      }]);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    await supabase.auth.signOut();
    setMessages([]);
    setNotice("You have been signed out.");
  }

  if (!sessionReady) {
    return <main className="auth-shell"><section className="auth-card" aria-live="polite">
      <div className="mark">WD</div><p className="eyebrow">AGENTIC WORKSPACE</p>
      <h1>Restoring your<br /><span>workspace…</span></h1>
      <p className="muted">Checking your secure sign-in session.</p>
      <div className="loading-bar" />
    </section></main>;
  }

  if (!session) {
    return (
      <main className="auth-shell">
        <section className="auth-card">
          <div className="mark">WD</div>
          <p className="eyebrow">AGENTIC WORKSPACE</p>
          <h1>Your IT desk,<br /><span>ready to help.</span></h1>
          <p className="muted">Sign in with a secure email link to access your support workspace.</p>
          <form onSubmit={signIn} className="auth-form">
            <label htmlFor="email">Work email</label>
            <input id="email" type="email" autoComplete="email" required value={email}
              onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" />
            <button type="submit">Send sign-in link <span>→</span></button>
          </form>
          {notice && <p className="notice" role="status">{notice}</p>}
          <p className="footnote">Protected by Supabase Auth · Your account controls your workspace access</p>
        </section>
      </main>
    );
  }

  if (!apiConfigured) {
    return <main className="auth-shell"><section className="auth-card">
      <div className="mark">WD</div><p className="eyebrow">WORKSPACE SETUP</p>
      <h1>API setup<br /><span>required.</span></h1>
      <p className="muted">The frontend is signed in, but NEXT_PUBLIC_API_URL is not configured. Ask your workspace administrator to complete the deployment configuration.</p>
      <button className="secondary-button" onClick={signOut}>Sign out</button>
    </section></main>;
  }

  if (membershipLoading) {
    return <main className="auth-shell"><section className="auth-card" aria-live="polite">
      <div className="mark">WD</div><p className="eyebrow">WORKSPACE</p>
      <h1>Loading your<br /><span>workspaces…</span></h1><div className="loading-bar" />
    </section></main>;
  }

  if (!activeMembership) {
    return <main className="auth-shell">
      <section className="auth-card onboarding-card">
        <div className="mark">WD</div><p className="eyebrow">FIRST-TIME SETUP</p>
        <h1>Create your<br /><span>workspace.</span></h1>
        <p className="muted">Your workspace keeps conversations, tickets and knowledge securely separated from other organizations.</p>
        <form onSubmit={createWorkspace} className="auth-form">
          <label htmlFor="workspace-name">Workspace name</label>
          <input id="workspace-name" required minLength={1} maxLength={120} value={workspaceName}
            onChange={(event) => {
              const value = event.target.value;
              setWorkspaceName(value);
              setWorkspaceSlug(value.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 63));
            }} placeholder="Acme Support" />
          <label htmlFor="workspace-slug">Workspace URL slug</label>
          <input id="workspace-slug" required pattern="[a-z0-9]+(-[a-z0-9]+)*" minLength={2} maxLength={63}
            value={workspaceSlug} onChange={(event) => setWorkspaceSlug(event.target.value.toLowerCase())}
            placeholder="acme-support" />
          <button type="submit" disabled={creatingWorkspace || !workspaceName.trim() || workspaceSlug.length < 2}>
            {creatingWorkspace ? "Creating…" : "Create workspace"} <span>→</span>
          </button>
        </form>
        {notice && <p className="notice" role="status">{notice}</p>}
        <button className="signout" onClick={signOut}>Sign out</button>
      </section>
    </main>;
  }

  return (
    <main className="desk">
      <aside className="sidebar">
        <div className="brand"><div className="mark small">WD</div><div><b>Workflow Desk</b><small>AI SUPPORT WORKSPACE</small></div></div>
        <label className="side-label" htmlFor="workspace-switcher">WORKSPACE</label>
        <select id="workspace-switcher" className="workspace-switcher" value={activeMembership.org_id}
          onChange={(event) => { setSelectedOrgId(event.target.value); setMessages([]); }}>
          {memberships.map((item) => <option key={item.org_id} value={item.org_id}>{item.name}</option>)}
        </select>
        <div className="side-label nav-heading">YOUR DESK</div>
        <div className="nav-item active" aria-current="page"><span>✳</span> Assistant</div>
        <p className="nav-hint">Tickets, knowledge and administration are coming in the next M6 delivery slices.</p>
        <div className="side-bottom">
          <div className="user-chip"><div className="avatar">{session.user.email?.[0]?.toUpperCase() ?? "U"}</div><div><b>{session.user.email}</b><small>{activeMembership.role} · signed in</small></div></div>
          <button className="signout" onClick={signOut}>Sign out</button>
        </div>
      </aside>
      <section className="main-panel">
        <header className="topbar"><div><p className="eyebrow">{activeMembership.name.toUpperCase()} / ASSISTANT</p><h2>How can I help today?</h2></div><div className="status"><i /> {apiConfigured ? "API connected" : "API setup required"}</div></header>
        <div className="conversation">
          {messages.length === 0 ? (
            <div className="welcome">
              <div className="welcome-icon">✳</div>
              <h1>What can we solve?</h1>
              <p>Ask about IT policies, troubleshoot an issue, or explicitly ask me to create or check a support ticket.</p>
              <div className="suggestions">
                {["I can’t connect to the office VPN", "How do I request software access?", "Create a ticket: my laptop won’t start"].map((item) =>
                  <button key={item} onClick={() => setPrompt(item)}>{item}<span>↗</span></button>
                )}
              </div>
            </div>
          ) : (
            <div className="messages">
              {messages.map((message, index) => <article className={`message ${message.role}`} key={index}>
                <div className="message-avatar">{message.role === "assistant" ? "✳" : (session.user.email?.[0]?.toUpperCase() ?? "U")}</div>
                <div><div className="message-role">{message.role === "assistant" ? "WORKFLOW ASSISTANT" : "YOU"}</div><p>{message.content}</p></div>
              </article>)}
              {busy && <div className="thinking" role="status"><span /><span /><span /> Thinking</div>}
            </div>
          )}
        </div>
        <form className="composer" onSubmit={sendMessage}>
          <textarea aria-label="Message the assistant" value={prompt} onChange={(event) => setPrompt(event.target.value)}
            onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void sendMessage(event as unknown as FormEvent); } }}
            placeholder="Describe an issue or ask a question..." rows={2} maxLength={4000} />
          <div className="composer-footer"><span>AI responses can be imperfect. Avoid sharing passwords or sensitive information.</span>
            <button type="submit" disabled={!prompt.trim() || busy}>{busy ? "Working…" : "Send"} <span>↑</span></button></div>
        </form>
        {notice && <p className="toast" role="status">{notice}</p>}
      </section>
    </main>
  );
}
