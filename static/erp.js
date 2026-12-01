/* ERP shell: sidebar of the 8 modules, dashboard and module screens (read-only), assistant docked on the side. */
const MODS=[["purchasing","الشراء"],["invoices","الفواتير"],["leave","الإجازات"],["expenses","المصروفات"],["it","الدعم الفني"],["rooms","القاعات"],["tasks","المهام"],["letters","الصادر والوارد"]];
const content=$("content"), shell=$("shell");
function route(){ const h=location.hash.replace(/^#\/?/,""); return MODS.some(m=>m[0]===h)?h:""; }
function buildSide(){
  const s=$("side"), cur=route(); s.replaceChildren();
  const a0=el("a",null,"لوحة التحكم"); a0.href="#/"; if(!cur) a0.setAttribute("aria-current","page"); s.append(a0, el("h3",null,"الوحدات"));
  MODS.forEach(([k,t])=>{ const a=el("a",null,t); a.href="#/"+k; if(cur===k) a.setAttribute("aria-current","page"); s.append(a); });
}
function table(t){
  const card=el("div","card"); card.append(el("h3",null,t.title)); card.lastChild.style.marginBottom="8px";
  if(!t.rows.length){ card.append(el("p","empty",t.empty||"لا توجد بيانات.")); return card; }
  const w=el("div","tablewrap"), tb=el("table"), th=el("thead"), hr=el("tr");
  t.columns.forEach(c=>hr.append(el("th",null,c[1]))); th.append(hr); tb.append(th);
  const b=el("tbody"); t.rows.forEach(r=>{ const tr=el("tr"); t.columns.forEach(c=>tr.append(el("td",/^[\x20-\x7E]+$/.test(String(r[c[0]]))?"l":null,String(r[c[0]]??"-")))); b.append(tr); });
  tb.append(b); w.append(tb); card.append(w); return card;
}
async function show(){
  buildSide(); const k=route();
  try{
    if(!k){
      const d=await (await fetch("/erp")).json();
      content.replaceChildren();
      const hero=el("div","hero"); hero.append(el("h2",null,d.company), el("p",null,"لوحة التحكم · "+d.today+" · أرقام من بيانات تجريبية"));
      const g=el("div","cards");
      d.modules.forEach(m=>{ const a=el("a","mcard"); a.href="#/"+m.key; a.append(el("h3",null,m.title)); const dl=el("dl");
        m.summary.forEach(([l,v])=>{ dl.append(el("dt",null,l), el("dd",null,String(v))); }); a.append(dl); g.append(a); });
      content.append(el("div","crumb","الرئيسية"), el("h1",null,"لوحة التحكم"), hero, g);
    }else{
      const d=await (await fetch("/erp/"+k)).json();
      content.replaceChildren(el("div","crumb","الرئيسية / "+d.title), el("h1",null,d.title));
      const st=el("div","stat"); d.summary.forEach(([l,v])=>{ const x=el("div"); const b=el("b",null,String(v)); x.append(b,l); st.append(x); });
      content.append(st); d.tables.forEach(t=>content.append(table(t)));
    }
  }catch(e){ content.replaceChildren(el("p","notice","تعذّر تحميل البيانات.")); }
}
window.onAssistantDone=show;   // after Moeen answers, refresh: what it created shows up in the module
window.addEventListener("hashchange",show);
function setOpen(o){ shell.classList.toggle("closed",!o); try{ localStorage.setItem("moeen.panel",o?"1":"0"); }catch(e){} }
$("close").onclick=()=>setOpen(false); $("open").onclick=()=>setOpen(true);
let pref=null; try{ pref=localStorage.getItem("moeen.panel"); }catch(e){}
setOpen(pref===null ? innerWidth>1100 : pref==="1"); show();
