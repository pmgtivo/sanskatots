"""Inventory Hub - local web app. Run with tools/inventory_hub/run.sh (http://127.0.0.1:8778)."""

from __future__ import annotations

import json
import sqlite3
from contextlib import asynccontextmanager
from datetime import date
from typing import Any, Dict, Iterator, Optional

from fastapi import Body, Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import access, alerts, catalog, db, export, stock, sync
from .db import AppError

STATIC_DIR = db.ROOT / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    access.get_key()  # make sure the key exists before anything asks for it
    db.backup_if_due()
    yield


app = FastAPI(title="SanskaTots Inventory Hub", lifespan=lifespan)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse({"detail": exc.message, **exc.extra}, status_code=exc.status)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Require the access key whenever the server can be reached from the network; never cache responses."""
    if access.auth_enabled():
        verdict = access.check(request.headers, request.client.host if request.client else "?")
        if verdict == "blocked":
            return JSONResponse({"detail": "Too many wrong keys. Try again in a few minutes."}, status_code=429)
        if verdict != "ok":
            return Response("Access key required", status_code=401, headers={
                "WWW-Authenticate": 'Basic realm="SanskaTots Inventory Hub (password = access key)"'})
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


def get_conn() -> Iterator[sqlite3.Connection]:
    conn = db.connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


Conn = Depends(get_conn)
Body_ = Body(default_factory=dict)


# ----------------------------------------------------------------------------- dashboard


@app.get("/api/dashboard")
def dashboard(conn: sqlite3.Connection = Conn):
    return alerts.dashboard(conn)


@app.get("/api/notifications")
def notifications(conn: sqlite3.Connection = Conn):
    return alerts.notifications(conn)


@app.get("/api/reorder")
def reorder(conn: sqlite3.Connection = Conn):
    return alerts.reorder(conn)


# ----------------------------------------------------------------------------- inventory items


@app.get("/api/items")
def items(archived: bool = False, conn: sqlite3.Connection = Conn):
    return stock.list_items(conn, include_archived=archived)


@app.post("/api/items")
def create_item(body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    return {"id": stock.create_item(conn, body)}


@app.put("/api/items/{item_id}")
def update_item(item_id: int, body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    stock.update_item(conn, item_id, body)
    return {"ok": True}


@app.delete("/api/items/{item_id}")
def delete_item(item_id: int, force: bool = False, conn: sqlite3.Connection = Conn):
    return {"result": stock.delete_item(conn, item_id, force)}


@app.post("/api/items/{item_id}/restore")
def restore_item(item_id: int, conn: sqlite3.Connection = Conn):
    stock.restore_item(conn, item_id)
    return {"ok": True}


@app.post("/api/items/{item_id}/stock")
def item_stock(item_id: int, body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    stock.stock_action(conn, item_id, body)
    return {"ok": True}


@app.post("/api/bulk-count")
def bulk_count(body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    return {"updated": stock.bulk_count(conn, body.get("entries") or [])}


# ----------------------------------------------------------------------------- products and needs


@app.get("/api/products")
def products(archived: bool = False, conn: sqlite3.Connection = Conn):
    return catalog.list_products(conn, include_archived=archived)


@app.post("/api/products")
def create_product(body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    return {"id": catalog.create_product(conn, body)}


@app.put("/api/products/{product_id}")
def rename_product(product_id: int, body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    catalog.rename_product(conn, product_id, body.get("name"))
    return {"ok": True}


@app.delete("/api/products/{product_id}")
def delete_product(product_id: int, conn: sqlite3.Connection = Conn):
    return {"result": catalog.delete_product(conn, product_id)}


@app.post("/api/products/{product_id}/restore")
def restore_product(product_id: int, conn: sqlite3.Connection = Conn):
    catalog.restore_product(conn, product_id)
    return {"ok": True}


@app.post("/api/products/{product_id}/needs")
def add_need(product_id: int, body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    return {"id": catalog.add_need(conn, product_id, body)}


@app.post("/api/products/{product_id}/copy-needs")
def copy_needs(product_id: int, body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    n = catalog.copy_needs(conn, product_id, int(body.get("from_id") or 0), bool(body.get("replace")))
    return {"copied": n}


@app.put("/api/needs/{need_id}")
def update_need(need_id: int, body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    catalog.update_need(conn, need_id, body)
    return {"ok": True}


@app.delete("/api/needs/{need_id}")
def delete_need(need_id: int, conn: sqlite3.Connection = Conn):
    catalog.delete_need(conn, need_id)
    return {"ok": True}


# ----------------------------------------------------------------------------- ledger


@app.get("/api/ledger")
def ledger(item_id: Optional[int] = None, kind: Optional[str] = None, limit: int = 100, offset: int = 0,
           conn: sqlite3.Connection = Conn):
    return stock.ledger_list(conn, item_id, kind, min(max(limit, 1), 500), max(offset, 0))


@app.post("/api/ledger/{ledger_id}/reverse")
def reverse(ledger_id: int, conn: sqlite3.Connection = Conn):
    stock.reverse_entry(conn, ledger_id)
    return {"ok": True}


# ----------------------------------------------------------------------------- sales sync


@app.post("/api/sync/preview")
def sync_preview(body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    return sync.preview(conn, body.get("csv_text"), bool(body.get("use_saved_path")))


@app.post("/api/sync/apply")
def sync_apply(body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    return sync.apply(conn, body.get("csv_text"), bool(body.get("use_saved_path")))


@app.get("/api/health")
def health():
    return {"ok": True, "app": "inventory-hub", "auth": access.auth_enabled()}


@app.post("/api/ingest/daily")
def ingest_daily(body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    """Called by Ops Hub's daily script: {"rows": [{date, platform, product, sku, orders, net_units, data}], "dry_run": false}.
    Posts the rows (only the difference from what was posted before) and returns the console text to print."""
    rows, problems = sync.rows_from_json(body.get("rows"))
    dry_run = bool(body.get("dry_run"))
    if sync.go_live(conn) is None:
        raise AppError(sync.NEED_GO_LIVE_TEXT, 409)
    out = sync.preview_rows(conn, rows, problems) if dry_run else sync.apply_rows(
        conn, rows, problems, str(body.get("source") or "Ops Hub daily"))
    report = alerts.ingest_report(conn, out, dry_run)
    out.update(dry_run=dry_run, report_text=report["text"], alarms=report["alarms"])
    return out


# ----------------------------------------------------------------------------- settings, export


def _settings(conn: sqlite3.Connection) -> Dict[str, Any]:
    last = db.get_setting(conn, "last_sync")
    return {
        "go_live_date": db.get_setting(conn, "go_live_date") or "",
        "history_path": db.get_setting(conn, "history_path") or "",
        "stale_days": stock.default_stale_days(conn),
        "last_sync": json.loads(last) if last else None,
        "database": str(db.DB_PATH),
        "backups": str(db.BACKUP_DIR),
        "network": access.network_info(),
        "access_key": access.get_key() if access.auth_enabled() else "",
    }


@app.put("/api/access-key")
def put_access_key(body: Dict[str, Any] = Body_):
    """Set your own key, or send an empty key to generate a new one. Clients using the old key must be updated."""
    return {"access_key": access.set_key(str(body.get("key") or ""))}


@app.get("/api/settings")
def get_settings(conn: sqlite3.Connection = Conn):
    return _settings(conn)


@app.put("/api/settings")
def put_settings(body: Dict[str, Any] = Body_, conn: sqlite3.Connection = Conn):
    if "go_live_date" in body:
        text = str(body["go_live_date"] or "").strip()
        if text:
            try:
                date.fromisoformat(text)
            except ValueError:
                raise AppError("Go-live date must look like 2026-12-31")
        db.set_setting(conn, "go_live_date", text)
    if "history_path" in body:
        db.set_setting(conn, "history_path", str(body["history_path"] or "").strip())
    if "stale_days" in body:
        days = stock.num(body["stale_days"], "Reminder days", minimum=0)
        db.set_setting(conn, "stale_days", int(days))
    return _settings(conn)


@app.get("/api/export.xlsx")
def export_xlsx(conn: sqlite3.Connection = Conn):
    name = f"inventory_{db.now_ist():%Y-%m-%d_%H%M}.xlsx"
    return Response(export.build(conn), headers={"Content-Disposition": f'attachment; filename="{name}"'},
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
