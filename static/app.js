/* shared helpers: demo session, header, small DOM utilities. No secrets here. */
const SESSION_KEY = "moeen.session";
function getSession(){ try{ return JSON.parse(localStorage.getItem(SESSION_KEY)||"null"); }catch(e){ return null; } }
function setSession(s){ try{ localStorage.setItem(SESSION_KEY, JSON.stringify(s)); }catch(e){} }
function clearSession(){ try{ localStorage.removeItem(SESSION_KEY); }catch(e){} }
function el(t,c,x){ const e=document.createElement(t); if(c) e.className=c; if(x!=null) e.textContent=x; return e; }
function tag(t,c){ return el("span","tag "+(c||""),t); }
const DEPT_AR={Executive:"الإدارة التنفيذية",Finance:"المالية",HR:"الموارد البشرية",IT:"تقنية المعلومات",Marketing:"التسويق",Operations:"العمليات",Sales:"المبيعات"};
const deptAr=d=>DEPT_AR[d]||d||"";
const PAGES=[["./","نظام ERP"],["./queue-page","طابور الموظفين"],["./logs-page","سجل الطلبات"],["./about","عن مُعين"]];
function header(requireLogin){
  const s=getSession();
  if(requireLogin && !s){ location.replace("./login"); return null; }
  const top=el("header","top"), inn=el("div","in");
  const b=el("a","brand"); b.href="./"; const lg=document.createElement("img"); lg.src="./static/brand/moeen-mark.svg"; lg.alt=""; lg.width=34; lg.height=34; b.append(lg, el("span",null,"مُعين"), el("small",null,"نظام ERP المؤسسي"));
  const nav=el("nav"); nav.setAttribute("aria-label","التنقل");
  PAGES.forEach(([h,t])=>{ const a=el("a",null,t); a.href=h; if(new URL(h,location.href).pathname===location.pathname) a.setAttribute("aria-current","page"); nav.append(a); });
  inn.append(b,nav);
  if(s){ const w=el("div","who",s.name_ar+" · "+s.id); const o=el("button","ghost","خروج"); o.style.color="#F3E8D8";
    o.onclick=()=>{ clearSession(); location.href="./login"; }; w.append(o); inn.append(w); }
  top.append(inn); document.body.prepend(top); return s;
}
