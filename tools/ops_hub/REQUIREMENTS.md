# SanskaTots Ops Hub — Requirements

| | |
| --- | --- |
| Status | Draft v0.8 — **Label Studio and the core of the Daily Order Analysis are implemented** (see §14 and the README); the remaining items are listed there |
| Changes | **v0.2:** Daily Order Analysis is quantities only (what sold, how many, including products that sold zero); all profit, cost, fee and ad logic removed. **v0.3:** the thank-you note is Meesho-only and its main purpose is an honest review request; compliance rules allow a neutral request and block incentives, rating dictation, gating and off-Meesho routing. **v0.4:** per-platform input/output contract made explicit; new optional **group by product → one PDF per product**. **v0.5:** **every output label is 4x6**; the Meesho label is **never trimmed or restyled** (a 4x6 label is kept exactly, an A4 sheet is scaled whole so the invoice and product name stay) and the note goes **only into the empty space below**; the note is **English only** and carries a **folded-hands (namaskara) doodle**; the tool **notices new SKUs/products, asks for approval and saves them to config**. **v0.6:** every generated file carries the run's **date and time**; the daily report has **no comparisons** (no yesterday / last-week / 7-day / 30-day figures, no sharp-drop alert); **no side files by default** - the daily report is printed only, and the markdown, CSVs, history and label manifests are opt-in flags. **v0.7:** runs on **Windows** as well as macOS (`labels.bat`, `daily.bat`, `setup_windows.bat`, cross-platform `hub.py` with a private `.venv`; Windows-safe file names, path-length and locked-file handling); PyMuPDF is pinned to 1.x. **v0.8:** `ops_hub` carries its own copy of the SKU catalogue (`config/catalog.json`), so the folder can be exported by itself. |
| Date | 14 Dec 2026 |
| Owner | Prashanth (Deethya Enterprises / SanskaTots) |
| Replaces / absorbs | `shipping_label_cropper`, `amazon_label_packer`, `myOrdersNotPickedUpTool`, the daily part of `order_command_center` |
| Works alongside | `pnl_studio` (monthly P&L and GST — profit stays there) |

---

## 1. Purpose

One local tool for the daily seller routine:

1. **Label Studio** — turn the raw label PDFs from Amazon, Flipkart and Meesho into print-ready **4x6** labels in one run:
   Amazon labels get the product name and qty written on them, Flipkart "label + invoice" A4 pages are cropped to 4x6,
   and Meesho labels are kept whole (nothing trimmed) with a static **thank-you and review-request note** added in the
   empty space below. Optionally, **group by product** so each product that sold gets its own PDF (e.g. 50 orders,
   20 of them Montessori → one file with those 20 labels).
2. **Daily Order Analysis** — at the end of the day, answer: *which products sold, how many units in how many
   orders, in which quantities, on which platform — and which products sold **zero**.*

The two halves share one product catalogue and one order record, so a label printed in the morning and the
quantities reported in the evening describe the same orders.

---

## 2. Current state (what exists today)

| Tool | What it does | Limits that matter for the merge |
| --- | --- | --- |
| `tools/shipping_label_cropper` | Crops Delhivery, Flipkart and Meesho "label + invoice" A4 pages to 4x6; vector or raster; batch and `--merge`; manual `--region` | Crops only. Reads no order data. CLI only. |
| `tools/amazon_label_packer` | Pairs Amazon label page with its invoice page, reads title/SKU/qty, writes `QTY n \| title [SKU]` in the blank area, merges everything | Amazon only. A4 only. Pairs by page order. Text is forced to Latin-1 (`latin()` drops other scripts). Titles cut at 90 chars. |
| `myOrdersNotPickedUpTool` | Reads Meesho label PDFs, extracts sub-order IDs, groups by courier, writes the Meesho complaint `.xlsx` | Opens the same PDFs as the cropper but is a separate tool. |
| `tools/pnl_studio` | Monthly P&L from **settlement** reports, returns analysis, GST pack. Holds the SKU → book catalogue (`config/catalog.json`). FastAPI on `127.0.0.1:8777`, adapters for Amazon/Flipkart/Meesho | Month granularity; settlement data arrives days to weeks late, so it cannot say what sold *today*. Remains the home of all profit numbers. |
| `tools/order_command_center` | Chrome extension: order import, pack-and-ship pipeline, estimated profit | Keeps its **own** SKU list and cost table in the browser (a second source of truth). |

Overlap: three tools open the same PDFs; two tools keep their own SKU lists.

---

## 3. Findings from the analysis (these drive the requirements)

