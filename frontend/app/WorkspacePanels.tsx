"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, apiRequest, newIdempotencyKey } from "@/lib/api";

type Role = "requester" | "agent" | "admin" | "owner";
type View = "tickets" | "queue" | "knowledge" | "admin" | "account";
type Ticket = {id:string;number:number;title:string;description?:string;priority:"low"|"medium"|"high";status:string;version:number;requester_id?:string;assignee_id?:string|null;comments?:Array<{id:string;body:string;internal:boolean;author_id:string;created_at:string}>};
type Doc = {id:string;title:string;status:string;current_version:number;latest_version?:number;latest_status?:string;updated_at?:string};
type Member = {user_id:string;email?:string;role:Role;status:string};
type Invite = {id:string;email:string;role:string;expires_at:string;accepted_at?:string|null};
type Props = {view:View;accessToken:string;orgId:string;role:Role;userId:string;email?:string;workspaceName:string;notice:string;onNotice:(s:string)=>void;onSignOut:()=>void};
const orgPath = (org:string,path:string) => "/v1/orgs/"+encodeURIComponent(org)+path;
const errorText = (e:unknown) => e instanceof ApiError ? e.message : "The request could not be completed. Please retry.";

export default function WorkspacePanels(p:Props) {
  const {view,accessToken,orgId,role,userId,email,workspaceName,notice,onNotice,onSignOut}=p;
  const staff=role!=="requester", admin=role==="admin"||role==="owner";
  const feedback=notice?<p className="toast" role="status">{notice}</p>:null;
  const [loading,setLoading]=useState(false), [saving,setSaving]=useState(false);
  const [tickets,setTickets]=useState<Ticket[]>([]), [selectedTicket,setSelectedTicket]=useState<Ticket|null>(null);
  const [ticketFilter,setTicketFilter]=useState("all"), [assignmentFilter,setAssignmentFilter]=useState("all"), [comment,setComment]=useState(""), [internal,setInternal]=useState(false);
  const [newTitle,setNewTitle]=useState(""), [newDescription,setNewDescription]=useState(""), [newPriority,setNewPriority]=useState<"low"|"medium"|"high">("medium");
  const [docs,setDocs]=useState<Doc[]>([]), [selectedDoc,setSelectedDoc]=useState<{document:Doc;versions:Array<{version:number;title:string;status:string;created_at:string}>}|null>(null);
  const [preview,setPreview]=useState<{title?:string;status?:string;passages?:string[]}|null>(null);
  const [editTitle,setEditTitle]=useState(""), [editContent,setEditContent]=useState(""), [createTitle,setCreateTitle]=useState(""), [createContent,setCreateContent]=useState("");
  const [members,setMembers]=useState<Member[]>([]), [invites,setInvites]=useState<Invite[]>([]), [inviteEmail,setInviteEmail]=useState(""), [inviteRole,setInviteRole]=useState<Role>("requester");
  const [usage,setUsage]=useState<unknown[]>([]), [audit,setAudit]=useState<Array<Record<string,unknown>>>([]);
  const [adminTab,setAdminTab]=useState<"members"|"invitations"|"usage"|"audit">("members");
  const visibleTickets=tickets.filter(t=>(ticketFilter==="all"||t.status===ticketFilter)&&(view!=="queue"||assignmentFilter==="all"||(assignmentFilter==="assigned"&&Boolean(t.assignee_id))||(assignmentFilter==="unassigned"&&!t.assignee_id)));

  const loadTickets=useCallback(async()=>{
    setLoading(true);
    try { const q=view==="queue"?"?limit=50&queue=true":"?limit=50";
      const r=await apiRequest<{items:Ticket[]}>(orgPath(orgId,"/tickets"+q),{accessToken,method:"GET"});
      setTickets(r.items??[]);
    } catch(e){onNotice(errorText(e));} finally{setLoading(false);}
  },[view,orgId,accessToken,onNotice]);
  const loadDocs=useCallback(async()=>{
    setLoading(true);
    try{const r=await apiRequest<{items:Doc[]}>(orgPath(orgId,"/kb/documents?limit=50"),{accessToken,method:"GET"});setDocs(r.items??[]);}
    catch(e){onNotice(errorText(e));}finally{setLoading(false);}
  },[orgId,accessToken,onNotice]);
  const loadAdmin=useCallback(async()=>{
    setLoading(true);
    try{
      const [m,i,u,a]=await Promise.all([
        apiRequest<{items:Member[]}>(orgPath(orgId,"/members?limit=50"),{accessToken,method:"GET"}),
        apiRequest<{items:Invite[]}>(orgPath(orgId,"/invitations?limit=50"),{accessToken,method:"GET"}),
        apiRequest<{items:unknown[]}>(orgPath(orgId,"/usage?days=30"),{accessToken,method:"GET"}),
        apiRequest<{items:Array<Record<string,unknown>>}>(orgPath(orgId,"/audit?limit=50"),{accessToken,method:"GET"})
      ]);
      setMembers(m.items??[]);setInvites(i.items??[]);setUsage(u.items??[]);setAudit(a.items??[]);
    }catch(e){onNotice(errorText(e));}finally{setLoading(false);}
  },[orgId,accessToken,onNotice]);

  useEffect(()=>{
    setSelectedTicket(null);setSelectedDoc(null);setPreview(null);
    if(view==="tickets"||view==="queue")void loadTickets();
    if(view==="knowledge")void loadDocs();
    if(view==="admin"&&admin)void loadAdmin();
  },[view,orgId,loadTickets,loadDocs,loadAdmin,admin]);

  async function openTicket(t:Ticket){
    setLoading(true);
    try{const d=await apiRequest<Ticket>(orgPath(orgId,"/tickets/"+t.number),{accessToken,method:"GET"});setSelectedTicket(d);}
    catch(e){onNotice(errorText(e));}finally{setLoading(false);}
  }
  async function createTicket(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();if(saving)return;setSaving(true);
    try{const r=await apiRequest<Ticket>(orgPath(orgId,"/tickets"),{accessToken,method:"POST",body:{title:newTitle,description:newDescription,priority:newPriority},idempotencyKey:newIdempotencyKey()});
      setNewTitle("");setNewDescription("");onNotice("Ticket created.");await loadTickets();if(r.number)setSelectedTicket(r);
    }catch(err){onNotice(errorText(err));}finally{setSaving(false);}
  }
  async function updateTicket(changes:Partial<Pick<Ticket,"status"|"priority"|"assignee_id">>){
    if(!selectedTicket||saving)return;setSaving(true);
    try{const r=await apiRequest<Ticket>(orgPath(orgId,"/tickets/"+selectedTicket.number),{accessToken,method:"PATCH",body:{expected_version:selectedTicket.version,...changes}});
      setSelectedTicket(r);setTickets(v=>v.map(t=>t.number===r.number?{...t,...r}:t));onNotice("Ticket updated.");
    }catch(e){onNotice(e instanceof ApiError&&e.status===409?"This ticket changed in another session. Reload its latest version before editing.":errorText(e));}
    finally{setSaving(false);}
  }
  async function postComment(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();if(!selectedTicket||!comment.trim()||saving)return;setSaving(true);
    try{await apiRequest(orgPath(orgId,"/tickets/"+selectedTicket.number+"/comments"),{accessToken,method:"POST",body:{body:comment.trim(),internal:staff&&internal},idempotencyKey:newIdempotencyKey()});
      setComment("");setInternal(false);const r=await apiRequest<Ticket>(orgPath(orgId,"/tickets/"+selectedTicket.number),{accessToken,method:"GET"});setSelectedTicket(r);onNotice("Comment saved.");
    }catch(e){onNotice(errorText(e));}finally{setSaving(false);}
  }
  async function openDoc(d:Doc){
    setLoading(true);setPreview(null);
    try{const r=await apiRequest<{document:Doc;versions:Array<{version:number;title:string;status:string;created_at:string}>}>(orgPath(orgId,"/kb/documents/"+d.id),{accessToken,method:"GET"});
      setSelectedDoc(r);setEditTitle(r.document.title);setEditContent("");
    }catch(e){onNotice(errorText(e));}finally{setLoading(false);}
  }
  async function createDoc(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();if(!admin||saving)return;setSaving(true);
    try{await apiRequest(orgPath(orgId,"/kb/documents"),{accessToken,method:"POST",body:{title:createTitle.trim(),content:createContent},idempotencyKey:newIdempotencyKey()});
      setCreateTitle("");setCreateContent("");onNotice("Draft document created.");await loadDocs();
    }catch(e){onNotice(errorText(e));}finally{setSaving(false);}
  }
  async function updateDoc(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();if(!admin||!selectedDoc||saving)return;setSaving(true);
    try{await apiRequest(orgPath(orgId,"/kb/documents/"+selectedDoc.document.id),{accessToken,method:"PUT",body:{title:editTitle.trim(),content:editContent},idempotencyKey:newIdempotencyKey()});
      setEditContent("");onNotice("New draft version created.");await loadDocs();await openDoc({...selectedDoc.document,current_version:selectedDoc.document.current_version+1});
    }catch(e){onNotice(errorText(e));}finally{setSaving(false);}
  }
  async function previewDoc(version:number){
    if(!selectedDoc)return;setLoading(true);
    try{const r=await apiRequest<{title?:string;status?:string;passages?:string[]}>(orgPath(orgId,"/kb/documents/"+selectedDoc.document.id+"/versions/"+version+"/preview"),{accessToken,method:"GET"});setPreview(r);}
    catch(e){onNotice(errorText(e));}finally{setLoading(false);}
  }
  async function docAction(action:"publish"|"rollback"|"archive",version?:number){
    if(!selectedDoc||!admin||saving)return;
    if(action==="archive"&&!window.confirm("Archive this knowledge document?"))return;
    setSaving(true);
    try{const id=selectedDoc.document.id;
      if(action==="archive")await apiRequest(orgPath(orgId,"/kb/documents/"+id),{accessToken,method:"DELETE"});
      else await apiRequest(orgPath(orgId,"/kb/documents/"+id+"/"+action),{accessToken,method:"POST",body:{version:version??selectedDoc.document.current_version},...(action==="rollback"?{idempotencyKey:newIdempotencyKey()}:{})});
      onNotice(action==="archive"?"Document archived.":action==="publish"?"Version published.":"Rollback version published.");setSelectedDoc(null);setPreview(null);await loadDocs();
    }catch(e){onNotice(errorText(e));}finally{setSaving(false);}
  }
  async function invite(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();if(saving)return;setSaving(true);
    try{await apiRequest(orgPath(orgId,"/invitations"),{accessToken,method:"POST",body:{email:inviteEmail.trim(),role:inviteRole},idempotencyKey:newIdempotencyKey()});setInviteEmail("");onNotice("Invitation accepted by the API.");await loadAdmin();}
    catch(e){onNotice(errorText(e));}finally{setSaving(false);}
  }
  async function updateMember(m:Member,patch:Partial<Pick<Member,"role"|"status">>){
    if(saving)return;setSaving(true);
    try{await apiRequest(orgPath(orgId,"/members/"+m.user_id),{accessToken,method:"PATCH",body:patch});onNotice("Member updated.");await loadAdmin();}
    catch(e){onNotice(errorText(e));}finally{setSaving(false);}
  }
  async function transferOwner(m:Member){
    if(role!=="owner"||saving||!window.confirm("Transfer ownership to "+(m.email??m.user_id)+"?"))return;setSaving(true);
    try{await apiRequest(orgPath(orgId,"/owner/transfer"),{accessToken,method:"POST",body:{new_owner_id:m.user_id}});onNotice("Ownership transferred.");await loadAdmin();}
    catch(e){onNotice(errorText(e));}finally{setSaving(false);}
  }

  if(view==="account")return <section className="workspace-view" aria-labelledby="view-title"><p className="eyebrow">ACCOUNT / SECURITY</p><h1 id="view-title">Account & session</h1>
    <div className="detail-card"><dl><dt>Email</dt><dd>{email??"Signed-in account"}</dd><dt>Workspace</dt><dd>{workspaceName}</dd><dt>Role</dt><dd>{role}</dd><dt>User ID</dt><dd>{userId}</dd></dl></div>
    <p className="muted">Access is verified by Supabase Auth and the workspace API. Export, deletion, retention and purge controls are M7 operations and are not available in this release.</p>
    <button className="danger-button" onClick={onSignOut}>Sign out</button>{feedback}<div className="legal-links"><a href="/privacy">Privacy</a><a href="/terms">Terms</a><a href="/support">Support</a></div></section>;

  if(view==="tickets"||view==="queue")return <section className="workspace-view" aria-labelledby="view-title">
    <div className="view-heading"><div><p className="eyebrow">{view==="queue"?"AGENT WORKSPACE":"REQUEST TRACKING"}</p><h1 id="view-title">{view==="queue"?"Agent queue":"Tickets"}</h1></div><button className="secondary-button" onClick={()=>void loadTickets()} disabled={loading}>Refresh</button></div>
    <div className="split-view"><div className="list-pane"><div className="filter-row"><label htmlFor="ticket-filter">Status</label><select id="ticket-filter" value={ticketFilter} onChange={e=>setTicketFilter(e.target.value)}><option value="all">All</option><option value="open">Open</option><option value="in_progress">In progress</option><option value="resolved">Resolved</option><option value="closed">Closed</option></select>{view==="queue"&&<><label htmlFor="assignment-filter">Assignment</label><select id="assignment-filter" value={assignmentFilter} onChange={e=>setAssignmentFilter(e.target.value)}><option value="all">All assignments</option><option value="assigned">Assigned</option><option value="unassigned">Unassigned</option></select></>}</div>
      {loading&&<p role="status">Loading tickets…</p>}{visibleTickets.map(t=><button data-testid={"ticket-"+t.number} className={selectedTicket?.number===t.number?"record-item selected":"record-item"} key={t.id} onClick={()=>void openTicket(t)}><span className={"state-pill "+t.status}>{t.status.replace("_"," ")}</span><b>#{t.number} · {t.title}</b><small>{t.priority} priority · version {t.version}</small></button>)}
      {!loading&&tickets.length===0&&<p className="empty-state">No tickets found.</p>}</div>
      <div className="detail-pane">{!selectedTicket?<p className="empty-state">Select a ticket to inspect its details and activity.</p>:<>
        <div className="view-heading"><div><p className="eyebrow">TICKET #{selectedTicket.number} · VERSION {selectedTicket.version}</p><h2>{selectedTicket.title}</h2></div><button className="text-button" onClick={()=>setSelectedTicket(null)}>Close</button></div>
        <p className="detail-description">{selectedTicket.description}</p>
        {!staff&&selectedTicket.status==="resolved"&&<button className="secondary-button" disabled={saving} onClick={()=>void updateTicket({status:"in_progress"})}>Reopen ticket</button>}
        {staff&&<div className="ticket-controls"><label>Status<select aria-label="Ticket status" value={selectedTicket.status} disabled={saving} onChange={e=>void updateTicket({status:e.target.value})}><option value="open">Open</option><option value="in_progress">In progress</option><option value="resolved">Resolved</option><option value="closed">Closed</option></select></label>
          <label>Priority<select aria-label="Ticket priority" value={selectedTicket.priority} disabled={saving} onChange={e=>void updateTicket({priority:e.target.value as Ticket["priority"]})}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label><button className="secondary-button" disabled={saving} onClick={()=>void updateTicket({assignee_id:userId})}>Assign to me</button></div>}
        <h3>Activity</h3><div className="activity-list">{(selectedTicket.comments??[]).map(c=><article className="activity-item" key={c.id}><small>{c.internal?"INTERNAL NOTE":"PUBLIC COMMENT"} · {new Date(c.created_at).toLocaleString()}</small><p>{c.body}</p></article>)}
          {(selectedTicket.comments??[]).length===0&&<p className="empty-state">No comments yet.</p>}</div>
        <form className="inline-form" onSubmit={postComment}><label htmlFor="ticket-comment">Add a comment</label><textarea id="ticket-comment" value={comment} onChange={e=>setComment(e.target.value)} required maxLength={10000}/>
          {staff&&<label className="check-row"><input type="checkbox" checked={internal} onChange={e=>setInternal(e.target.checked)}/> Internal note (visible only to staff)</label>}<button disabled={saving||!comment.trim()}>{saving?"Saving…":"Post comment"}</button></form>
      </>}</div></div>
    {feedback}{!staff&&<form className="create-ticket-form" onSubmit={createTicket}><h2>Create a support ticket</h2><label htmlFor="new-ticket-title">Title</label><input id="new-ticket-title" value={newTitle} onChange={e=>setNewTitle(e.target.value)} required maxLength={200}/><label htmlFor="new-ticket-description">Describe the issue</label><textarea id="new-ticket-description" value={newDescription} onChange={e=>setNewDescription(e.target.value)} required maxLength={20000}/><label htmlFor="new-ticket-priority">Priority</label><select id="new-ticket-priority" value={newPriority} onChange={e=>setNewPriority(e.target.value as Ticket["priority"])}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select><button disabled={saving||!newTitle.trim()||!newDescription.trim()}>{saving?"Creating…":"Create ticket"}</button></form>}
  </section>;

  if(view==="knowledge")return <section className="workspace-view" aria-labelledby="view-title"><div className="view-heading"><div><p className="eyebrow">PUBLISHED KNOWLEDGE / VERSIONED CONTENT</p><h1 id="view-title">Knowledge base</h1></div><button className="secondary-button" onClick={()=>void loadDocs()} disabled={loading}>Refresh</button></div>
    <div className="split-view"><div className="list-pane">{loading&&<p role="status">Loading knowledge…</p>}{docs.map(d=><button className={selectedDoc?.document.id===d.id?"record-item selected":"record-item"} key={d.id} onClick={()=>void openDoc(d)}><span className={"state-pill "+d.status}>{d.status}</span><b>{d.title}</b><small>Current v{d.current_version} · latest {d.latest_status??"unknown"}</small></button>)}{!loading&&docs.length===0&&<p className="empty-state">No knowledge documents available.</p>}</div>
      <div className="detail-pane">{!selectedDoc?<p className="empty-state">Select a document to inspect versions and passages.</p>:<>
        <div className="view-heading"><div><p className="eyebrow">DOCUMENT / {selectedDoc.document.status}</p><h2>{selectedDoc.document.title}</h2></div><button className="text-button" onClick={()=>setSelectedDoc(null)}>Close</button></div>
        <div className="version-list"><b>Version history</b>{selectedDoc.versions.map(v=><div className="version-row" key={v.version}><span>v{v.version} · {v.title} · {v.status}</span>{admin&&<button className="text-button" onClick={()=>void previewDoc(v.version)}>Preview</button>}
          {admin&&v.status==="published"&&v.version!==selectedDoc.document.current_version&&<button className="text-button" onClick={()=>void docAction("rollback",v.version)}>Rollback</button>}
          {admin&&v.status==="draft"&&<button className="text-button" onClick={()=>void docAction("publish",v.version)}>Publish</button>}</div>)}</div>
        {preview&&<div className="preview-panel"><b>{preview.title??"Version preview"} · {preview.status}</b>{(preview.passages??[]).map((content,index)=><blockquote key={index}><small>Passage {index+1}</small>{content}</blockquote>)}</div>}
        {admin&&<><form className="inline-form" onSubmit={updateDoc}><h3>Create a new draft version</h3><label htmlFor="edit-doc-title">Document title</label><input id="edit-doc-title" value={editTitle} onChange={e=>setEditTitle(e.target.value)} required maxLength={200}/><label htmlFor="edit-doc-content">Markdown content</label><textarea id="edit-doc-content" value={editContent} onChange={e=>setEditContent(e.target.value)} required maxLength={120000}/><button disabled={saving||!editContent.trim()}>Save draft version</button></form><button className="danger-button" disabled={saving} onClick={()=>void docAction("archive")}>Archive document</button></>}
      </>}</div></div>
    {admin&&<form className="create-ticket-form" onSubmit={createDoc}><h2>Create knowledge document</h2><label htmlFor="create-doc-title">Title</label><input id="create-doc-title" value={createTitle} onChange={e=>setCreateTitle(e.target.value)} required maxLength={200}/><label htmlFor="create-doc-content">Markdown content</label><textarea id="create-doc-content" value={createContent} onChange={e=>setCreateContent(e.target.value)} required maxLength={120000}/><button disabled={saving||!createTitle.trim()||!createContent.trim()}>Create draft</button></form>}
    {!admin&&<p className="muted">Read access only. Document changes and version previews require an administrator or owner role.</p>}
    <p className="muted">M5 exposes publication/version state but does not expose an indexing-status field or indexing endpoint. Indexing status is therefore not displayed as a simulated value.</p>{feedback}</section>;

  if(view==="admin"&&!admin)return <section className="workspace-view"><h1>Admin access required</h1><p className="muted">Your role does not permit workspace administration.</p></section>;
  if(view==="admin")return <section className="workspace-view" aria-labelledby="view-title"><p className="eyebrow">WORKSPACE GOVERNANCE</p><h1 id="view-title">Administration</h1>
    <div className="tab-row" role="tablist" aria-label="Administration sections">{(["members","invitations","usage","audit"] as const).map(t=><button role="tab" aria-selected={adminTab===t} className={adminTab===t?"active-tab":""} key={t} onClick={()=>setAdminTab(t)}>{t[0].toUpperCase()+t.slice(1)}</button>)}</div>{loading&&<p role="status">Loading administration data…</p>}
    {adminTab==="members"&&<div className="admin-list">{members.map(m=><article className="admin-row" key={m.user_id}><div><b>{m.email??m.user_id}</b><small>{m.user_id} · {m.status}</small></div><select aria-label={"Role for "+(m.email??m.user_id)} value={m.role} disabled={saving||(m.role==="owner"&&role!=="owner")} onChange={e=>void updateMember(m,{role:e.target.value as Role})}><option value="requester">Requester</option><option value="agent">Agent</option><option value="admin">Admin</option>{m.role==="owner"&&<option value="owner">Owner</option>}</select>
      <button className="text-button" disabled={saving||m.user_id===userId||m.status==="suspended"} onClick={()=>void updateMember(m,{status:"suspended"})}>Suspend</button>{role==="owner"&&m.user_id!==userId&&m.role!=="owner"&&<button className="text-button" disabled={saving} onClick={()=>void transferOwner(m)}>Transfer ownership</button>}</article>)}{members.length===0&&!loading&&<p className="empty-state">No members returned.</p>}</div>}
    {adminTab==="invitations"&&<><form className="inline-form" onSubmit={invite}><h2>Invite a teammate</h2><label htmlFor="invite-email">Email address</label><input id="invite-email" type="email" value={inviteEmail} onChange={e=>setInviteEmail(e.target.value)} required/><label htmlFor="invite-role">Workspace role</label><select id="invite-role" value={inviteRole} onChange={e=>setInviteRole(e.target.value as Role)}><option value="requester">Requester</option><option value="agent">Agent</option><option value="admin">Admin</option></select><button disabled={saving||!inviteEmail.trim()}>Send invitation</button></form><div className="admin-list">{invites.map(i=><article className="admin-row" key={i.id}><div><b>{i.email}</b><small>{i.role} · expires {new Date(i.expires_at).toLocaleDateString()}</small></div><span>{i.accepted_at?"Accepted":"Pending"}</span></article>)}</div></>}
    {adminTab==="usage"&&<div className="data-panel"><h2>Usage · last 30 days</h2><pre>{JSON.stringify(usage,null,2)}</pre></div>}
    {adminTab==="audit"&&<div className="data-panel"><h2>Recent audit events</h2>{audit.map((a,i)=><pre key={String(a.id??i)}>{JSON.stringify(a,null,2)}</pre>)}{audit.length===0&&!loading&&<p className="empty-state">No audit events returned.</p>}</div>}
    <p className="muted">Role and status changes are enforced by the API and database. The current API has no organization-settings route, so settings controls are not fabricated. Export, deletion, retention and purge controls are deferred to M7.</p>{feedback}</section>;
  return <section className="workspace-view"><h1>Unknown workspace view</h1></section>;
}
