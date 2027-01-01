import { test, expect } from "@playwright/test";
import type { Page, Route } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
const orgId="11111111-1111-4111-8111-111111111111", userId="22222222-2222-4222-8222-222222222222";
const ticket={id:"33333333-3333-4333-8333-333333333333",number:101,title:"VPN disconnects",description:"VPN drops every few minutes",priority:"high",status:"open",version:1,requester_id:userId,assignee_id:null,comments:[]};
const docId="44444444-4444-4444-8444-444444444444";
async function bootstrap(page:Page,role:"requester"|"agent"|"admin"|"owner"="requester"){
  await page.addInitScript(({userId}:{userId:string})=>{
    const now=Math.floor(Date.now()/1000);
    const encode=(value:unknown)=>btoa(JSON.stringify(value)).replaceAll("=","").replaceAll("+","-").replaceAll("/","_");
    const token=encode({alg:"HS256",typ:"JWT"})+"."+encode({iss:"https://example.supabase.co/auth/v1",sub:userId,aud:"authenticated",exp:now+3600,iat:now,role:"authenticated",email:"e2e@example.test",app_metadata:{provider:"email",providers:["email"]},user_metadata:{}})+".e2e-signature";
    localStorage.setItem("sb-example-auth-token",JSON.stringify({access_token:token,token_type:"bearer",expires_in:3600,expires_at:now+3600,refresh_token:"e2e-refresh-token",user:{id:userId,aud:"authenticated",role:"authenticated",email:"e2e@example.test",email_confirmed_at:new Date().toISOString(),app_metadata:{provider:"email",providers:["email"]},user_metadata:{},identities:[],created_at:new Date().toISOString(),updated_at:new Date().toISOString()}}));
  },{userId});
  await page.route("**/v1/**",async (route:Route)=>{
    const req=route.request(),url=new URL(req.url()),path=url.pathname,method=req.method();
    const json=(body:unknown,status=200)=>route.fulfill({status,contentType:"application/json",body:JSON.stringify(body)});
    if(path==="/v1/me")return json({user_id:userId,memberships:[{org_id:orgId,name:"E2E Workspace",slug:"e2e",role,status:"active"}]});
    if(path.endsWith("/conversations")&&method==="GET")return json({items:[],next_cursor:null});
    if(path.endsWith("/conversations")&&method==="POST")return json({id:"55555555-5555-4555-8555-555555555555",title:"New conversation"});
    if(path.includes("/messages")&&method==="POST")return json({conversation_id:"55555555-5555-4555-8555-555555555555",user_message_id:"u1",assistant_message:{id:"a1",role:"assistant",content:"I prepared a ticket draft.",citations:[]},answer:"I prepared a ticket draft.",citations:[],pending_actions:[{id:"66666666-6666-4666-8666-666666666666",title:"Create a VPN ticket",expires_at:new Date(Date.now()+600000).toISOString(),status:"awaiting_user_confirmation"}],replayed:false});
    if(path.includes("/pending-actions/")&&method==="POST")return json({status:"confirmed"});
    if(path.endsWith("/tickets")&&method==="GET")return json({items:[ticket],next_cursor:null});
    if(path.endsWith("/tickets")&&method==="POST")return json({...ticket,number:102,title:"New ticket",version:1});
    if(path.match(/\/tickets\/\d+$/)&&method==="GET")return json(ticket);
    if(path.match(/\/tickets\/\d+$/)&&method==="PATCH")return json({...ticket,status:req.postDataJSON()?.status??ticket.status,priority:req.postDataJSON()?.priority??ticket.priority,version:2});
    if(path.includes("/comments")&&method==="POST")return json({id:"c1",body:req.postDataJSON()?.body,internal:req.postDataJSON()?.internal??false});
    if(path.endsWith("/kb/documents")&&method==="GET")return json({items:[{id:docId,title:"VPN Runbook",status:"published",current_version:1,latest_version:1,latest_status:"published"}],next_cursor:null});
    if(path.endsWith("/kb/documents")&&method==="POST")return json({id:docId,title:"Draft KB",status:"draft",current_version:1});
    if(path.match(/\/kb\/documents\/[0-9a-f-]+$/)&&method==="GET")return json({document:{id:docId,title:"VPN Runbook",status:"published",current_version:1},versions:[{version:1,title:"VPN Runbook",status:"published"},{version:2,title:"VPN Runbook draft",status:"draft"}]});
    if(path.includes("/preview"))return json({document_id:docId,version:1,title:"VPN Runbook",status:"published",passages:["Check the VPN client configuration."]});
    if(path.endsWith("/publish")||path.endsWith("/rollback"))return json({status:"published",version:1});
    if(path.includes("/kb/documents/")&&method==="DELETE")return json({status:"archived"});
    if(path.endsWith("/members")&&method==="GET")return json({items:[{user_id:userId,email:"e2e@example.test",role,status:"active"}],next_cursor:null});
    if(path.endsWith("/invitations")&&method==="GET")return json({items:[],next_cursor:null});
    if(path.endsWith("/invitations")&&method==="POST")return json({id:"invite-1",email:"new@example.test",role:"agent"});
    if(path.endsWith("/members/"+userId)&&method==="PATCH")return json({user_id:userId,role:"agent",status:"active"});
    if(path.endsWith("/usage"))return json({items:[{requests:3,tokens:1200}]});
    if(path.endsWith("/audit"))return json({items:[{id:1,action:"ticket.created"}]});
    if(path.endsWith("/owner/transfer"))return json({status:"transferred"});
    return json({error:{code:"not_found",message:"not found"}},404);
  });
  const apiRequests:string[]=[];
  const browserErrors:string[]=[];
  page.on("request",request=>{if(request.url().includes("/v1/"))apiRequests.push(request.method()+" "+new URL(request.url()).pathname);});
  page.on("console",message=>{if(message.type()==="error")browserErrors.push(message.text());});
  page.on("pageerror",error=>browserErrors.push(error.message));
  await page.goto("/");
  await page.waitForTimeout(1200);
  const rendered=await page.locator("body").innerText();
  if(!rendered.includes("How can I help today?")){
    const state=await page.evaluate(()=>({storageKeys:Object.keys(localStorage),sessionPresent:Boolean(localStorage.getItem("sb-example-auth-token"))}));
    throw new Error("M6 bootstrap did not reach the signed-in workspace. Rendered state: "+rendered.slice(0,1200)+"; storage: "+JSON.stringify(state)+"; API requests: "+JSON.stringify(apiRequests)+"; browser errors: "+JSON.stringify(browserErrors));
  }
  await expect(page.getByRole("heading",{name:"How can I help today?"})).toBeVisible();
}
test("W1 restores a requester session and renders the workspace shell",async({page})=>{await bootstrap(page);await expect(page.getByText("E2E WORKSPACE / ASSISTANT")).toBeVisible();await expect(page.getByText(/AI responses can be imperfect/)).toBeVisible();});
test("W2 requester creates a ticket, opens detail and posts a comment",async({page})=>{await bootstrap(page);await page.getByRole("button",{name:"Tickets"}).click();await page.getByLabel("Title").fill("New laptop issue");await page.getByLabel("Describe the issue").fill("Laptop will not boot");await page.getByRole("button",{name:"Create ticket"}).click();await expect(page.getByText("Ticket created.")).toBeVisible();await page.getByTestId("ticket-101").click();await expect(page.getByRole("heading",{name:/VPN disconnects/})).toBeVisible();await page.getByLabel("Add a comment").fill("I can reproduce it.");await page.getByRole("button",{name:"Post comment"}).click();});
test("W3 ticket drafting is pending until explicit requester confirmation",async({page})=>{await bootstrap(page);await page.getByLabel("Message the assistant").fill("Create a VPN ticket");await page.getByRole("button",{name:"Send"}).click();await expect(page.getByText("Ticket draft requires your approval")).toBeVisible();await page.getByRole("button",{name:"Confirm ticket"}).click();await expect(page.getByText("The ticket action was confirmed.")).toBeVisible();});
test("W4 agent queue updates status and priority and posts an internal note",async({page})=>{await bootstrap(page,"agent");await page.getByRole("button",{name:"Agent queue"}).click();await page.getByTestId("ticket-101").click();await page.getByLabel("Ticket status").selectOption("in_progress");await page.getByLabel("Ticket priority").selectOption("medium");await page.getByLabel("Add a comment").fill("Investigating with network team.");await page.getByLabel("Internal note (visible only to staff)").check();await page.getByRole("button",{name:"Post comment"}).click();});
test("W5 knowledge manager inspects and previews a published version",async({page})=>{await bootstrap(page,"admin");await page.getByRole("button",{name:"Knowledge"}).click();await page.getByRole("button",{name:/VPN Runbook/}).click();await page.getByRole("button",{name:"Preview"}).click();await expect(page.getByText("Check the VPN client configuration.")).toBeVisible();await page.getByRole("button",{name:"Publish"}).click();await expect(page.getByText("Version published.")).toBeVisible();});
test("W6 administrator creates invitations and inspects members",async({page})=>{await bootstrap(page,"admin");await page.getByRole("button",{name:"Admin"}).click();await page.getByRole("tab",{name:"Invitations"}).click();await page.getByLabel("Email address").fill("new@example.test");await page.getByRole("button",{name:"Send invitation"}).click();await expect(page.getByText("Invitation accepted by the API.")).toBeVisible();await page.getByRole("tab",{name:"Members"}).click();await expect(page.getByText("e2e@example.test")).toBeVisible();});
test("W7 usage and audit views render server-returned records",async({page})=>{await bootstrap(page,"owner");await page.getByRole("button",{name:"Admin"}).click();await page.getByRole("tab",{name:"Usage"}).click();await expect(page.getByText(/requests/)).toBeVisible();await page.getByRole("tab",{name:"Audit"}).click();await expect(page.getByText(/ticket.created/)).toBeVisible();});
test("W8 mobile navigation and account/legal links remain available",async({page})=>{await page.setViewportSize({width:360,height:800});await bootstrap(page);await expect(page.getByRole("navigation",{name:"Workspace navigation"})).toBeVisible();await page.getByRole("button",{name:"Account"}).click();await expect(page.getByRole("heading",{name:"Account & session"})).toBeVisible();await expect(page.getByRole("link",{name:"Privacy"})).toBeVisible();});

test("M6 account and ticket views have no serious or critical accessibility violations",async({page})=>{
  await page.setViewportSize({width:360,height:800});
  await bootstrap(page);
  for(const view of ["Account","Tickets"]){
    await page.getByRole("button",{name:view}).click();
    const result=await new AxeBuilder({page}).withTags(["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]).analyze();
    const blocking=result.violations.filter(item=>item.impact==="critical"||item.impact==="serious");
    expect(blocking.map(item=>({view,id:item.id,impact:item.impact,help:item.help,nodes:item.nodes.length}))).toEqual([]);
  }
});
