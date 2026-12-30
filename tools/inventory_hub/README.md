# SanskaTots Inventory Hub

A local web app that tracks your stock, deducts it from your daily sales, and raises an alarm when something
falls to 30% (or a number you choose). It is separate from `pnl_studio` and `ops_hub`: it shares no code with
them and only **reads Ops Hub's `daily_history.csv`**.

- Python (FastAPI) serving a plain HTML/JS page in your browser. Nothing leaves your computer.
- Data lives in one SQLite file, `data/inventory.db` (git-ignored). No server or install needed.
- There is no automated test suite, by the owner's decision.

## Start it

```bash
tools/inventory_hub/run.sh            # opens http://127.0.0.1:8778
```

Optional alias (add to `~/.zshrc`): `alias stock='~/sourcecode/Deethya/sanskatots/tools/inventory_hub/run.sh'`

`run.sh` uses the repo's shared `.venv` (Python 3.9) and installs `fastapi`, `uvicorn` and `openpyxl` once.
`INVENTORY_PORT` changes the port; `INVENTORY_NO_BROWSER=1` skips opening the browser.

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

1. In Ops Hub: `tools/ops_hub/daily <orders folder> --history` (keeps every day in `daily_history.csv`).
2. Inventory Hub → **Sales sync** → *Preview saved file* → check the changes → *Post to stock*.
3. Watch the bell: low stock, overdue manual counts, products not set up, platforms with no data.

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
