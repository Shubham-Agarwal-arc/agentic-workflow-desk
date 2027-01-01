"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Session } from "@supabase/supabase-js";
import { ApiError, apiRequest, newIdempotencyKey } from "@/lib/api";
import WorkspacePanels from "./WorkspacePanels";
import { supabase } from "@/lib/supabase";

type Membership = {
  org_id: string; name: string; slug: string;
  role: "requester" | "agent" | "admin" | "owner";
  status: "active" | "suspended";
};
type MeResponse = { user_id: string; memberships: Membership[] };
type WorkspaceResponse = { org_id: string; name: string; slug: string; role: "owner" };
type ConversationSummary = { id: string; title: string; created_at: string; updated_at: string };
type Citation = { id: string; title: string };
type ConversationMessage = { id: string; role: "user" | "assistant"; content: string; citations?: Citation[]; created_at?: string };
type ConversationDetail = ConversationSummary & { messages: ConversationMessage[] };
type PendingAction = { id: string; title?: string; expires_at: string; status?: string };
type MessageResponse = {
  conversation_id: string; user_message_id: string;
  assistant_message: ConversationMessage; answer: string;
  citations: Citation[]; pending_actions: PendingAction[]; replayed: boolean;
};
type CitationPassage = { id: string; document_id: string; title: string; version: number; ordinal: number; content: string };

