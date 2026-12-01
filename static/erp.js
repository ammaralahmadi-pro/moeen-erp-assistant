/* ERP shell: 8 modules with working forms, approvals, search/sort/filter, a detail drawer and toasts.
   Every write goes to the server, where the same rules.py decides (a form cannot skip an approval limit).
   Moeen sits on the side and acts on the same records; the screen refreshes after it answers. */
const MODS=[["purchasing","Purchasing"],["invoices","Invoices"],["leave","Leave"],["expenses","Expenses"],["it","IT support"],["rooms","Meeting rooms"],["tasks","Tasks"],["letters","Correspondence"]];
const NEW_LABEL={purchasing:"New purchase request",invoices:"Register invoice",leave:"Leave request",expenses:"Expense claim",it:"New IT ticket",rooms:"Book a room",tasks:"New task",letters:"Register letter"};
const content=$("content"), shell=$("shell");
let META=null, DATA=null, inboxCount=0;
const UI={};                       // per-table state: search, sort, filter
function route(){ const h=location.hash.replace(/^#\/?/,""); return h==="inbox"||MODS.some(m=>m[0]===h)?h:""; }
const asQ=()=>"as="+encodeURIComponent(S.id);

/* ---------- small helpers ---------- */
function toast(msg,kind){ let box=$("toasts"); if(!box){ box=el("div","toasts"); box.id="toasts"; box.setAttribute("aria-live","polite"); document.body.append(box); }
  const t=el("div","toast "+(kind||""),msg); box.append(t); setTimeout(()=>t.classList.add("out"),3800); setTimeout(()=>t.remove(),4300); }
function overlay(inner,cls){ const o=el("div","overlay"); const box=el("div",cls||"modal"); box.setAttribute("role","dialog"); box.setAttribute("aria-modal","true");
  o.append(box); box.append(...[].concat(inner)); o.addEventListener("mousedown",e=>{ if(e.target===o) close(); });
  function close(){ o.remove(); document.removeEventListener("keydown",esc); } function esc(e){ if(e.key==="Escape") close(); }
  document.addEventListener("keydown",esc); document.body.append(o); o.close=close; return o; }
async function api(path,opt){ const r=await fetch(path,opt); let d=null; try{ d=await r.json(); }catch(e){} return {ok:r.ok,status:r.status,data:d}; }
function post(path,body){ return api(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}); }
const isLtr=v=>/^[\x20-\x7E]+$/.test(String(v));
function badge(text,kind){ return el("span","badge "+(kind||""),text); }
const STATUS_KIND={submitted:"ok",registered:"ok",approved_for_payment:"ok",needs_exception:"warn",on_hold:"warn",returned:"bad",rejected:"bad"};

/* ---------- sidebar ---------- */
function buildSide(){
  const s=$("side"), cur=route(); s.replaceChildren();
  const link=(h,t,k,n)=>{ const a=el("a",null,t); a.href=h; if(cur===k) a.setAttribute("aria-current","page"); if(n){ a.append(el("span","count",String(n))); } s.append(a); };
  link("#/","Dashboard","");
  link("#/inbox","Approvals inbox","inbox",inboxCount);
  s.append(el("h3",null,"Modules")); MODS.forEach(([k,t])=>link("#/"+k,t,k));
  if(META){ s.append(el("h3",null,"Demo: act as employee"));
    const sel=el("select"); sel.setAttribute("aria-label","Switch employee"); META.employees.forEach(e=>{ const o=el("option",null,e.name_en); o.value=e.id; if(e.id===S.id) o.selected=true; sel.append(o); });
    sel.onchange=()=>{ const e=META.employees.find(x=>x.id===sel.value); setSession({id:e.id,name_ar:e.name_ar,name_en:e.name_en,department:""}); location.reload(); };
    s.append(sel, el("p","who note","Demo only: switch employee to try approving as the person who holds the authority.")); }
}

/* ---------- tables ---------- */
function cell(c,r){
  const v=r[c[0]], type=c[2];
  if(type==="status") return badge(String(v),STATUS_KIND[r.status_code]||"");
  if(type==="approval"){ if(r.approval==="pending") return badge("Waiting for "+(r.approver||""),"warn"); if(r.approval==="approved") return badge("Approved","ok"); if(r.approval==="rejected") return badge("Rejected","bad"); return el("span","mute","-"); }
  if(type==="state") return badge(v==="done"?"Done":"Open",v==="done"?"ok":"warn");
  return document.createTextNode(String(v??"-"));
}
function actions(r){
  const w=el("div","acts");
  if(r.can_review){ const a=el("button","sm","Approve"); a.onclick=e=>{ e.stopPropagation(); doReview(r._rid,"approve"); };
    const x=el("button","sm ghost","Reject"); x.onclick=e=>{ e.stopPropagation(); askReject(r._rid); }; w.append(a,x); }
  if(r.can_complete){ const b=el("button","sm","Complete"); b.onclick=e=>{ e.stopPropagation(); doComplete(r._rid); }; w.append(b); }
  return w;
}
function table(t,key){
  const st=UI[key]||(UI[key]={q:"",sort:null,filter:""});
  const card=el("div","card"); const head=el("div","thead-row"); head.append(el("h3",null,t.title));
  const rows0=t.rows; const hasAct=rows0.some(r=>r.can_review||r.can_complete);
  if(rows0.length>4){ const q=el("input"); q.type="search"; q.placeholder="Search..."; q.value=st.q; q.setAttribute("aria-label","Search in "+t.title);
    q.oninput=()=>{ st.q=q.value; fill(); }; head.append(q); }
  card.append(head);
  if(t.filter&&rows0.length>1){ const vals=[...new Set(rows0.map(r=>t.filter==="state"?(r.state==="done"?"Done":"Open"):r[t.filter]))].filter(Boolean);
    if(vals.length>1){ const ch=el("div","chips"); ["",...vals].forEach(v=>{ const b=el("button","chip"+(st.filter===v?" on":""),v||"All"); b.onclick=()=>{ st.filter=v; render(); }; ch.append(b); }); card.append(ch); } }
  const wrap=el("div","tablewrap"), tb=el("table"), th=el("thead"), hr=el("tr");
  t.columns.forEach(c=>{ const h=el("th",null,c[1]); h.tabIndex=0; h.setAttribute("role","button");
    if(st.sort&&st.sort.key===c[0]) h.append(el("span","arrow",st.sort.dir>0?" ▲":" ▼"));
    const go=()=>{ st.sort=st.sort&&st.sort.key===c[0]?{key:c[0],dir:-st.sort.dir}:{key:c[0],dir:1}; render(); };
    h.onclick=go; h.onkeydown=e=>{ if(e.key==="Enter") go(); }; hr.append(h); });
  if(hasAct) hr.append(el("th",null,"Action")); th.append(hr); tb.append(th);
  const body=el("tbody"); tb.append(body); wrap.append(tb); card.append(wrap);
  const empty=el("p","empty",t.empty||"No data."); card.append(empty);
  function fill(){
    let rows=rows0.slice();
    if(st.filter) rows=rows.filter(r=>(t.filter==="state"?(r.state==="done"?"Done":"Open"):r[t.filter])===st.filter);
    if(st.q){ const q=st.q.trim().toLowerCase(); rows=rows.filter(r=>t.columns.some(c=>String(r[c[0]]??"").toLowerCase().includes(q))); }
    if(st.sort){ const {key,dir}=st.sort; rows.sort((a,b)=>String(a[key]??"").localeCompare(String(b[key]??""),"en",{numeric:true})*dir); }
    body.replaceChildren();
    rows.forEach(r=>{ const tr=el("tr"); if(r._rid){ tr.className="click"; tr.tabIndex=0; tr.onclick=()=>openDrawer(r._rid); tr.onkeydown=e=>{ if(e.key==="Enter") openDrawer(r._rid); }; }
      t.columns.forEach(c=>{ const td=el("td",isLtr(r[c[0]])&&c[2]==null?"l":null); td.append(cell(c,r)); tr.append(td); });
      if(hasAct){ const td=el("td"); td.append(actions(r)); tr.append(td); } body.append(tr); });
    empty.hidden=rows.length>0; if(rows.length===0&&rows0.length>0) empty.textContent="No matching results.";
  }
  fill(); return card;
}

/* ---------- screens ---------- */
function render(){
  buildSide(); const k=route();
  if(!DATA){ content.replaceChildren(el("p","empty","Loading...")); return; }
  const py=window.scrollY;
  if(k==="") return home();
  const d=DATA[k]; if(!d) return;
  const bar=el("div","pagebar"); bar.append(el("div",null,""));
  bar.firstChild.append(el("div","crumb","Home / "+d.title), el("h1",null,d.title));
  if(NEW_LABEL[k]){ const b=el("button",null,"+ "+NEW_LABEL[k]); b.onclick=()=>openForm(k); bar.append(b); }
  content.replaceChildren(bar);
  const st=el("div","stat"); d.summary.forEach(([l,v])=>{ const x=el("div"); x.append(el("b",null,String(v)),l); st.append(x); }); content.append(st);
  d.tables.forEach((t,i)=>content.append(table(t,k+i))); window.scrollTo(0,py);
}
function home(){
  const d=DATA.home; content.replaceChildren();
  const hero=el("div","hero"); hero.append(el("h2",null,"Welcome, "+(S.name_en||S.name_ar)), el("p",null,"Enterprise ERP · "+d.today+" · synthetic demo data"));
  const g=el("div","cards");
  d.modules.forEach(m=>{ const a=el("a","mcard"); a.href="#/"+m.key; a.append(el("h3",null,m.title)); const dl=el("dl");
    m.summary.forEach(([l,v])=>{ dl.append(el("dt",null,l), el("dd",null,String(v))); }); a.append(dl); g.append(a); });
  content.append(el("div","crumb","Home"), el("h1",null,"Dashboard"));
  if(inboxCount){ const b=el("a","banner","You have "+inboxCount+" request(s) waiting for your approval →"); b.href="#/inbox"; content.append(b); }
  const quick=el("div","quick"); quick.append(el("span","mute","Quick actions:"));
  MODS.forEach(([k])=>{ const b=el("button","ghost sm",NEW_LABEL[k]); b.onclick=()=>openForm(k); quick.append(b); });
  content.append(quick,hero,g);
}
async function load(){
  try{
    const [home,...mods]=await Promise.all([api("./erp?"+asQ()),...MODS.map(([k])=>api("./erp/"+k+"?"+asQ())),api("./erp/inbox?"+asQ())]);
    const inbox=mods.pop(); const next={home:home.data,inbox:inbox.data}; MODS.forEach(([k],i)=>next[k]=mods[i].data);
    next.inbox.title="Approvals inbox"; inboxCount=home.data.inbox; DATA=next; render();
  }catch(e){ content.replaceChildren(el("p","notice","Could not load the data.")); }
}

/* ---------- approvals and tasks ---------- */
async function doReview(rid,action,note){
  const r=await post("./erp/record/"+rid+"/review",{employee_id:S.id,action,note:note||""});
  if(r.ok){ toast((action==="approve"?"Approved ":"Rejected ")+rid,action==="approve"?"ok":"bad"); } else toast(msg(r),"bad");
  await load(); return r.ok;
}
function askReject(rid){
  const ta=el("textarea"); ta.placeholder="Reason for rejection (required)"; ta.setAttribute("aria-label","Reason for rejection");
  const ok=el("button",null,"Reject request"), no=el("button","ghost","Cancel"), row=el("div","row"); row.append(ok,no);
  const o=overlay([el("h3",null,"Reject "+rid),ta,row],"modal small"); ta.focus();
  no.onclick=()=>o.close(); ok.onclick=async()=>{ if(ta.value.trim().length<3){ toast("Write the reason for rejection","warn"); return; } o.close(); await doReview(rid,"reject",ta.value); closeDrawer(); };
}
async function doComplete(rid){ const r=await post("./erp/record/"+rid+"/complete",{employee_id:S.id}); if(r.ok) toast("Completed "+rid,"ok"); else toast(msg(r),"bad"); await load(); }
function msg(r){ const d=r.data&&r.data.detail; if(typeof d==="string") return ({403:"You are not allowed to do this: "}[r.status]||"")+d; if(Array.isArray(d)) return d.map(x=>x.message).join(", "); return "The request failed ("+r.status+")"; }

/* ---------- detail drawer ---------- */
let drawer=null; function closeDrawer(){ if(drawer){ drawer.close(); drawer=null; } }
function step(text,kind){ return el("div","step "+kind,text); }
async function openDrawer(rid){
  const r=await api("./erp/record/"+rid+"?"+asQ()); if(!r.ok){ toast("Could not open the record","bad"); return; } const d=r.data;
  closeDrawer(); const parts=[];
  const top=el("div","dhead"); top.append(el("h3",null,d.kind+" "+d.id)); const x=el("button","ghost sm","Close"); x.onclick=closeDrawer; top.append(x); parts.push(top);
  if(d.status_ar){ const s=el("p"); s.append(badge(d.status_ar,STATUS_KIND[d.status]||""),document.createTextNode(" Requester: "+d.employee)); parts.push(s); }
  const dl=el("dl","fields"); d.fields.forEach(([k,v])=>dl.append(el("dt",null,k),el("dd",isLtr(v)?"l":null,v))); parts.push(dl);
  if(d.rules.length){ const b=el("div","rules"); b.append(el("h4",null,"Decision and the rules it rests on")); d.rules.forEach(x=>{ const p=el("p"); p.append(badge(x.rule,"ok"),document.createTextNode(" "+x.text)); b.append(p); }); parts.push(b); }
  if(d.status_ar){ const tl=el("div","timeline"); tl.append(el("h4",null,"Approval trail"), step("Submitted","done"));
    if(d.review) tl.append(step((d.review.action==="approve"?"Approved by: ":"Rejected by: ")+d.review.by+" · "+d.review.on+(d.review.note?" — "+d.review.note:""),d.review.action==="approve"?"done":"bad"));
    else if(d.approver) tl.append(step("Waiting for "+d.approver.name+" ("+d.approver.role+")","wait"));
    else tl.append(step("No approval needed","done"));
    parts.push(tl); }
  const acts=el("div","row");
  if(d.can_review){ const a=el("button",null,"Approve"); a.onclick=async()=>{ if(await doReview(d.id,"approve")) closeDrawer(); }; const n=el("button","ghost","Reject"); n.onclick=()=>askReject(d.id); acts.append(a,n); }
  if(d.can_complete){ const b=el("button",null,"Complete task"); b.onclick=async()=>{ await doComplete(d.id); closeDrawer(); }; acts.append(b); }
  else if(d.approver&&!d.can_review&&!d.review) acts.append(el("p","mute","Approved by "+d.approver.name+" only. Switch employee in the sidebar to try it."));
  if(acts.childNodes.length) parts.push(acts);
  drawer=overlay(parts,"drawer");
}

/* ---------- forms ---------- */
const T=()=>META.today;
const FORMS={
 purchasing:()=>[
  {n:"item",l:"Item",t:"text",req:1},{n:"quantity",l:"Quantity",t:"number",req:1,min:1,d:1},
  {n:"estimated_total",l:"Estimated total (SAR)",t:"number",req:1,min:1,h:"Up to 10,000: line manager. Up to 50,000: finance manager. Above that: chief executive."},
  {n:"cost_centre",l:"Cost centre",t:"select",opts:[["","My department"],...META.cost_centres.map(c=>[c,c])]},
  {n:"vendor",l:"Vendor",t:"select",opts:[["","Not specified"],...META.vendors.map(v=>[v.id,v.name_en])]},
  {n:"quotes",l:"Quotations attached",t:"number",min:0,d:1}],
 invoices:()=>[
  {n:"vendor",l:"Vendor",t:"select",req:1,opts:META.vendors.map(v=>[v.id,v.name_en])},
  {n:"invoice_number",l:"Invoice number",t:"text",req:1},{n:"po",l:"Purchase order",t:"select",req:1,opts:META.pos.map(p=>[p,p])},
  {n:"invoice_date",l:"Invoice date",t:"date",req:1,d:T()},
  {n:"_item",l:"Item",t:"text",req:1},{n:"_qty",l:"Quantity",t:"number",req:1,min:1,d:1},{n:"_price",l:"Unit price",t:"number",req:1,min:0.01},
  {n:"iban",l:"IBAN (optional)",t:"text",h:"SA followed by 22 digits"}],
 leave:()=>[
  {n:"leave_type",l:"Leave type",t:"select",req:1,opts:[["annual","Annual"],["emergency","Emergency"],["sick","Sick"]]},
  {n:"start",l:"From",t:"date",req:1,d:T()},{n:"end",l:"To",t:"date",req:1,d:T()},{n:"has_medical_report",l:"I have a medical report",t:"check"}],
 expenses:()=>[
  {n:"category",l:"Category",t:"select",req:1,opts:[["meal","Meal"],["hotel","Hotel"],["taxi","Taxi"],["other","Other"]]},
  {n:"amount",l:"Amount (SAR)",t:"number",req:1,min:0.01},{n:"expense_date",l:"Expense date",t:"date",req:1,d:T()},
  {n:"nights",l:"Nights (hotel only)",t:"number",min:1},{n:"has_receipt",l:"I have a receipt",t:"check",d:true}],
 it:()=>[
  {n:"issue",l:"Describe the problem",t:"textarea",req:1},
  {n:"scope",l:"Scope",t:"select",req:1,opts:[["one_user","One person cannot work"],["department","A system is down for a whole department"],["request","A request or question"]]}],
 rooms:()=>[
  {n:"date",l:"Date",t:"date",req:1,d:T()},{n:"start",l:"Start time",t:"time",req:1,d:"09:00"},
  {n:"duration_minutes",l:"Duration",t:"select",req:1,opts:[["30","30 minutes"],["60","1 hour"],["90","1.5 hours"],["120","2 hours"]],d:"60"},
  {n:"attendees",l:"Attendees",t:"number",req:1,min:1,d:4,h:"The system picks a suitable room by capacity and availability"}],
 tasks:()=>[
  {n:"title",l:"Task title",t:"text",req:1},{n:"due",l:"Due date",t:"date",req:1,d:T()},
  {n:"owner",l:"Owner",t:"select",opts:[["","Me"],...META.employees.map(e=>[e.id,e.name_en])]}],
 letters:()=>[
  {n:"direction",l:"Direction",t:"select",req:1,opts:[["IN","Incoming"],["OUT","Outgoing"]]},
  {n:"party",l:"Party",t:"text",req:1},{n:"subject",l:"Subject",t:"text",req:1},
  {n:"confidential",l:"Confidential",t:"check"},{n:"needs_reply",l:"Needs a reply",t:"check"}]
};
function field(f){
  const w=el("div","fld"); const id="f_"+f.n; const lab=el("label",null,f.l+(f.req?" *":"")); lab.htmlFor=id;
  let i;
  if(f.t==="select"){ i=el("select"); f.opts.forEach(([v,t])=>{ const o=el("option",null,t); o.value=v; i.append(o); }); if(f.d!=null) i.value=String(f.d); }
  else if(f.t==="textarea"){ i=el("textarea"); }
  else if(f.t==="check"){ i=el("input"); i.type="checkbox"; i.checked=!!f.d; w.className="fld chk"; i.id=id; i.name=f.n; w.append(i,lab,el("small","err")); return w; }
  else{ i=el("input"); i.type=f.t; if(f.min!=null) i.min=f.min; if(f.t==="number") i.step="any"; if(f.d!=null) i.value=f.d; }
  i.id=id; i.name=f.n; if(f.req) i.required=true; w.append(lab,i);
  if(f.h) w.append(el("small","mute",f.h)); w.append(el("small","err")); return w;
}
const fe=(form,n)=>form.querySelector('[name="'+n+'"]');   // not form.elements[n]: a field called "item" collides with elements.item()
function collect(mod,fields,form){
  const v={}; fields.forEach(f=>{ const i=fe(form,f.n); let x=f.t==="check"?i.checked:i.value;
    if(f.t==="number"&&x!=="") x=Number(x); if(f.n==="duration_minutes") x=Number(x);
    if(x===""||x===undefined) return; v[f.n]=x; });
  if(mod==="invoices"){ const q=v._qty,p=v._price,sub=Math.round(q*p*100)/100,vat=Math.round(sub*0.15*100)/100;
    v.lines=[{item:v._item,qty:q,unit_price:p}]; v.subtotal=sub; v.vat=vat; v.total=Math.round((sub+vat)*100)/100; delete v._item; delete v._qty; delete v._price; }
  if(mod==="expenses"&&v.category!=="hotel") delete v.nights;
  return v;
}
function openForm(mod){
  const fields=FORMS[mod](); const form=el("form","form");
  fields.forEach(f=>form.append(field(f)));
  if(mod==="invoices") form.append(el("p","mute","15% VAT is added automatically. The rules match the invoice against the purchase order and the goods receipt."));
  const out=el("div","result"); const go=el("button",null,"Submit"), no=el("button","ghost","Close"); go.type="submit"; no.type="button";
  const row=el("div","row"); row.append(go,no); form.append(row,out);
  const o=overlay([el("h3",null,NEW_LABEL[mod]),form],"modal"); no.onclick=()=>o.close();
  form.onsubmit=async e=>{ e.preventDefault(); form.querySelectorAll(".err").forEach(x=>x.textContent=""); out.replaceChildren(); go.disabled=true;
    const r=await post("./erp/"+mod+"/submit",{employee_id:S.id,fields:collect(mod,fields,form)}); go.disabled=false;
    if(r.status===422&&Array.isArray(r.data.detail)){ r.data.detail.forEach(x=>{ const i=fe(form,x.field); const t=i&&i.closest(".fld"); if(t&&t.querySelector(".err")) t.querySelector(".err").textContent=x.message; else out.append(el("p","errline",x.field+": "+x.message)); }); return; }
    if(!r.ok){ out.append(el("p","errline",msg(r))); return; }
    const d=r.data, ok=!!d.record_id; const box=el("div","verdict "+(ok?"ok":"bad"));
    box.append(badge(ok?"Done":"Not recorded",ok?"ok":"bad"), el("p",null,d.answer)); d.reasons.forEach(x=>{ const p=el("p","mute"); p.append(badge(x.rule,"ok"),document.createTextNode(" "+x.text)); box.append(p); });
    out.replaceChildren(box); toast(ok?"Recorded "+d.record_id:"Not accepted: see the reason",ok?"ok":"warn"); if(ok){ go.textContent="Submit another"; await load(); }
  };
  const first=form.querySelector("input,select,textarea"); if(first) first.focus();
}

/* ---------- start ---------- */
window.onAssistantDone=load;       // after Moeen answers, the module screens show what it created
window.addEventListener("hashchange",()=>{ closeDrawer(); render(); });
setInterval(()=>{ if(document.visibilityState==="visible"&&!document.querySelector(".overlay")) load(); },8000);
function setOpen(o){ shell.classList.toggle("closed",!o); try{ localStorage.setItem("moeen.panel",o?"1":"0"); }catch(e){} }
$("close").onclick=()=>setOpen(false); $("open").onclick=()=>setOpen(true);
let pref=null; try{ pref=localStorage.getItem("moeen.panel"); }catch(e){}
setOpen(pref===null ? innerWidth>1100 : pref==="1");
(async()=>{ const m=await api("./erp/meta"); META=m.data; buildSide(); await load(); })();
