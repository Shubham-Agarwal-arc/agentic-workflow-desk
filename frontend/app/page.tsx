"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import type { Session } from "@supabase/supabase-js";
import { supabase } from "@/lib/supabase";

type Message = { role: "user" | "assistant"; content: string };

export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  const [email, setEmail] = useState("");
  const [notice, setNotice] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const apiConfigured = Boolean(process.env.NEXT_PUBLIC_API_URL);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data: listener } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next);
      if (!next) setMessages([]);
    });
    return () => listener.subscription.unsubscribe();
  }, []);

  useEffect(() => bottom.current?.scrollIntoView({ behavior: "smooth" }), [messages, busy]);

  async function signIn(event: FormEvent) {
    event.preventDefault();
    setNotice("");
    const { error } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { emailRedirectTo: window.location.origin },
    });
    setNotice(error ? error.message : "Check your email for a secure sign-in link.");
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
      if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
      setMessages((current) => [...current, { role: "assistant", content: String(data.answer ?? "No response returned.") }]);
    } catch (error) {
      setMessages((current) => [...current, {
        role: "assistant",
        content: error instanceof Error ? error.message : "The request could not be completed.",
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

  if (!session) {
    return (
      <main className="auth-shell">
        <section className="auth-card">
          <div className="mark">WD</div>
          <p className="eyebrow">AGENTIC WORKSPACE</p>
          <h1>Your IT desk,<br /><span>ready to help.</span></h1>
          <p className="muted">Sign in with a secure email link to ask questions and manage support tickets.</p>
          <form onSubmit={signIn} className="auth-form">
            <label htmlFor="email">Work email</label>
            <input id="email" type="email" autoComplete="email" required value={email}
              onChange={(event) => setEmail(event.target.value)} placeholder="you@company.com" />
            <button type="submit">Send sign-in link <span>→</span></button>
          </form>
          {notice && <p className="notice">{notice}</p>}
          <p className="footnote">Protected by Supabase Auth · Your account controls your tickets</p>
        </section>
      </main>
    );
  }

  return (
    <main className="desk">
      <aside className="sidebar">
        <div className="brand"><div className="mark small">WD</div><div><b>Workflow Desk</b><small>AI SUPPORT WORKSPACE</small></div></div>
        <div className="side-label">WORKSPACE</div>
        <div className="nav-item active"><span>✳</span> Assistant</div>
        <div className="side-bottom">
          <div className="user-chip"><div className="avatar">{session.user.email?.[0]?.toUpperCase() ?? "U"}</div><div><b>{session.user.email}</b><small>Signed in</small></div></div>
          <button className="signout" onClick={signOut}>Sign out</button>
        </div>
      </aside>
      <section className="main-panel">
        <header className="topbar"><div><p className="eyebrow">HELPDESK / ASSISTANT</p><h2>How can I help today?</h2></div><div className="status"><i /> {apiConfigured ? "API endpoint configured" : "API setup required"}</div></header>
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
              {busy && <div className="thinking"><span /><span /><span /> Thinking</div>}
            </div>
          )}
          <div ref={bottom} />
        </div>
        <form className="composer" onSubmit={sendMessage}>
          <textarea value={prompt} onChange={(event) => setPrompt(event.target.value)}
            onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void sendMessage(event as unknown as FormEvent); } }}
            placeholder="Describe an issue or ask a question..." rows={2} maxLength={4000} />
          <div className="composer-footer"><span>AI responses can be imperfect. Avoid sharing passwords or sensitive information.</span>
            <button type="submit" disabled={!prompt.trim() || busy}>{busy ? "Working…" : "Send"} <span>↑</span></button></div>
        </form>
        {notice && <p className="toast">{notice}</p>}
      </section>
    </main>
  );
}