export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  const [sessionReady, setSessionReady] = useState(false);
  const [memberships, setMemberships] = useState<Membership[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [membershipLoading, setMembershipLoading] = useState(false);
  const [email, setEmail] = useState("");
  const [notice, setNotice] = useState("");
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [workspaceName, setWorkspaceName] = useState("");
  const [workspaceSlug, setWorkspaceSlug] = useState("");
  const [creatingWorkspace, setCreatingWorkspace] = useState(false);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState("");
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [pendingActions, setPendingActions] = useState<PendingAction[]>([]);
  const [confirmingAction, setConfirmingAction] = useState("");
  const [passages, setPassages] = useState<Record<string, CitationPassage>>({});
  const [loadingCitation, setLoadingCitation] = useState("");
  const [activeView, setActiveView] = useState<"assistant" | "tickets" | "queue" | "knowledge" | "admin" | "account">("assistant");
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
      setSession(next); setMessages([]); setConversations([]); setConversationId("");
      setPendingActions([]); setPassages({}); setMemberships([]); setSelectedOrgId("");
      if (!next) setNotice("");
    });
    return () => { alive = false; listener.subscription.unsubscribe(); };
  }, []);

  useEffect(() => {
    if (!session || !apiConfigured) {
      setMemberships([]); setMembershipLoading(false); return;
    }
    let alive = true;
    setMembershipLoading(true);
    apiRequest<MeResponse>("/v1/me", { accessToken: session.access_token, method: "GET" })
      .then((data) => {
        if (!alive) return;
        const active = data.memberships.filter((item) => item.status === "active");
        setMemberships(active);
        setSelectedOrgId((current) => active.some((item) => item.org_id === current) ? current : (active[0]?.org_id ?? ""));
      })
      .catch((error: unknown) => { if (alive) setNotice(error instanceof ApiError ? error.message : "Could not load your workspaces."); })
      .finally(() => { if (alive) setMembershipLoading(false); });
    return () => { alive = false; };
  }, [session, apiConfigured]);

  useEffect(() => {
    if (!session || !activeMembership) return;
    let alive = true;
    setHistoryLoading(true);
    setConversations([]); setConversationId(""); setMessages([]); setPendingActions([]); setPassages({});
    apiRequest<{ items: ConversationSummary[]; next_cursor: string | null }>(
      `/v1/orgs/${activeMembership.org_id}/conversations?limit=50`,
      { accessToken: session.access_token, method: "GET" },
    ).then((data) => {
      if (!alive) return;
      setConversations(data.items);
      if (data.items[0]) setConversationId(data.items[0].id);
    }).catch((error: unknown) => {
      if (alive) setNotice(error instanceof ApiError ? error.message : "Conversation history could not be loaded.");
    }).finally(() => { if (alive) setHistoryLoading(false); });
    return () => { alive = false; };
  }, [session, activeMembership?.org_id]);

  useEffect(() => {
    if (!session || !activeMembership || !conversationId) {
      if (!conversationId) { setMessages([]); setPendingActions([]); }
      return;
    }
    let alive = true;
    setHistoryLoading(true); setPassages({}); setPendingActions([]);
    apiRequest<ConversationDetail>(
      `/v1/orgs/${activeMembership.org_id}/conversations/${conversationId}`,
      { accessToken: session.access_token, method: "GET" },
    ).then((data) => { if (alive) setMessages(data.messages ?? []); })
      .catch((error: unknown) => { if (alive) setNotice(error instanceof ApiError ? error.message : "Conversation could not be opened."); })
      .finally(() => { if (alive) setHistoryLoading(false); });
    return () => { alive = false; };
  }, [session, activeMembership?.org_id, conversationId]);

  async function signIn(event: FormEvent) {
    event.preventDefault(); setNotice("");
    const { error } = await supabase.auth.signInWithOtp({ email: email.trim(), options: { emailRedirectTo: window.location.origin } });
    setNotice(error ? "We could not send a sign-in link. Check the address and try again." : "Check your email for a secure sign-in link.");
  }

  async function createWorkspace(event: FormEvent) {
    event.preventDefault();
    if (!session || creatingWorkspace) return;
    setCreatingWorkspace(true); setNotice("");
    try {
      const result = await apiRequest<WorkspaceResponse>("/v1/orgs", {
        accessToken: session.access_token, method: "POST",
        body: { name: workspaceName.trim(), slug: workspaceSlug.trim().toLowerCase() },
        idempotencyKey: newIdempotencyKey(),
      });
      setMemberships((current) => [...current, { ...result, status: "active" }]);
      setSelectedOrgId(result.org_id); setWorkspaceName(""); setWorkspaceSlug(""); setNotice("Workspace created.");
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "Workspace creation failed. Please try again.");
    } finally { setCreatingWorkspace(false); }
  }

  async function startConversation() {
    if (!session || !activeMembership || busy) return;
    try {
      const created = await apiRequest<ConversationSummary>(`/v1/orgs/${activeMembership.org_id}/conversations`, {
        accessToken: session.access_token, method: "POST",
        body: { title: "New conversation" }, idempotencyKey: newIdempotencyKey(),
      });
      setConversations((current) => [created, ...current]);
      setConversationId(created.id); setMessages([]); setPendingActions([]); setPassages({}); setNotice("");
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "A conversation could not be created.");
    }
  }

  async function sendMessage(event: FormEvent) {
    event.preventDefault();
    const text = prompt.trim();
    if (!text || !session || !activeMembership || busy) return;
    setBusy(true); setNotice("");
    try {
      let activeConversationId = conversationId;
      if (!activeConversationId) {
        const created = await apiRequest<ConversationSummary>(`/v1/orgs/${activeMembership.org_id}/conversations`, {
          accessToken: session.access_token, method: "POST",
          body: { title: text.slice(0, 80) }, idempotencyKey: newIdempotencyKey(),
        });
        activeConversationId = created.id;
        setConversationId(created.id); setConversations((current) => [created, ...current]);
      }
      const result = await apiRequest<MessageResponse>(
        `/v1/orgs/${activeMembership.org_id}/conversations/${activeConversationId}/messages`,
        { accessToken: session.access_token, method: "POST", body: { content: text }, idempotencyKey: newIdempotencyKey() },
      );
      setMessages((current) => [
        ...current.filter((item) => item.id !== result.user_message_id),
        { id: result.user_message_id, role: "user", content: text },
        result.assistant_message,
      ]);
      setPendingActions(result.pending_actions ?? []);
      setPrompt("");
      setConversations((current) => current.map((item) => item.id === activeConversationId
        ? { ...item, title: item.title === "New conversation" ? text.slice(0, 80) : item.title, updated_at: new Date().toISOString() }
        : item));
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "The message could not be sent. Your text has been kept so you can retry.");
    } finally { setBusy(false); }
  }

  async function loadCitation(citation: Citation) {
    if (!session || !activeMembership || passages[citation.id]) return;
    setLoadingCitation(citation.id);
    try {
      const passage = await apiRequest<CitationPassage>(
        `/v1/orgs/${activeMembership.org_id}/kb/citations/${citation.id}`,
        { accessToken: session.access_token, method: "GET" },
      );
      setPassages((current) => ({ ...current, [citation.id]: passage }));
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "The source passage is unavailable.");
    } finally { setLoadingCitation(""); }
  }

  async function confirmAction(action: PendingAction) {
    if (!session || !activeMembership || confirmingAction) return;
    setConfirmingAction(action.id); setNotice("");
    try {
      await apiRequest(`/v1/orgs/${activeMembership.org_id}/pending-actions/${action.id}/confirm`, {
        accessToken: session.access_token, method: "POST",
      });
      setPendingActions((current) => current.filter((item) => item.id !== action.id));
      setNotice("The ticket action was confirmed.");
      const detail = await apiRequest<ConversationDetail>(
        `/v1/orgs/${activeMembership.org_id}/conversations/${conversationId}`,
        { accessToken: session.access_token, method: "GET" },
      );
      setMessages(detail.messages ?? []);
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "The action could not be confirmed. Refresh before trying again.");
    } finally { setConfirmingAction(""); }
  }

  async function signOut() {
    await supabase.auth.signOut();
    setMessages([]); setConversations([]); setConversationId(""); setPendingActions([]); setPassages({});
    setNotice("You have been signed out.");
  }

  if (!sessionReady) return <main className="auth-shell"><section className="auth-card" aria-live="polite">
    <div className="mark">WD</div><p className="eyebrow">AGENTIC WORKSPACE</p><h1>Restoring your<br /><span>workspace…</span></h1>
    <p className="muted">Checking your secure sign-in session.</p><div className="loading-bar" />
  </section></main>;

  if (!session) return <main className="auth-shell"><section className="auth-card">
    <div className="mark">WD</div><p className="eyebrow">AGENTIC WORKSPACE</p><h1>Your IT desk,<br /><span>ready to help.</span></h1>
    <p className="muted">Sign in with a secure email link to access your support workspace.</p>
    <form onSubmit={signIn} className="auth-form"><label htmlFor="email">Work email</label>
      <input id="email" type="email" autoComplete="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" />
      <button type="submit">Send sign-in link <span>→</span></button></form>
    {notice && <p className="notice" role="status">{notice}</p>}
    <p className="footnote">Protected by Supabase Auth · Your account controls your workspace access</p>
  </section></main>;

  if (!apiConfigured) return <main className="auth-shell"><section className="auth-card">
    <div className="mark">WD</div><p className="eyebrow">WORKSPACE SETUP</p><h1>API setup<br /><span>required.</span></h1>
    <p className="muted">The frontend is signed in, but NEXT_PUBLIC_API_URL is not configured. Ask your workspace administrator to complete the deployment configuration.</p>
    <button className="secondary-button" onClick={signOut}>Sign out</button>
  </section></main>;

  if (membershipLoading) return <main className="auth-shell"><section className="auth-card" aria-live="polite">
    <div className="mark">WD</div><p className="eyebrow">WORKSPACE</p><h1>Loading your<br /><span>workspaces…</span></h1><div className="loading-bar" />
  </section></main>;

  if (!activeMembership) return <main className="auth-shell"><section className="auth-card onboarding-card">
    <div className="mark">WD</div><p className="eyebrow">FIRST-TIME SETUP</p><h1>Create your<br /><span>workspace.</span></h1>
    <p className="muted">Your workspace keeps conversations, tickets and knowledge securely separated from other organizations.</p>
    <form onSubmit={createWorkspace} className="auth-form">
      <label htmlFor="workspace-name">Workspace name</label>
      <input id="workspace-name" required minLength={1} maxLength={120} value={workspaceName} onChange={(event) => {
        const value = event.target.value; setWorkspaceName(value);
        setWorkspaceSlug(value.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 63));
      }} placeholder="Acme Support" />
      <label htmlFor="workspace-slug">Workspace URL slug</label>
      <input id="workspace-slug" required pattern="[a-z0-9]+(-[a-z0-9]+)*" minLength={2} maxLength={63}
        value={workspaceSlug} onChange={(event) => setWorkspaceSlug(event.target.value.toLowerCase())} placeholder="acme-support" />
      <button type="submit" disabled={creatingWorkspace || !workspaceName.trim() || workspaceSlug.length < 2}>{creatingWorkspace ? "Creating…" : "Create workspace"} <span>→</span></button>
    </form>
    {notice && <p className="notice" role="status">{notice}</p>}<button className="signout" onClick={signOut}>Sign out</button>
  </section></main>;

  return <main className="desk">
    <aside className="sidebar">
      <div className="brand"><div className="mark small">WD</div><div><b>Workflow Desk</b><small>AI SUPPORT WORKSPACE</small></div></div>
      <label className="side-label" htmlFor="workspace-switcher">WORKSPACE</label>
      <select id="workspace-switcher" className="workspace-switcher" value={activeMembership.org_id}
        onChange={(event) => { setSelectedOrgId(event.target.value); setActiveView("assistant"); setConversations([]); setConversationId(""); setMessages([]); setPendingActions([]); setPassages({}); }}>
        {memberships.map((item) => <option key={item.org_id} value={item.org_id}>{item.name}</option>)}
      </select>
      <div className="side-label nav-heading">YOUR DESK</div>
      <nav aria-label="Workspace navigation" className="workspace-nav">
        <button aria-current={activeView==="assistant"?"page":undefined} onClick={()=>setActiveView("assistant")}>✳ Assistant</button>
        <button aria-current={activeView==="tickets"?"page":undefined} onClick={()=>setActiveView("tickets")}>▤ Tickets</button>
        {activeMembership.role!=="requester"&&<button aria-current={activeView==="queue"?"page":undefined} onClick={()=>setActiveView("queue")}>◷ Agent queue</button>}
        <button aria-current={activeView==="knowledge"?"page":undefined} onClick={()=>setActiveView("knowledge")}>⌕ Knowledge</button>
        {(activeMembership.role==="admin"||activeMembership.role==="owner")&&<button aria-current={activeView==="admin"?"page":undefined} onClick={()=>setActiveView("admin")}>⚙ Admin</button>}
        <button aria-current={activeView==="account"?"page":undefined} onClick={()=>setActiveView("account")}>◎ Account</button>
      </nav>
      <div className="history-head"><span className="side-label">RECENT CONVERSATIONS</span><button className="new-chat" onClick={startConversation} disabled={busy}>+ New</button></div>
      <div className="history-list">
        {historyLoading && conversations.length === 0 ? <p className="history-empty">Loading history…</p> :
          conversations.map((item) => <button key={item.id} className={item.id === conversationId ? "history-item selected" : "history-item"}
            onClick={() => setConversationId(item.id)}>{item.title || "Untitled conversation"}</button>)}
        {!historyLoading && conversations.length === 0 && <p className="history-empty">No saved conversations yet.</p>}
      </div>
      <div className="side-bottom"><div className="user-chip"><div className="avatar">{session.user.email?.[0]?.toUpperCase() ?? "U"}</div>
        <div><b>{session.user.email}</b><small>{activeMembership.role} · signed in</small></div></div>
        <button className="signout" onClick={signOut}>Sign out</button></div>
    </aside>
    <section className="main-panel">
      <nav aria-label="Workspace navigation" className="workspace-mobile-nav">
        <button aria-current={activeView==="assistant"?"page":undefined} onClick={()=>setActiveView("assistant")}>Assistant</button>
        <button aria-current={activeView==="tickets"?"page":undefined} onClick={()=>setActiveView("tickets")}>Tickets</button>
        {activeMembership.role!=="requester"&&<button aria-current={activeView==="queue"?"page":undefined} onClick={()=>setActiveView("queue")}>Agent queue</button>}
        <button aria-current={activeView==="knowledge"?"page":undefined} onClick={()=>setActiveView("knowledge")}>Knowledge</button>
        {(activeMembership.role==="admin"||activeMembership.role==="owner")&&<button aria-current={activeView==="admin"?"page":undefined} onClick={()=>setActiveView("admin")}>Admin</button>}
        <button aria-current={activeView==="account"?"page":undefined} onClick={()=>setActiveView("account")}>Account</button>
      </nav>
      {activeView==="assistant"?<>
      <header className="topbar"><div><p className="eyebrow">{activeMembership.name.toUpperCase()} / ASSISTANT</p><h2>How can I help today?</h2></div>
        <div className="status"><i /> API connected</div></header>
      <div className="conversation">
        {historyLoading && messages.length === 0 ? <p className="history-empty" role="status">Loading conversation…</p> :
          messages.length === 0 ? <div className="welcome"><div className="welcome-icon">✳</div><h1>What can we solve?</h1>
            <p>Ask about IT policies, troubleshoot an issue, or explicitly ask me to create or check a support ticket.</p>
            <div className="suggestions">{["I can’t connect to the office VPN", "How do I request software access?", "Create a ticket: my laptop won’t start"].map((item) =>
              <button key={item} onClick={() => setPrompt(item)}>{item}<span>↗</span></button>)}</div></div> :
          <div className="messages">{messages.map((message) => <article className={`message ${message.role}`} key={message.id}>
            <div className="message-avatar">{message.role === "assistant" ? "✳" : (session.user.email?.[0]?.toUpperCase() ?? "U")}</div>
            <div><div className="message-role">{message.role === "assistant" ? "WORKFLOW ASSISTANT" : "YOU"}</div><p>{message.content}</p>
              {message.role === "assistant" && message.citations && message.citations.length > 0 && <div className="citation-list">
                <span className="citation-label">SOURCES</span>{message.citations.map((citation) => <div className="citation" key={citation.id}>
                  <button onClick={() => void loadCitation(citation)} disabled={loadingCitation === citation.id}>
                    {loadingCitation === citation.id ? "Loading source…" : citation.title}</button>
                  {passages[citation.id] && <blockquote><small>Version {passages[citation.id].version} · Passage {passages[citation.id].ordinal}</small>
                    {passages[citation.id].content}</blockquote>}
                </div>)}</div>}
            </div></article>)}
            {busy && <div className="thinking" role="status"><span /><span /><span /> Thinking</div>}
          </div>}
        {pendingActions.map((action) => <div className="pending-card" key={action.id}>
          <div><b>Ticket draft requires your approval</b><p>{action.title ?? "The assistant prepared a ticket draft. Review by confirming below."}</p>
            <small>Expires {new Date(action.expires_at).toLocaleString()}</small></div>
          <button onClick={() => void confirmAction(action)} disabled={Boolean(confirmingAction)}>{confirmingAction === action.id ? "Confirming…" : "Confirm ticket"}</button>
        </div>)}
      </div>
      <form className="composer" onSubmit={sendMessage}>
        <textarea aria-label="Message the assistant" value={prompt} onChange={(event) => setPrompt(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void sendMessage(event as unknown as FormEvent); } }}
          placeholder="Describe an issue or ask a question..." rows={2} maxLength={4000} />
        <div className="composer-footer"><span>AI responses can be imperfect. Avoid sharing passwords or sensitive information.</span>
          <button type="submit" disabled={!prompt.trim() || busy}>{busy ? "Working…" : "Send"} <span>↑</span></button></div>
      </form>
      {notice && <p className="toast" role="status">{notice}</p>}
      </>:<WorkspacePanels view={activeView} accessToken={session.access_token} orgId={activeMembership.org_id}
        role={activeMembership.role} userId={session.user.id} email={session.user.email} workspaceName={activeMembership.name} notice={notice}
        onNotice={setNotice} onSignOut={signOut}/>}
    </section>
  </main>;
}
