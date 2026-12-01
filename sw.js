/* Moeen live demo (v2). Pages and static files under ./app/ are served at once from this site; API requests are passed to
   the demo page, where the real Python service (Pyodide) answers them as soon as it has started. */
const APP = new URL("./app/", self.location).pathname;
const HOME = new URL("./", self.location).pathname;
const STATIC_API = {"/employees": "api/employees.json"};  // written by build_site.py from the real service
const PAGES = {"/": "index.html", "/login": "login.html", "/queue-page": "queue.html", "/logs-page": "logs.html", "/about": "about.html"};

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

async function host() {
  const all = await self.clients.matchAll({type: "window", includeUncontrolled: true});
  return all.find(c => [HOME, HOME + "index.html"].includes(new URL(c.url).pathname));
}

async function api(req, path, url) {
  const page = await host();
  if (!page) return Response.redirect(HOME, 302);   // opened without the demo page: start from it
  const body = ["GET", "HEAD"].includes(req.method) ? null : await req.arrayBuffer();
  const ch = new MessageChannel();
  const reply = new Promise((ok, bad) => { ch.port1.onmessage = e => ok(e.data); setTimeout(() => bad(new Error("timeout")), 180000); });
  page.postMessage({moeen: {method: req.method, path, query: url.search.replace(/^\?/, ""), headers: [...req.headers], body}}, [ch.port2]);
  const r = await reply;
  const h = new Headers(r.headers.filter(([k]) => k.toLowerCase() !== "content-length"));
  return new Response(r.status === 204 || r.status === 304 ? null : r.body, {status: r.status, headers: h});
}

function serve(req, url) {
  const path = "/" + url.pathname.slice(APP.length);
  if (req.method === "GET" && PAGES[path]) return fetch(HOME + "static/" + PAGES[path]);
  if (req.method === "GET" && path.startsWith("/static/")) return fetch(HOME + path.slice(1));
  if (req.method === "GET" && STATIC_API[path]) return fetch(HOME + STATIC_API[path]);  // no wait for Python
  return api(req, path, url);
}

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith(APP)) return;
  e.respondWith(serve(e.request, url).catch(err =>
    new Response("Moeen: " + err.message, {status: 500, headers: {"content-type": "text/plain; charset=utf-8"}})));
});
