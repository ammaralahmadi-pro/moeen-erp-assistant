/* Moeen live demo: requests under ./app/ are answered by the real Python service, which runs (Pyodide) in the
   demo page that holds the app frame. This worker only passes each request to that page and back. */
const APP = new URL("./app/", self.location).pathname;
const HOME = new URL("./", self.location).pathname;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

async function host() {
  const all = await self.clients.matchAll({type: "window", includeUncontrolled: true});
  return all.find(c => new URL(c.url).pathname === HOME || new URL(c.url).pathname === HOME + "index.html");
}

async function serve(req, url) {
  const page = await host();
  if (!page) return Response.redirect(HOME, 302);   // opened without the demo page: start from it
  const body = ["GET", "HEAD"].includes(req.method) ? null : await req.arrayBuffer();
  const ch = new MessageChannel();
  const reply = new Promise((ok, bad) => { ch.port1.onmessage = e => ok(e.data); setTimeout(() => bad(new Error("timeout")), 60000); });
  page.postMessage({moeen: {method: req.method, path: "/" + url.pathname.slice(APP.length), query: url.search.replace(/^\?/, ""),
                             headers: [...req.headers], body}}, [ch.port2]);
  const r = await reply;
  const h = new Headers(r.headers.filter(([k]) => k.toLowerCase() !== "content-length"));
  return new Response(r.status === 204 || r.status === 304 ? null : r.body, {status: r.status, headers: h});
}

self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (url.origin !== self.location.origin || !url.pathname.startsWith(APP)) return;
  e.respondWith(serve(e.request, url).catch(err =>
    new Response("مُعين: " + err.message, {status: 500, headers: {"content-type": "text/plain; charset=utf-8"}})));
});