| # | Finding | Evidence | Consequence |
| --- | --- | --- | --- |
| F1 | **Label PDFs are also order data.** A Meesho label carries SKU, qty, sub-order ID, courier, AWB, customer first name, state, prepaid/COD. | Meesho `Sub_Order_Labels_*.pdf` (15 pages, 3 couriers) | Labels can feed the order record and enable "labels printed vs orders received" reconciliation. |
| F2 | **Meesho label layouts.** The only Meesho sample in the repo is the **A4 "label + invoice"** version, identical across couriers (Delhivery, Xpress Bees, Shadowfax): label block, `Product Details` row (SKU / Size / Qty / Color / Order No.), then tax invoice; content ends at ≈614 pt of 842 pt, so ≈27% of that A4 page is blank. Your daily input is the **4x6** version, for which there is **no sample in the repo**, so free space at the bottom of a 4x6 label cannot be assumed. | Rendered sample pages; your v0.4 brief | The bottom note must work **with or without blank space**: use free space if there is enough, otherwise scale the label slightly and keep the page exactly 4x6 (LB-17, TY-4). A 4x6 Meesho and an A4 Flipkart sample are needed (Q14). |
| F3 | **Marketplaces allow an honest review request, but not incentives, rating dictation, review gating or routing the buyer elsewhere.** Meesho: you may invite honest feedback; you may not offer money, gifts, discounts or cashback for a review, ask for five stars, or put phone numbers/URLs/QR codes that take the buyer off Meesho; the label and barcode must stay clear. Amazon applies the same principles (neutral requests fine; incentives, sentiment-steering and external links prohibited) but is out of scope for the note. (Sources are third-party seller guides and forum posts, **not Meesho's official policy text** — verify in the Supplier Panel.) | Web search, Dec 2026 | The note is built around one neutral, honest-review request, and the tool must **enforce** the boundary (TY-6, TY-9). |
| F4 | **Non-English text is not supported on labels.** `latin()` in `pack_labels.py` strips everything outside Latin-1 and base-14 PDF fonts have no Hindi/Kannada. Decision (v0.5): the Meesho note is **English only**, so no Unicode font is needed; Amazon product lines stay Latin-1 (other scripts are transliterated). | `pack_labels.py:116`; your v0.5 brief | The lint rejects non-English note text (TY-10). |
| F5 | **Time zones differ by platform.** Amazon exports are UTC; "today" for the business is IST. | `pnl_studio` README ("Amazon times are UTC") | A single IST day boundary must be applied to every source. |
| F6 | **Customer PII sits in the working files** (names, addresses, phones on labels and the Amazon orders report). `.gitignore` covers only `/labels_sample_files`; `Sales/`, `Labels/` are not ignored. | `.gitignore`, `Sales/Amazon Orders Apr-Jun-26.xlsx` columns | The tool must be local-only and keep its working data in a git-ignored folder. |
| F7 | **Zero-sold rows need a product master, and the catalogue is not one yet.** `catalog.json` maps 30 SKUs to 10 books but has no product list, no `active` flag and no "listed on" platforms. One book sells under up to 5 SKUs (Shloka and Mantras: 5, incl. Amazon auto-generated codes like `4Z-QLDD-V8B2`), so quantities must roll up by book. **3D Paper Toy Crafts** and **A-Z Alphabet Tracing Vocabulary** have listing reports but no catalogue entry, so they could never appear as zero. | `tools/pnl_studio/config/catalog.json`; `Products/Listing Reports/` | Rows are built **from the product master, not from the day's orders**; the master needs `active` and `listed_on`, and new products must be easy to add. |
| F8 | **A zero can be false.** Each platform export is a separate manual download; if one is missing, or it ends before the day does, every product looks like "0 sold". Example: the Nov-2026 Flipkart reports ran 01–18 Nov only. | Flipkart Nov P&L ("Partial month … 01 Nov to 18 Nov") | The report must tell **0 sold** apart from **no data**. |
| F9 | **Ordered ≠ sold.** Meesho Nov-2026: 439 orders became 401 units sold after 26 returns and 12 RTO (≈8.7%). Cancellations and returns arrive after the day ends. | Meesho Nov P&L §3 | The daily figure is **ordered units**, labelled as such, with cancellations shown separately and an "as of" time; it will not equal `pnl_studio` units exactly. |
| F10 | **The Amazon `Orders` export has no status column** (the `Sales/Amazon Orders Apr-Jun-26.xlsx` header lists `order-id … sku … quantity-purchased … ship-state`, no `order-status`). The *All Orders* report does carry status and is already a known report type in `pnl_studio`. | xlsx header; `pnl_studio` README | Use the Amazon **All Orders** report for the daily analysis so cancelled lines can be identified (verify with a real export). |
| F11 | **Ratings drive Meesho visibility, so a review request cuts both ways.** Per third-party seller guides, a catalog rating of ~4.0+ and a 1–2-star share (Quality Score) under ~15% keep full feed eligibility; one guide estimates a polite non-incentivised insert lifts review rate by ~15% (unverified). More reviews also surface more low ratings on weak products. | Seller guides, Dec 2026 (unofficial) | Ask **every** buyer, never a filtered subset (TY-9); treat review volume as informational (TY-15), and fix product problems rather than steer who reviews. |
| F12 | **An Amazon label is a 4x6 label drawn on an A4 page.** Measured on the repo sample: label content 561 × 842 pt, ratio 1.5 (= 6/4), with an internal blank gap where the current tool writes its `QTY \| title [SKU]` box. | `Labels/amazon 1.pdf` (page 1) | Converting Amazon to 4x6 is a lossless uniform scale (vector kept), so **every platform can output exactly 4x6** and per-product files stay printable on one printer setting. |

Volume today (Nov-2026): Meesho 439 orders (≈14.6/day), Amazon 135 (≈4.5/day), Flipkart 70 in 18 days (≈3.9/day) → **≈23 orders/day**. Design target: **250 orders/day** (10×; the strategy folder already plans for 100/day on Meesho alone).

---

## 4. Goals, non-goals, users

**Goals**

- G1. One drop-and-go label workflow for all three platforms: every label out as 4x6, a static thank-you and review note on Meesho labels, and an optional **one PDF per product** mode.
- G2. A reliable end-of-day **quantity report**: for every active product in the catalogue — including those that sold zero — orders, units and quantity mix, by platform.
- G3. One product/SKU catalogue shared by labels, daily analysis and `pnl_studio` (a copy travels with `ops_hub`, CM-3).
- G4. Daily counts that reconcile to the platforms' own order counts, with nothing silently dropped.

**Non-goals (v1)**: profit, cost, fee, ad or revenue calculations in the daily analysis (they stay in `pnl_studio`, monthly); thank-you/review notes on Amazon or Flipkart labels; incentivised, rating-dictating or filtered ("gated") review requests; creating labels/AWBs or booking pickups (platforms do this); GST filing; multi-user, cloud sync or accounts; scraping seller panels with credentials.

**User**: one founder-operator, macOS **and Windows**, ~25 orders/day, prints 4x6 thermal and/or A4, comfortable with a local browser app and CLI.

**Success measures (proposed targets — confirm)**

| Measure | Target |
| --- | --- |
| Time from "files downloaded" to "print-ready PDF" | ≤ 2 min for 100 labels, ≤ 3 clicks |
| Daily report ready | ≤ 1 min after dropping the day's order files |
| Orders in daily report vs platform order count for the day | 100% match (no silent drops; unmapped SKUs shown, not hidden) |
| Active catalogue products present in the report (zero rows included) | 100% |
| Labels with obscured/unreadable barcode | 0 |

---

## 5. Definitions

| Term | Definition |
| --- | --- |
| **Day** | Midnight-to-midnight **IST**. Every source is converted to IST (F5). Cut-off hour configurable (default 00:00). |
| **Order line** | One SKU on one order (platform sub-order / order-item). Orders with several lines are split into lines. |
| **Today's orders** | Order lines **placed** on the day (same cohort rule as `pnl_studio`). |
| **Ordered units** | Sum of `quantity` over all lines placed on the day. |
| **Cancelled units** | Ordered units on lines the platform marks cancelled. |
| **Net units** | Ordered − cancelled. This is the headline "how many sold" number. Returns/RTO that happen later are **not** deducted (F9). |
| **Product master** | The catalogue's list of **books** (products), each with its SKUs, an `active` flag and the platforms it is `listed_on`. |
| **Zero-sold product** | An active product (on a platform where it is listed) with 0 net units in the selected period. Always shown as an explicit row. |
| **No data** | A platform whose export does not cover the selected day. Shown as `no data`, never as 0 (F8). |
| **Qty mix** | For a product: number of orders having qty 1, 2, 3, 4+ (e.g. "12 orders × 1, 3 orders × 2"). |

---

## 6. Functional requirements

Priority: **M** = must (v1), **S** = should (v1 if cheap, else v1.1), **C** = could (later). IDs are for traceability.

### 6.1 Common platform (CM)

| ID | Pri | Requirement |
| --- | --- | --- |
| CM-1 | M | Single local app launched by one command/alias (like `pnl`), binding to `127.0.0.1`, opening the browser. No internet calls at runtime. |
| CM-2 | M | Drag-and-drop **and** folder intake for PDFs, `.csv`, `.xlsx`, `.txt`. File type and platform are detected by **content**, not file name or folder (same principle as `pnl_studio`). |
| CM-3 | M | **One catalogue**: `tools/pnl_studio/config/catalog.json` is the original; **v0.8:** `tools/ops_hub/config/catalog.json` is an exact copy so the `ops_hub` folder can be exported on its own. The tools read the copy first and the original only if the copy is missing; `hub.py check` flags when the two differ. Approved new SKUs go to `config/product_names.json`, never into either catalogue. |
| CM-4 | M | **New-SKU / new-product approval (smart learning).** The tool notices any SKU that is in neither the catalogue nor the saved names, **suggests** a product (an existing one when the label title clearly names it, otherwise a tidy name derived from the title), and **asks for approval before saving anything**: yes / edit the name / map to an existing product / not now / stop asking. Approved SKUs are written to the tool's config (`config/product_names.json`) and never asked again; the shared `pnl_studio` catalogue is not modified (it needs a cost per SKU). Without a terminal it only warns; `--yes` accepts the suggestions and `--product SKU=Name` names one for a single run. |
| CM-5 | M | Re-processing the same file is **idempotent**: lines are updated, not duplicated (dedupe by platform order-item ID; files by hash). |
| CM-6 | M | Every run writes outputs into a dated folder and never overwrites an existing file without confirmation. Suggested layout: `Operations/<YYYY-MM-DD>/{Labels,Reports,Inputs}/`. |
| CM-7 | M | Working data (inputs with PII, SQLite/JSON state, outputs) lives under a **git-ignored** path; the tool adds the ignore rule or refuses to run if the path is tracked (F6). |
| CM-8 | S | Settings screen: printer profile (4x6 thermal / A4), default output size, IST cut-off, the static thank-you note text and language, group-by-product defaults, alert thresholds, "purge customer data older than N days". |
| CM-9 | S | Existing CLIs (`crop_labels.py`, `pack_labels.py`, `meesho_not_picked_up.py`) keep working as thin wrappers over the shared engine, so scripts/habits do not break. |
| CM-10 | C | Watch folder: auto-process new PDFs/CSVs dropped in `~/Downloads/...`. |
| CM-11 | C | One-click backup/export of catalogue, settings, history. |

### 6.2 Daily Order Analysis — quantities (DA)

The report starts from the **product master** and joins the day's orders onto it, so a product with no orders
still gets a row. It never starts from the orders alone.

#### 6.2.1 Inputs and rules

| Platform | Order source for "today" | Fields the daily report uses | Notes |
| --- | --- | --- | --- |
| Amazon | Seller Central → Orders → Order Reports → **All Orders** (F10) | order-id, order-item-id, purchase-date, sku, quantity-purchased, order status, ship-state, payment-method | `purchase-date` is UTC → IST (DA-2). |
| Flipkart | Seller Hub → Orders → Download (`Orders` sheet) | order_item_id, order_date, sku, quantity, order_item_status, cancellation fields, `dispatch_by_date`, courier | Has no price column; none is needed here. |
| Meesho | Supplier Panel → Orders report CSV | Sub Order No, Order Date, SKU, Quantity, Customer State, `Reason for Credit Entry` (status) | One row per sub-order. |
| Any | Label PDFs processed in Label Studio (F1) | order id, SKU, qty, courier, state, prepaid/COD | Used for reconciliation (LB-16), not as the primary count. |

| ID | Pri | Requirement |
| --- | --- | --- |
| DA-1 | M | Ingest order exports for Amazon, Flipkart, Meesho into the canonical order schema already used by `pnl_studio` (`platforms/base.py` `ORDER_COLUMNS`), extended with `ship_by`, `courier`, `awb`, `source_kind`. Reuse the adapters; add "daily orders" variants rather than a parallel model. Money columns are carried if present but are neither required nor shown. **Implemented (v0.5):** the loader keeps only the fields it needs, and **label PDFs are also accepted as the source** (each label = one order with its SKU and quantity; the whole folder is the day's label batch, or `--by-order-date`); an order export for a platform takes precedence over that platform's labels; earlier days come from `daily_history.csv` when only labels are available. |
| DA-2 | M | Convert all timestamps to IST before assigning the day (F5). |
| DA-3 | M | Date picker: any single day, range, or "today"; plus MTD, last 7 days, last 30 days. Re-running a past day uses the latest data (cancellations change after the day ends). Report carries an **"as of" timestamp**. |
| DA-4 | M | **Cancelled** lines are counted separately (orders and units) and excluded from net units. If a platform's export cannot show cancellations, the report says "cancellations not available for <platform>" instead of implying none. |
| DA-5 | M | **Product master drives the rows.** Every `active` book appears with all its SKUs, whether or not it sold. Rows are never generated from sales alone. |
| DA-6 | M | **Zero rows at every level:** book, SKU, and book × platform. A zero is shown as `0`; a platform on which the book is not `listed_on` shows `–`; a platform with no data for the day shows `no data` (DA-7). |
| DA-7 | M | **Zero vs missing data (F8):** a platform counts as covered only if a loaded file contains orders on or after the end of the selected day or is explicitly marked complete. Otherwise its column shows `no data` and the headline carries a warning. A zero is never printed for a platform that was not loaded. |
| DA-8 | M | **Unmapped SKUs** appear as their own rows ("Unmapped: <SKU>") with quantities and a *Map it* action (CM-4), so that totals equal the platform counts. |

#### 6.2.2 Report content

| ID | Pri | Section | Content |
| --- | --- | --- | --- |
| DA-10 | M | **Headline** | Orders, net units, cancelled (orders/units), average units per order; **"N of M products sold, K sold zero"**; platform split of orders and units; MTD units. **No comparison** with yesterday, last week or the 7-day average (dropped in v0.6). |
| DA-11 | M | **Product quantity table (main view)** | One row per book from the master: orders, ordered units, cancelled units, **net units**, **qty mix** (1 / 2 / 3 / 4+ orders), net units per platform, share of the day's units. Sold products first (net units, descending), then a **"Sold nothing today"** group listing every zero product with its *last sold* date, so a usual best-seller with zero today stands out. No yesterday / 7-/30-day columns (v0.6). |
| DA-12 | M | **SKU drill-down** | Expand a book to each of its SKUs (zero SKUs included), by platform, down to the order lines. |
| DA-13 | M | **Product × platform matrix** | Net units per book per platform, with `0`, `–` (not listed) and `no data` as defined in DA-6/7. |
| DA-14 | M | **Platform split** | Orders, net units, cancelled, products sold, products at zero — for Amazon / Flipkart / Meesho (+ Direct/Other if added). |
| DA-15 | M | **Quantity distribution** | Day-level count of orders with 1, 2, 3, 4+ units, and the multi-line orders (several SKUs in one order). |
| DA-16 | M | **Data-quality strip** | Files used and their coverage/as-of time per platform; lines read vs lines counted; unmapped-SKU units; unknown statuses; platforms with `no data`; products added to the master today. |
| DA-17 | S | **Order status board** | New / awaiting label / ready to ship / shipped / cancelled for the day, and **ship-by due today / overdue** (Flipkart `dispatch_by_date`, Meesho/Amazon ship-by where present). |
| DA-18 | S | **Geography & payment** | Top states by units; prepaid vs COD share of units. |
| DA-19 | S | **Trend** | 30-day daily net units (total, per product, per platform), 7-day moving average, weekday pattern, best/worst sellers, **zero-sale streaks** per product. |
| DA-20 | C | **Stock cover** | Net units vs stock on hand and days of cover per book (needs a stock input; AD-6). |

#### 6.2.3 Alerts

| ID | Pri | Alert |
| --- | --- | --- |
| DA-30 | M | **Data not trustworthy:** a platform with `no data`, unmapped-SKU units, or unknown statuses — shown at the top of the report. |
| DA-31 | S | **Stopped selling:** a product whose 30-day average is ≥ X units/day (default 0.5) and that has sold 0 in the last N days (default 3). Shows *last sold* date and platform. Often means a suppressed listing, stock-out or lost buy box. |
| DA-32 | — | **Sharp drop** — **removed in v0.6** (it compared the day with the 7-day average; comparisons are not wanted in the daily report). |
| DA-33 | S | **Dispatch risk:** lines due to ship today not yet labelled/shipped; lines past ship-by. |

#### 6.2.4 Outputs

| ID | Pri | Requirement |
| --- | --- | --- |
| DA-40 | M | On-screen dashboard (sections DA-10…DA-16). |
| DA-41 | M | Markdown report as an **opt-in** file (`--md`), named `daily_orders_<date>_<time>.md`, in the house style of the existing reports (tables, "assumptions" footer). Not written by default. |
| DA-42 | M | CSV exports as **opt-in** files (`--csv`): (a) day × platform × book × SKU quantities including zero rows, (b) order lines; named with date and time. Not written by default. |
| DA-43 | S | Short **WhatsApp-style text summary** (≈10 lines) to copy/paste. |
| DA-44 | S | Print-clean PDF of the report. |
| DA-45 | M | **Daily history**, opt-in (`--history`): one snapshot row per day / platform / book / SKU, **including zero rows and a `data_present` flag**, in the one fixed file `daily_history.csv`, so "last sold" and month to date also work for label-only runs. Not written by default. |

The report contains **no money columns** (no ₹, revenue, cost, fee, ad or profit figures).

Illustrative layout (numbers made up, rows abbreviated):

```
SanskaTots — Daily Sales Quantities · Mon 14 Dec 2026 · as of 21:30 IST
Orders 24 · Net units 27 · Cancelled 2 orders / 2 units · 7 of 10 products sold, 3 sold zero
Amazon 5 orders / 6 units · Flipkart 4 / 4 · Meesho 15 / 17     MTD 365 units

Product                       Orders  Units  Qty mix        Amz  Flp  Mee
Montessori Busy Book               8      9   7×1, 1×2        2    1    6
All In One Busy Book               4      4   4×1             1    1    2
…
— Sold nothing today —
Animals Busy Book                  0      0   —               0    0    0
Learn Kannada Book                 0      0   —               0    0    0   ⚠ no sale in 9 days
3D Paper Toy Crafts                0      0   —               –    0    0   (new in master)
```

### 6.3 Label Studio (LB)

One pipeline for every platform. Input is the same each day: **the raw label PDFs from all platforms, dropped together**.

```
raw PDFs (all platforms) → detect platform per page → extract order record (SKU, qty, …) → transform to 4x6 (crop / write line / add note)
      → [optional: group by product] → merge → ONE PDF (default) or ONE PDF PER PRODUCT → manifest
```

**Input / output contract per platform**

| Platform | Raw input (as downloaded) | Processing | Output page |
| --- | --- | --- | --- |
| **Meesho** | A4 "label + invoice" sheet (or a 4x6 label), one page per label | **Nothing trimmed or restyled:** a 4x6 label is kept exactly as it is; an A4 sheet is scaled **whole** (label, invoice, product name) onto a 4x6 page. Add the **static thank-you and review-request note with the folded-hands doodle only in the empty space below the content** (§6.4); if there is not enough empty space the label is left as is and a warning is shown | 4x6 |
| **Flipkart** | A4 page: label (top) + tax invoice (bottom) | **Convert to a 4x6 label**; invoice discarded; no note | 4x6 |
| **Amazon** | Per order: label page + invoice page(s) | Read product name, SKU and qty from the invoice; **write `QTY n \| product [SKU]` on the label** (as the current tool does); invoice discarded | 4x6 |
| Delhivery / other courier | A4 page with a bordered label card | Crop to 4x6 | 4x6 |
| Unrecognised | anything else | Pass through unchanged, warn | unchanged |

| ID | Pri | Requirement |
| --- | --- | --- |
| LB-1 | M | Accept mixed raw PDFs from all platforms in one run (any page count, folders recursively). Detect platform **per page/pair** — Amazon (label + invoice pair), Flipkart (label + invoice on A4), Meesho (4x6 label, or A4 label + invoice with `Product Details` + `TAX INVOICE`), Delhivery bordered card, already-4x6 — and apply the contract above. Unknown layout → pass-through unchanged with a visible warning. |
| LB-2 | M | **Extract an order record** from every label: platform, order/sub-order ID, AWB, courier, **SKU(s)** (mandatory — grouping depends on it, GP-2), qty, title, state/pincode, prepaid/COD, source file and page. Amazon title/SKU/qty come from the paired invoice page; Meesho/Flipkart from the label's own product block (to verify on 4x6 Meesho and A4 Flipkart samples, Q14). **Customer name and address are not extracted or stored** (not needed; PII). |
| LB-3 | M | **Pairing by key, not just order:** Amazon label↔invoice matched on order ID, falling back to page order; mismatch is a warning, not a silent mis-write (today's tool pairs by page order only). |
| LB-4 | M | **Size:** every output page is exactly **4x6** by default, for all platforms (one printer setting, and per-product files mix platforms). Amazon's label is a 4x6 label on an A4 page (F12), so converting it is a uniform scale. Other sizes (A4 no-crop, A5, A6, custom) remain run options. Keep all existing options: vector (default) vs raster DPI, sharpen/contrast/mono, `contain`/`stretch`, margin, pad, manual `--region`. |
| LB-5 | M | **Product line on Amazon labels** (`QTY n \| product [SKU]`) using **`amazon_label_packer`'s font logic**: the largest font that fits a blank band of the label, between 13 pt and 7.5 pt on the original A4-sized label — **scaled by the same factor as the label** (≈ 6.4 pt down to 4 pt on 4x6) — so a single item is one small line and several items (or long titles) shrink to fit. Titles are cut at 90 characters by default. If no blank band fits, use the reserved bottom band (LB-17) with the largest font that fits. Never covers barcode, QR, address or sorting codes (verified pixel-wise in the tests). Optional for Flipkart/Meesho, **off by default** (their labels already carry SKU/qty — to verify, Q14). |
| LB-6 | M | **Multi-quantity / multi-item emphasis:** on Flipkart and Amazon labels, qty ≥ 2 and multi-line orders get a clear banner ("QTY 2", "MULTI-ITEM: 3 items") — wrong-quantity packing is a known return reason. Meesho pages are left as Meesho made them (they already show Qty in the Product Details row). |
| LB-7 | M | **Text handling:** titles on the Amazon line wrap instead of being cut at 90 characters (truncation configurable); non-Latin characters in titles are transliterated. The Meesho note is English only (TY-10), so no embedded Unicode font is required in v1. |
| LB-8 | M | Output **by default: one merged print-ready PDF** per run, named `labels_<date>_<time>_<N>-orders.pdf` (e.g. `labels_2026-12-14_233746_20-orders.pdf`), in input order. With the group option (GP-1) the run produces one PDF per product instead. **Only PDFs are written** - the manifest CSVs are opt-in (`--manifest`, GP-8). |
| LB-9 | M | Validation report per run: pages in vs labels out, labels without invoice, invoices without label, duplicates (same AWB/order twice — skipped and listed), pages passed through, parse confidence per page. |
| LB-10 | S | **Barcode integrity check:** decode the barcode/QR before and after processing; flag any page where the value differs or cannot be read (guards against a note/strip ever hurting scanning). |
| LB-11 | C | Other sort/group keys beyond product: by courier (pickup hand-over), by platform, by SKU; optional separator pages. Grouping by **product** is GP-1…GP-9. |
| LB-12 | S | **Pick list page** at the front (optional): SKU × qty per platform, orders and units, courier counts. This doubles as the day's dispatch summary. |
| LB-13 | S | **Preview & overrides:** thumbnails of every output page with status; exclude a page, nudge/set the crop region or note position, re-run one page. |
| LB-14 | S | **Not-picked-up helper** (absorbs `myOrdersNotPickedUpTool`): from any Meesho label set, list sub-order IDs grouped by courier, copy as comma-separated, export `My-orders-are-not-picked-up-yet-<Courier>.xlsx/.csv`. New couriers added via config. |
| LB-15 | S | **Layout-drift guard:** if a platform changes its label template and extraction confidence drops, the run stops that platform's pages with a clear message instead of writing wrong data. |
| LB-16 | C | Per-platform "label ↔ order report" reconciliation: labels printed vs orders received (feeds DA-17/DA-33). |
| LB-17 | M | **Reserved bottom band** (used by the Amazon product line): if the label has no blank area big enough, scale the whole label uniformly (floor **85%**, centred) to free a band, so the page stays **exactly 4x6**. If the text still cannot fit legibly (≥ 7 pt), flag the page rather than silently enlarging it. Not used for Meesho, whose page is never scaled (TY-4). |

### 6.3.1 Group by product — one PDF per product (GP)

An **optional** switch (`--group product`, alias `--sort product`; UI toggle "One PDF per product"). Same input as always: the raw labels from all platforms together.
Example: 50 orders of which 20 are Montessori Busy Book (spread over Amazon, Flipkart and Meesho) → one PDF containing exactly those 20 labels, and likewise one PDF for every other product that sold.

| ID | Pri | Requirement |
| --- | --- | --- |
| GP-1 | M | **Off by default.** Without it the run produces the single merged PDF (LB-8). With it, the run produces **one PDF per product that has at least one label**, instead of the merged file. |
| GP-2 | M | **Product = catalogue book**, resolved from each label's SKU through the shared catalogue (CM-3). All SKUs of one book — including platform-specific and Amazon auto-generated SKUs — land in the same file. |
| GP-3 | M | **All platforms inside each product file.** Amazon, Flipkart and Meesho labels of that product are combined, all 4x6. Order inside a file: platform (Amazon → Flipkart → Meesho), then courier, then input order (stable); configurable. The Meesho note appears only on the Meesho pages. |
| GP-4 | M | **Only products that sold:** a product with no labels in the run gets no file (no empty PDFs). |
| GP-5 | M | **Multi-product orders** (one label whose items belong to ≥ 2 different books) go to a separate file, `Multi-product orders`, with a banner listing the items so the packer draws from several piles. A label is **never duplicated** across files. Option: file it under its first item's product instead. A label with several lines of the *same* book stays in that book's file. |
| GP-6 | M | **SKUs the tool has not seen before** are handled by the new-SKU flow (CM-4): it suggests a product, asks for approval and saves it to config, after which the labels join that product's file. A SKU that is still unknown (not approved, or no terminal) gets **its own file named `<SKU> - <tidy title>`** — it is never dropped and never lumped into an anonymous bucket. Labels with no readable SKU go to `Unclassified labels`. |
| GP-7 | M | **File naming and location:** `<Book name> - <N> labels - <YYYY-MM-DD>_<HHMMSS>.pdf` (date **and time** of the run, so runs never collide), in the labels folder or `-o`. Names are filesystem-safe (e.g. `Shlokas & Mantras Birthday Gift Pack (10)`), and an existing file is never overwritten (a ` (2)` suffix is the last-resort guard). **N counts labels (orders), not units** — a label with qty 2 is one label; the manifest also shows units. |
| GP-8 | M | **Reconciliation** at the end of the run: the sum of labels over all files (products + multi-product + unmapped) must equal labels processed minus listed duplicates/skips; a mismatch fails the run loudly. The **manifest CSVs** (`labels_manifest_<date>_<time>.csv`; with grouping also `labels_summary_<date>_<time>.csv`: `product, file, labels, units, amazon, flipkart, meesho`) are **opt-in** (`--manifest`) and not written by default. |
| GP-9 | S | **Cover sheet (optional)** as the first 4x6 page of each product file: product, label count, units, per-platform split, number of qty ≥ 2 labels (e.g. "Montessori Busy Book — 20 labels, 23 units · Amazon 5 · Flipkart 3 · Meesho 12 · qty ≥ 2: 2"). No customer data. |

### 6.4 Meesho thank-you and review-request note (TY)

Applies to **Meesho labels only**, as a **static text — identical on every Meesho label, English only — added only in the empty space below the Meesho content**, which is otherwise never trimmed or restyled. Purpose, in priority order:

1. Thank the customer for the purchase.
2. **Mainly: ask, nicely, for an honest rating and review** on Meesho — with a small folded-hands (namaskara) doodle that says "please" without words.

Illustrative default (English; final wording to be confirmed, Q2):

```
 [doodle: smiling person,      Thank you for your purchase!                     ← short thank-you line
  folded hands (namaskara),
  small heart]                 Please take a moment to rate and review your     ← MAIN BLOCK: largest / bold
                               order in the Meesho app. Your honest feedback
                               helps other families choose and helps us improve.

                               - Team SanskaTots                                ← sign-off (brand name only)
```

The text is the same for every label, so it needs **no customer data**: no names or addresses are read for it. On a 4x6 page holding the whole scaled A4 sheet about 120 pt is empty below the content, which fits the note; a native 4x6 label usually has more.

| ID | Pri | Requirement |
| --- | --- | --- |
| TY-1 | M | Add the note to **Meesho labels only.** It runs only on pages detected as Meesho (LB-1). Amazon, Flipkart, Delhivery and unknown pages are never stamped, and there is no setting to enable it for them. |
| TY-2 | M | **Static text:** one note text, identical on every Meesho label, stored in Settings with a shipped default and edited in one place. No per-customer or per-product placeholders in v1 (see TY-12). |
| TY-3 | M | **Structure and emphasis:** a short thank-you line for the purchase, a **review-request block** (one or two sentences inviting an *honest* rating and review in the Meesho app), and a brand sign-off. The review block is the dominant element: bold or ≥ 1.3× the size of other lines and at least half of the note's area. An optional how-to line ("open your order in the Meesho app and tap Rate") stays generic until the app's wording is confirmed (Q2). |
| TY-4 | M | **Placement: only in the empty space below the Meesho content, on a 4x6 page.** Nothing is trimmed or restyled: a native 4x6 label is kept exactly as it is (original content pixel-identical); an A4 "label + invoice" sheet is scaled **whole** onto a 4x6 page (label, invoice and product name all kept). The note is drawn below the lowest content. **If there is not enough empty space, the label is left as is and a warning is shown** — nothing is shrunk further or moved (the reserved-band scaling, LB-17, applies to Amazon only). |
| TY-5 | M | **Never disturb the label; the card is small.** The card is drawn only into space that is blank **in the rendered page** (every pixel is checked, so outlines, hairlines and a taller multi-quantity label count as content), with a clear gap, and it stays inside the page margins. After drawing, everything above the card is compared with what it was before; **any difference undoes the card** and the label stays untouched. It is compact (≤ 9 pt text, doodle ≈ 45 pt). **When space is short, drop in this order:** sign-off → how-to line → thank-you line; the review request is never dropped. If even the smallest card does not fit (≥ 7 pt), **no card is added** and a warning is shown. Black-only, thermal-friendly; **no star shapes or star glyphs anywhere** (TY-6), no emoji glyphs. |
| TY-6 | M | **Compliance lint**, run when the text is saved **and at the start of every run** (see table below). A neutral invitation to rate/review is **allowed**; incentives, rating dictation, review gating and routing the buyer off Meesho are **blocked** with the reason shown. Blocked categories cannot be switched off in the UI — the text must be edited. Word lists are extendable. Marketplace rules must be re-verified in the Supplier Panel (F3). |
| TY-7 | M | **Preview before printing:** before/after view of the first Meesho page and of any flagged page; dry-run mode writes nothing. |
| TY-8 | M | **Idempotent:** re-running on an already-stamped PDF does not add a second note (hidden marker in the output), and a run never modifies the original download. |
| TY-9 | S | **Exceptions for operational reasons only:** a per-run switch to turn the note off, and exclusion of chosen SKUs or orders (e.g. a replacement order). **No sentiment-based selection:** the tool never offers to send the review request only to customers likely to be happy, or to skip customers who complained (review gating, F3). |
| TY-10 | M | **English only.** The note text must be English; the lint blocks any other script (Hindi, Kannada, …). No embedded Unicode font is needed for the note. |
| TY-11 | S | **Run log:** records the note version (hash of the text), language and number of labels stamped; editing the text creates a new dated version. |
| TY-12 | C | **Personalisation and templates:** `{first_name}`, `{product}` placeholders (first-name rules: first token, Title-Cased, strip honorifics/initials/digits, fallback "Dear Customer"), per-book messages, several rotating variants. Needs the customer name from the label, so it reintroduces PII handling. |
| TY-13 | C | Seasonal/festival text sets (Diwali, birthdays) switchable by date range. |
| TY-14 | C | **Slip inside the parcel:** an optional separate A6/4x6 page inserted after each label, to be placed inside the parcel (more likely to be read at unboxing than a label on the outside). |
| TY-15 | C | **Effectiveness over time:** reviews received per 100 orders per week, marked with the dates the note text changed (TY-11), using review data from the Meesho Supplier Panel if it can be exported (to verify) or a manual count. Informational only — it must never feed back into who receives the note (TY-9). |
| TY-16 | M | **Namaskara doodle:** a small black-line doodle of a smiling person with folded hands (and a tiny heart) sits beside the text, conveying a humble request for a review. Drawn as vector shapes (black on white, thermal-friendly), sized with the note, **never containing star shapes**; can be switched off (`doodle: off` in the note file, or `--no-doodle`). |

**Lint rules (TY-6)**

| Class | Examples | Action |
| --- | --- | --- |
| Allowed | "Please rate and review your order in the Meesho app", "Your honest feedback helps other parents", "Thank you for your purchase" | Pass |
| Incentive | gift, discount, coupon, cashback, refund, free, reward, offer, "next order", lucky draw | **Block** |
| Dictating the rating | "5 star", "five stars", "5★", "positive / good / best review", "rate us 5", star symbols or drawn stars | **Block** |
| Gating / steering | "if you are not happy contact us first", "problem? call or message us before reviewing", "instead of reviewing" | **Block** |
| Routing off Meesho | phone numbers, URLs, e-mail, `@handles`, QR codes, WhatsApp / Instagram / YouTube / website mentions | **Block** |
| Conditional / other | "only if", "in return", asking to change or remove an existing review | **Block** |
| English only | any text in Hindi, Kannada or another non-English script | **Block** |

### 6.5 Other capabilities recommended for the combined tool (AD)

Not requested explicitly; proposed because they fall out of the same data cheaply.

| ID | Pri | Capability | Why |
| --- | --- | --- | --- |
| AD-1 | S | **"Today" home screen**: one drop zone → shows what it recognised (n labels, n order files), then buttons *Process labels* and *Build daily report*. | The whole routine in one place; replaces three CLIs. |
| AD-2 | S | **Pack list / packing accuracy aids**: SKU × qty totals, qty ≥ 2 highlights, mixed-order warnings. | Wrong item/qty is a leading return reason; cheap to prevent. |
| AD-3 | S | **Dispatch reconciliation** (LB-16 + DA-33): orders without labels, labels without orders, overdue ship-by. | Late dispatch costs ranking and penalties. |
| AD-4 | S | **Product master manager** UI: books ↔ SKUs ↔ platforms listed ↔ active ↔ display order; add a new product in one step; "last changed" history. | Zero rows, roll-ups and the unmapped-SKU flow all depend on a complete product list (F7). |
| AD-5 | C | **Returns/RTO daily feed:** import platform return/RTO exports; show units returned or RTO'd per product and reason. | Closes the "ordered ≠ sold" gap (F9) earlier than `pnl_studio`'s monthly view. |
| AD-6 | C | **Stock ledger:** opening stock, print-run receipts, sales deduction, days of cover, reorder alert. | Turns "sold zero" into "out of stock?"; avoids stock-outs on best-sellers. **Built as the separate tool `tools/inventory_hub`;** `daily` pushes each day's quantities to it over HTTP (`daily_orders/inventory_push.py`, flags `--no-inventory`, `--inventory-url`, `--inventory-key`, `--inventory-dry-run`). |
| AD-7 | C | **Other channels** (website, Instagram, exhibitions) as a manual "Direct" platform. | Complete quantity picture. |
| AD-8 | C | **Audit log** of every processed file (hash, time, counts). | Traceability, safe re-runs. |

**Explicit non-recommendations:** incentivised, rating-dictating or filtered ("gated") review requests, and QR codes/links to your own store, Instagram or WhatsApp on notes (policy risk, F3, F11); storing customer addresses beyond need; cloud storage of orders.

---

## 7. Data requirements

### 7.1 Canonical order line (extends `pnl_studio` `ORDER_COLUMNS`)

Existing: `order_id, order_date, status, sku, quantity, state, pay_mode, …`. The money columns (`gross_sale`, `commission`, `settlement`, …) are not needed by the daily analysis.

New or newly required for daily/labels: `placed_at` (IST datetime), `ship_by`, `courier`, `awb`, `label_printed_at`, `source_kind` (`order_export`/`label`/`settlement`). Customer name and address are deliberately **not** stored.

### 7.2 Platform status mapping

Map each platform's raw status to the canonical set (New, Label printed, Shipped, Delivered, Cancelled, Return, RTO, Exchange). Unknown raw statuses are shown, not dropped. For the daily quantity report only **Cancelled vs not cancelled** is decisive; the rest feeds DA-17.

### 7.3 Product master in `config/catalog.json`

Current: `skus.<SKU> = { book, cost, note }`, `platforms.<p> = { default_resell_rate, return_shipping_per_order, months }`. There is no list of books.

Add a `books` section: `books.<name> = { active, listed_on: ["amazon","flipkart","meesho"], sort_order }`. `listed_on` defaults to the platforms where the book's SKUs have appeared in order history and can be overridden. Books without SKUs yet (3D Paper Toy Crafts, A-Z Alphabet Tracing Vocabulary) can be created here. Keep `schema_version`, migrate in place; `pnl_studio` must keep reading the file unchanged (verify with its own tests/run).

### 7.4 History store

Append-only daily snapshot (DA-45): `day, platform, book, sku, orders, ordered_units, cancelled_units, net_units, qty1, qty2, qty3, qty4plus, data_present, as_of`. Rebuildable from stored inputs.

---

## 8. Non-functional requirements (NF)

| ID | Pri | Requirement |
| --- | --- | --- |
| NF-1 | M | **Privacy:** fully local; no telemetry; PII only in git-ignored working folders; "purge" command; reports contain no customer names/addresses. |
| NF-2 | M | **Performance:** 250 labels processed ≤ 60 s in vector mode on a laptop; daily report for 250 orders ≤ 5 s once files are loaded. |
| NF-3 | M | **Output fidelity:** vector text, barcodes and QR codes preserved (default mode); output page count and order IDs verifiable against input. |
| NF-4 | M | **Never destructive:** originals untouched; outputs get new names. |
| NF-5 | M | **Explainability:** every quantity in the report can be traced to order lines (click-through or exported CSV). |
| NF-6 | M | **Resilience:** a bad page/file never aborts the run; it is skipped, listed, and the rest completes. |
| NF-7 | M | **Compatibility:** **macOS and Windows 10/11** (Linux works too); Python 3.9+ (the repo's `.venv` is 3.9.6; a fresh install of PyMuPDF 1.x on 3.14 was also tested); only two dependencies, `pymupdf>=1.24.3,<2` and `openpyxl`, installed into a private `.venv` by `hub.py` / `setup_windows.bat`. On Windows file names follow Windows rules (illegal characters, device names, 260-character path limit), the console never crashes on a character it cannot show, and a locked file gives a plain-language message. |
| NF-8 | — | **Tests: dropped by decision (15 Dec 2026).** No automated test suite is kept or maintained for the tool; it is checked by running it on real labels and exports and by `hub.py check` (a runtime self-check of the installation). |
| NF-9 | S | **Usability:** no command-line knowledge needed for the daily flow; errors written in plain language with the next step. |
| NF-10 | S | **Documentation:** README with the daily routine, where to download each file, and a "when a platform changes its label or export" guide. |

---

## 9. Consolidation constraints

| Topic | Requirement |
| --- | --- |
| Where it lives | Recommended: new `tools/ops_hub/` reusing `pnl_studio`'s adapters and catalogue, **or** new tabs inside `pnl_studio` (Q5). Either way: **one catalogue file, one launcher, one process**. |
| Label engine | Refactor the two scripts into one importable package (`detect → extract → transform → merge`); the CLIs become wrappers (CM-9). |
| `order_command_center` | The daily quantity report supersedes its Reports tab. Recommend retiring it for order tracking once Ops Hub covers import and status, and ending use of its own SKU/cost table (Q9). Not removed in v1. |
| `pnl_studio` | Remains the monthly source of truth for profit, returns and GST; no changes to its maths. Its "units sold" (delivered + in transit + exchange) will be lower than the daily *net units* by later returns/RTO (F9) — the docs must say so. |

---

## 10. Suggested phasing

| Phase | Scope | Why this order |
| --- | --- | --- |
| **1 — Label Studio** | CM-1…7, LB-1…9, LB-17, GP-1…8, TY-1…8 (LB-4 parity with existing tools) | Code already exists; quickest daily time-saver; delivers 4x6 conversion, the Amazon product line, the Meesho thank-you and review note, and one PDF per product. |
| **2 — Daily quantity report** | DA-1…8, DA-10…16, DA-30, DA-40…42, DA-45, AD-4 | Needs the product master complete first (all books, SKUs, `active`, `listed_on`). Smaller than before: no fee/cost model. |
| **3 — Trust & insight** | DA-17…19, DA-31, DA-33, DA-43/44, LB-10…15, GP-9, AD-1…3, TY-9…11 | "Stopped selling" alert, status board and reconciliation. |
| **4 — Extensions** | All **C** items | Only after 1–3 are in daily use. |

Phases 1 and 2 are independent and can be swapped or built together; Phase 2 is now the smaller of the two.

---

## 11. Acceptance criteria (testable)

**Labels — conversion, product line, note** (IDs `L1`…)

- **L1.** Given a native **4x6** Meesho label, the output page is the same size with the original content pixel-identical; the static note and doodle appear only below that content and are identical on every page.
- **L2.** Given the 11-page Meesho **A4** sample (Delhivery, Xpress Bees, Shadowfax layouts), the output has 11 pages of 4x6, each holding the whole sheet (label, tax invoice, product name) plus the note below; sub-order IDs, SKU, qty and courier match the input page-by-page.
- **L3.** Given a Flipkart **A4 "label + invoice"** page, the output is one 4x6 label: invoice gone, no note, barcode/QR sharp and decodable.
- **L4.** Given Amazon **label + invoice pairs** (including a multi-item order), each order yields one 4x6 label with `QTY n | product [SKU]` (a multi-item banner when needed), invoices dropped, no overlap with barcode/QR.
- **L5.** In a mixed run of Amazon + Flipkart + Meesho PDFs, every output page is exactly 4x6, and the note appears on exactly the Meesho pages and on no others.
- **L6.** The default English note shows, in order: a thank-you line, a review-request block, a sign-off. The review block is the largest/boldest text and covers at least half of the note's area.
- **L7.** The lint **blocks**, with the reason shown, texts containing: an incentive ("free gift", "discount", "cashback", "coupon"), a rating ask ("5 star", "5★", "good review"), a star glyph or drawn star, a gating phrase ("if you are not happy contact us first"), or a phone number, URL, e-mail, `@handle`, QR or "WhatsApp/Instagram". It **passes** the default text and an edited text that keeps only a neutral "please rate and review your order in the Meesho app". Blocked classes cannot be bypassed in the UI.
- **L8.** With little empty space, the sign-off then the how-to line are dropped first; the review request is always kept; if the empty space is too small even for that, the Meesho label is **left completely as is** (an A4 sheet is still converted to 4x6) and a warning is shown.
- **L9.** No UI action sends the note only to some customers based on sentiment, complaints or expected rating; exclusions are by SKU or order for operational reasons.
- **L10.** A note text containing Hindi, Kannada or any other non-English script is blocked by the lint. The doodle contains no star shape and can be switched off.
- **L11.** Re-running on its own output adds nothing; the original file's checksum is unchanged.
- **L12.** A page with an unknown layout is passed through unchanged and listed as a warning; the run completes.
- **L13.** For every Meesho test label (including one whose outline is a zero-height hairline below the text, and a taller multi-quantity one), rendering with and without the card gives identical pixels everywhere above the card, no original ink lies at or below the card's first row, and the clear gap is ≥ 6 pt. A forced failure of this check undoes the card; a label with no room gets no card and is byte-for-byte what it would have been.
- **L14.** An Amazon label with one item gets a single-row product line whose font equals `amazon_label_packer`'s 13 pt scaled by the label scale; an order with three items shows all three SKUs and the "MULTI-ITEM ORDER" row at 4–6.5 pt; in both cases only pixels that were white on the bare label change.

**Labels — group by product** (IDs `G1`…)

- **G1.** Without the option, the run produces one merged PDF in input order; with it, one PDF per product instead.
- **G2.** Given 50 mixed-platform labels of which 20 are Montessori Busy Book (including an Amazon auto-generated SKU and Meesho/Flipkart SKUs of the same book), the grouped run produces one Montessori file containing **exactly those 20 labels** and no other product's labels.
- **G3.** The labels over all output files (products + Multi-product + Unmapped) equal the labels processed minus listed duplicates/skips; the manifest counts per product match the files, and a deliberate mismatch fails the run.
- **G4.** A product with no labels produces no file.
- **G5.** An order whose items belong to two different books appears once, in the Multi-product file; an unmapped SKU appears in the Unmapped file with a warning, and after it is mapped a re-run moves it to its product file.
- **G6.** The file name for `Shlokas & Mantras Birthday Gift Pack (10)` is filesystem-safe; an existing file is never overwritten.
- **G7.** Inside a product file, labels are ordered Amazon → Flipkart → Meesho, then courier, then input order; all pages are 4x6; notes appear only on Meesho pages.
- **G8.** The optional cover sheet shows label count, units and per-platform split, matching the manifest (when `--manifest` is used).
- **G9.** A SKU that is in neither the catalogue nor the saved names triggers one question with a suggested product; "yes" saves it to `config/product_names.json` and its labels join that product's file; "no" saves nothing and the SKU gets its own file with a warning; the next run does not ask again about an approved SKU; `--product` names are never saved.

**Daily quantity report** (IDs `D1`…)

- **D1.** For a chosen day, orders and ordered units equal the platform export counts for that IST day (Amazon UTC rows near midnight land on the right day).
- **D2.** **Every active book in the catalogue appears in the product table.** A book with no orders shows 0 orders / 0 units under "Sold nothing today", and each of its SKUs shows 0 in the drill-down. Adding a new book to the master (no sales yet) makes a new zero row appear on the next run.
- **D3.** Product rows sum to the day's net units; a product's platform columns sum to its net units; platform totals sum to the day total; the Unmapped rows are included so totals match the platforms' counts.
- **D4.** Qty-mix order counts per product sum to that product's order count; the day-level quantity distribution (DA-15) sums to the day's orders.
- **D5.** A platform whose loaded file does not cover the day shows `no data` (never 0) in every table, and the headline shows a warning; loading the file replaces it with real numbers.
- **D6.** A product not `listed_on` a platform shows `–` for it, not 0.
- **D7.** A cancelled line appears under Cancelled and not in Net units; re-importing the same export changes nothing; importing a later export with new cancellations updates the day and its "as of" time.
- **D8.** A product averaging ≥ 0.5 units/day over 30 days with 0 sales for 3 days raises DA-31 with its last-sold date.
- **D9.** The report and exports contain no money, cost, fee, ad or profit columns.

---

## 12. Risks

| Risk | Mitigation |
| --- | --- |
| **False zeros** (file not loaded, export ends early, wrong day, unmapped SKU) | `no data` state (DA-7), unmapped rows (DA-8), data-quality strip (DA-16), top-of-report warning (DA-30). |
| Zero-sold products silently missing because the catalogue is incomplete | Report built from the product master (DA-5), `active` flag, new-product flow (CM-4, AD-4), "added to master today" note. |
| Ordered units mistaken for delivered units | Labelled "ordered/net", cancelled shown, "as of" stamp, documented gap vs `pnl_studio` (F9, §9). |
| Amazon export without status hides cancellations | Use the All Orders report (F10); DA-4 states when cancellations are unavailable. |
| Platform changes label/export layout | Confidence scoring, layout-drift guard (LB-15), pass-through on doubt, and a warning for any label that cannot be read. |
| Note breaks marketplace rules, is read as review manipulation, or hides a barcode | Compliance lint that blocks incentives, rating dictation, gating and off-Meesho routing (TY-6), no sentiment-based selection (TY-9), never over label content (TY-5), barcode check (LB-10); verify rules in the Supplier Panel. |
| A review request brings more low-star reviews on weak products, hurting Meesho visibility (F11) | Ask everyone, never filter (TY-9); watch ratings per book (TY-15); fix product problems rather than steer who reviews. |
| Scaling a label to make room for text (LB-17) hurts barcode scanning | Scale floor 85%, vector kept, barcode integrity check (LB-10) on the first page of each platform per run; flag instead of shrinking further. |
| A product's labels land in the wrong file or none (SKU unmapped, multi-product order) | Catalogue-driven grouping (GP-2), explicit Multi-product and Unmapped files (GP-5/6), reconciliation manifest that fails loudly (GP-8). |
| Customer PII leaks into git or reports | CM-7, NF-1, purge command. |
| Scope creep into a full ERP, or profit creeping back in | Non-goals (§4), phasing (§10); profit stays in `pnl_studio`. |

---

## 13. Open questions and assumptions

Each question has the default I will assume unless told otherwise.

| # | Question | Why it matters | Assumed default |
| --- | --- | --- | --- |
| Q1 | **Resolved (v0.5):** every label is output as **4x6**, including Meesho; a Meesho label is never trimmed or restyled (an A4 sheet is scaled whole, so the invoice and product name stay) and the note goes only into the empty space below. Open: on a scaled A4 sheet the invoice text becomes very small (about half size) — acceptable, or do you want the invoice dropped and the product name kept some other way? | TY-4. | Keep the whole sheet (your instruction: nothing trimmed). |
| Q2 | Final note wording and tone: is the default text in §6.4 right (static, same on every label, English only, names the Meesho app but not the customer or product)? Do you know the exact in-app wording for rating a product (for the optional how-to line)? Brand name only in the sign-off, no contact details? | TY-2, TY-3, TY-6, TY-10. | The §6.4 default; generic how-to line; brand name only. Personalised or per-book text is a later option (TY-12). |
| Q3 | Which printer/paper do you use per platform — 4x6 thermal, A4 plain, or sticker sheets? | Default output size and note placement. | 4x6 thermal for all; A4 optional. |
| Q4 | Should Amazon labels also be output as **4x6**? (Its label is a 4x6 label on an A4 page, so this is a lossless scale; per-product PDFs mix platforms, so mixed page sizes would print badly.) | LB-4, GP-3. | Yes — all platforms 4x6; A4 stays a run option. |
| Q5 | Build as new `tools/ops_hub/` or as new tabs in `pnl_studio`? | Effort and where the catalogue lives (§9). | New app reusing `pnl_studio` code and catalogue. |
| Q6 | "Sold today" = orders **placed** today (IST), with cancellations shown separately. Or count by **shipped**/**delivered** today? | Changes every daily number. | Placed today; shipped-today as a secondary count. |
| Q7 | Which products count as **active** (get a zero row)? Show **book-level** with SKU drill-down? Add the two missing products (3D Paper Toy Crafts, A-Z Alphabet Tracing Vocabulary) and any others not in the catalogue? | DA-5/6, F7. | All 10 catalogue books + the 2 missing ones, book-level main table with SKU drill-down; you confirm the list in the product master manager. |
| Q8 | Zero rows per platform: show `0` for every book on every platform, or only where the book is listed (`–` elsewhere)? | DA-6, noise level. | Only where listed; `listed_on` derived from order history and editable. |
| Q9 | OK to retire `order_command_center` for order tracking once Ops Hub covers it? | Avoids a second SKU/cost table. | Yes, after Phase 3; no deletion in v1. |
| Q10 | Do you want stock tracking (print runs, stock on hand)? | AD-6, DA-20. | Not in v1. |
| Q11 | Any other sales channels (website, Instagram, exhibitions) to include? | AD-7. | Only Amazon, Flipkart, Meesho. |
| Q12 | Daily report only on screen, or also as a file/WhatsApp text you send to someone? | DA-41/43/44. | Screen + saved Markdown + copyable text. |
| Q13 | Thresholds for "stopped selling" (≥ 0.5 units/day average, 0 for 3 days)? ("Sharp drop" was removed in v0.6 together with all comparisons.) | DA-31 noise. | As implemented; constants at the top of `daily_orders/analysis.py`. |
| Q14 | **Partly resolved (v0.5):** your real test labels (Meesho A4, Flipkart A4, Amazon image label + invoice) were used to build and verify the tool; all 20 were read correctly. Still open: a **Meesho 4x6** sample and an **Amazon order with several items**, which the repo does not contain. | LB-2, LB-5, TY-4 — SKU location on a 4x6 Meesho label, and how much empty space it has. | Parsers are written for the layouts seen; send those two samples to confirm. |
| Q15 | Group by product: multi-product orders in their **own file** (default) or inside their first item's product file? A **cover sheet** on each product file (off by default)? File name format `<Book> - <N> labels - <date>.pdf`? Count by labels (orders) rather than units? | GP-5, GP-7, GP-9. | Own file; cover sheet off; the name format shown; labels (the manifest also shows units). |

Assumptions already made: single user on macOS; ~23 orders/day today, designed for 250; the daily numbers are **ordered** units (net of cancellations), not delivered units; money, cost, fees, ads and profit are deliberately excluded from the daily analysis and remain in `pnl_studio` (monthly); Amazon order times are UTC; Amazon daily input is the *All Orders* report; the thank-you/review note is Meesho-only, **static** (identical on every label, no customer data), placed at the bottom of the 4x6 label, asks **every** Meesho buyer for an *honest* review, and never offers a reward, names a rating or sends the buyer off Meesho; "group by product" is optional and off by default, and counts labels (orders), not units.

---

## 14. Implementation status (v0.8)

Built and checked by running on your real labels and the real November order exports; **there is no automated test suite (removed on purpose, 15 Dec 2026)**. **Fixed 16 Dec 2026 (3):** no counting decision depends on a file name any more: courier labels without a SKU (Delhivery, Shadowfax, ...) are read from their content - the platform from the order number printed on the label, the product from its title, the quantity from the label - Label Studio no longer skips `amazon_merged_*` by name, and the tool's own CSV reports are recognised by their columns. **Fixed 16 Dec 2026 (2):** the daily report no longer skips files Label Studio wrote (`labels_*`, per-product files): their labels are orders too, and are counted once even when the source labels are in the same folder; on the 16 Dec folder this took the count from 52 to 56 (every one of the 56 label pages in the folder is counted). **Fixed 16 Dec 2026:** the daily report now counts the old Amazon packer's `amazon_merged_*` files (they were skipped by name), reads SKU-less Amazon seller-shipping labels by product title, recognises the same label in two files by its image, and reports every label or file it could not count as `NOT COUNTED` (with a `!!` line in the message) instead of leaving it out silently. **Fixed 15 Dec 2026:** the Flipkart label reader found the product row through PyMuPDF's internal text-block numbers, so labels whose row landed in a different block than the SKU header (e.g. *Animals Busy Book*) read as "no items" and were dropped from the daily report without a warning; it now reads the table by position, a recognised label with no readable SKU is reported as `NOT counted`, and old-packer Amazon labels are counted. **Also 15 Dec 2026:** the daily screen output is a compact WhatsApp message (a `*bold*` title and a narrow table inside a ``` monospace block; `--wide` gives the full bordered tables), with no file list and no notes on screen. **Windows:** the launcher path (private `.venv`, install, self-check, both tools) was run end to end on macOS, but the `.bat` files have not yet been run on a real Windows PC - run `hub.bat check` there first (README, "Windows"):

| Area | Done | Not done yet |
| --- | --- | --- |
| Common | CM-1…3, CM-4 (new-SKU approval), CM-5…7, CM-9 partly (the three older tools are untouched and still work) | CM-8 settings screen (settings live in `config/` files and CLI flags), CM-10 watch folder, CM-11 backup |
| Labels | LB-1…9, LB-17, GP-1…9 | LB-10 barcode-decode check, LB-11…16 (other sort keys, preview, not-picked-up helper, layout-drift guard, reconciliation with orders); raster/sharpen/mono options |
| Meesho note | TY-1…11, TY-16 | TY-12…15 (personalisation, seasonal sets, slip inside the parcel, effectiveness tracking) |
| Daily report | DA-1…8, DA-10…16, DA-30, DA-31, DA-40…42, DA-45 (the files of DA-41/42/45 are opt-in) | DA-17 ship-by board, DA-18 geography/COD, DA-19 trends, DA-33 dispatch alert, DA-43/44 text/PDF summary, DA-20 stock cover; a date *range* (single days only). DA-32 (sharp drop) was removed on purpose |
| Other | — | AD-1 home screen, AD-2…8 |

Deliberate differences from the text above: output goes into the folder you pass (or `-o`) rather than a dated
`Operations/` tree; **nothing but the PDFs (labels) or the on-screen report (daily) is written unless a flag asks for it**;
every file name carries the run's date and time, so nothing is overwritten; the product list lives
in `config/product_master.json` rather than a `books` section in the shared `catalog.json`, so `pnl_studio` is not touched; `ops_hub/config/catalog.json` is a copy of the `pnl_studio` catalogue (re-copy it after SKU changes there).
