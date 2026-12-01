"""Runs the real Moeen FastAPI app inside the browser (Pyodide), with the scripted stand-in model.

The service worker calls `handle()` for every request under /app/, so the same service.py, rules.py, workflows,
forms and approvals answer the pages. Pyodide has no threads, so FastAPI's thread pool is replaced by a direct call."""
import asyncio
import json
import os
import sys

os.environ["LLM_PROVIDER"] = "scripted"
os.environ["LLM_CACHE"] = "0"
APP_DIR = os.environ.get("MOEEN_APP_DIR", "/app")   # where the page wrote the repo files
sys.path.insert(0, APP_DIR)
os.chdir(APP_DIR)

import anyio.to_thread  # noqa: E402


async def _run_sync(func, *args, **_kw):
    return func(*args)


async def _threadpool(func, *args, **kw):
    return func(*args, **kw)


anyio.to_thread.run_sync = _run_sync
import fastapi.concurrency  # noqa: E402
import fastapi.dependencies.utils  # noqa: E402
import fastapi.routing  # noqa: E402
import starlette.concurrency  # noqa: E402

for _m in (starlette.concurrency, fastapi.concurrency, fastapi.routing, fastapi.dependencies.utils):
    if hasattr(_m, "run_in_threadpool"):
        _m.run_in_threadpool = _threadpool

import concurrent.futures  # noqa: E402


class _InlineExecutor:
    """Tool calls run with a deadline in a thread pool; with no threads, run them now and hand back a done future."""

    def __init__(self, *a, **k):
        pass

    def submit(self, fn, *args, **kw):
        fut = concurrent.futures.Future()
        try:
            fut.set_result(fn(*args, **kw))
        except BaseException as e:  # noqa: BLE001
            fut.set_exception(e)
        return fut

    def shutdown(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


concurrent.futures.ThreadPoolExecutor = _InlineExecutor

import service  # noqa: E402

APP = service.app


async def handle(method, path, query, headers_json, body):
    raw = bytes(body.to_py()) if body is not None and hasattr(body, "to_py") else (bytes(body) if body else b"")
    headers = [(k.lower().encode("latin-1"), v.encode("latin-1", "replace")) for k, v in json.loads(headers_json)]
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "https",
             "path": path, "raw_path": path.encode(), "query_string": query.encode(), "root_path": "",
             "headers": headers, "client": ("browser", 0), "server": ("moeen.demo", 443)}
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw, "more_body": False}
        await asyncio.sleep(3600)
        return {"type": "http.disconnect"}

    out = {"status": 500, "headers": [], "body": bytearray()}

    async def send(msg):
        if msg["type"] == "http.response.start":
            out["status"] = msg["status"]
            out["headers"] = [(k.decode("latin-1"), v.decode("latin-1")) for k, v in msg.get("headers", [])]
        elif msg["type"] == "http.response.body":
            out["body"] += msg.get("body", b"")

    try:
        await APP(scope, receive, send)
    except Exception:  # noqa: BLE001 - show the error on the page instead of a blank 500
        import traceback
        out.update(status=500, headers=[("content-type", "text/plain; charset=utf-8")],
                   body=bytearray(traceback.format_exc()[-3000:].encode()))
    return [out["status"], json.dumps(out["headers"]), bytes(out["body"])]
