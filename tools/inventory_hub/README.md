# SanskaTots Inventory Hub

A local web app that tracks your stock, deducts it from your daily sales, and raises an alarm when something
falls to 30% (or a number you choose). It is separate from `pnl_studio` and `ops_hub` and shares no code with
them. Ops Hub's `daily` script **pushes each day's sales to it over HTTP**, so stock updates itself.

- Python (FastAPI) serving a plain HTML/JS page in your browser. Nothing leaves your home network.
- Data lives in one SQLite file, `data/inventory.db` (git-ignored). No server or install needed.
- There is no automated test suite, by the owner's decision.

## Start it

```bash
tools/inventory_hub/run.sh            # this computer only: http://127.0.0.1:8778 (stops when the terminal closes)
```

## Keep it running 24/7 (background service)

```bash
tools/inventory_hub/service.sh install     # once; also safe to re-run
tools/inventory_hub/service.sh status | restart | logs | key | uninstall
```

This registers a macOS launchd job: it **starts when you log in, restarts if it crashes, and survives closing
Terminal**. It also keeps the Mac awake while plugged in (`caffeinate`). It listens on your Wi-Fi, with **no
sign-in** (see below). Logs: `data/logs/server.log`.

- **After changing the code, run `service.sh restart`** (the service runs the files in this folder).
- The Mac must be **awake and logged in**. A closed lid puts a laptop to sleep (unless an external display and power are
  connected), and then the other laptop cannot reach it. Nothing gets out of sync, because there is only one database:
  the other laptop is just a browser, and the app is reachable again when the Mac wakes.
- The first time macOS may ask to allow incoming connections for Python: click **Allow**.
- It only works while both laptops are on the **same network** (a guest Wi-Fi with client isolation, or an office
  network, will block it).

## Use it from your other laptop

Open `http://<this-mac's-name>.local:8778` (or the IP address) in any browser on the same Wi-Fi. Settings shows both
addresses. **There is no sign-in**: anyone on your Wi-Fi can open the app and change stock, plain HTTP, so use it only on
a network you trust.

**To require a key later:** run `INVENTORY_AUTH=1 tools/inventory_hub/service.sh install`. The browser then asks you to
sign in (leave the user name empty, use the **access key** as the password; see it, change it or regenerate it in
Settings, or `service.sh key`; stored in `data/access_key`), and the Ops Hub file needs `"key": "..."` too.
Run `service.sh install` without it to turn the key off again.

`run.sh` uses the repo's shared `.venv` (Python 3.9) and installs `fastapi`, `uvicorn` and `openpyxl` once.
`INVENTORY_PORT` changes the port, `INVENTORY_HOST=0.0.0.0` listens on the network, `INVENTORY_AUTH=1` requires the
key, `INVENTORY_NO_BROWSER=1` skips opening the browser.

## First-time setup (all in the browser)

1. **Inventory tab → Add inventory item** for everything you hold: book, marker, duster, Meesho cover, plain
   cover, shipping label, tape, cartons, thank-you cards. Enter the stock you have now.
2. **Products tab → Add product** using the exact name Ops Hub shows in the daily report. Under *What one sale
   needs*, add or remove inventory items; each line has a quantity, **per unit sold** or **per order**, and
   optional platforms (e.g. the Meesho cover on Meesho only).
3. **Sales sync tab** → set the **go-live date** (sales before it are ignored) and the path to Ops Hub's
   `daily_history.csv` in **Settings**.

### Two kinds of inventory item

| Kind | Examples | How stock changes |
| --- | --- | --- |
| **Auto** | books, marker, duster, covers, shipping label | deducted from sales using the product's needs |
| **Manual** | tape, cartons, thank-you cards | you type the new count (*Count* or *Weekly check*); the difference is recorded |

If a manual count goes **up**, the app asks whether you bought more (a restock) or it is a correction.

## Daily routine

1. Run Ops Hub's daily script as you always do: `tools/ops_hub/daily <orders folder>`. It prints the report, **updates
   Inventory Hub by itself**, and prints the calculations (what the sales used, stock after, items to restock).
   One-time setup: copy the "Connect the daily orders script" box from Settings (just the address) into
   `tools/ops_hub/config/inventory_hub.json`.
2. Watch the bell: low stock, overdue manual counts, products not set up, platforms with no data.

The **Sales sync** tab does the same from Ops Hub's `daily_history.csv` (run `daily ... --history`), as a manual
fallback or to catch up on earlier days.

### The API the daily script calls

`POST /api/ingest/daily` with a JSON body
`{"rows": [{"date", "platform", "product", "sku", "orders", "net_units", "data"}], "dry_run": false}`
(the rows are Ops Hub's `daily_quantities` rows; add header `X-API-Key: <access key>` only if sign-in is on). It posts
only the difference from what was posted before and
returns the counts plus `report_text` (the console text) and `alarms`. `GET /api/health` checks the address and key.
A missing go-live date answers `409` with the reason.

Posting is safe to repeat. Each (day, platform, product, SKU) line remembers what it deducted, so syncing
again only posts the **difference** (late cancellations). A platform marked `no data` is never read as
"sold nothing". A recipe change applies to new postings only; days already posted keep the recipe they used.

## The alarm

Each item alarms when its stock falls to **N% of the stock right after your last restock** (opening stock,
*Add stock*, or a count raised as a restock), or to **a fixed number** you set. Example: you receive markers and
stock becomes 1,000, so the 30% alarm fires at 300 or below. The alarm clears when stock is above the level again.
A small top-up lowers the baseline, so pin a fixed number for items where that matters.

## Tabs

| Tab | Purpose |
| --- | --- |
| Dashboard | alarms, and how many of each product you can still make (and which item limits it) |
| Inventory | items, current stock, add stock, reduce, count, weekly check, archive |
| Products | products and their needs; "try it" shows what a sale would deduct |
| Sales sync | preview and post Ops Hub's sales |
| Ledger | every stock movement; manual entries can be reversed (sales are fixed by re-syncing) |
| Reorder list | everything under its alarm, grouped by supplier, copy as WhatsApp text |
| Settings | go-live date, file path, reminder days, Excel export |

## Notes and limits

- Stock on hand is the sum of the ledger; nothing is overwritten. Deleting an item or product that has history
  archives it instead.
- Stock is deducted on the **order date** (what Ops Hub reports). Returns and RTO are not handled yet.
- One location ("Home"). Amazon FBA or other warehouses are not modelled.
- A backup copy of the database is saved after every sync and once a day in `data/backups/` (newest 30 kept).
  **Export everything to Excel** is in Settings.
- Platforms are `amazon`, `flipkart` and `meesho`, as in Ops Hub.
