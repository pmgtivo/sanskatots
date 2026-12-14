# Ops Hub - Label Studio and Daily Orders

Two daily tools that share one product list (`tools/pnl_studio/config/catalog.json`):

* **Label Studio** (`tools/ops_hub/labels`) - print-ready 4x6 labels from the raw Amazon / Flipkart / Meesho PDFs.
* **Daily Orders** (`tools/ops_hub/daily`) - what sold today, how many, in which quantities, and which products
  sold zero. Quantities only: no money, cost or profit (that stays in `pnl_studio`). See [Daily Orders](#daily-orders).

# Label Studio

Drop the raw label PDFs from **Amazon, Flipkart and Meesho** into one folder and run one command.

```bash
tools/ops_hub/labels /path/to/Labels                       # one merged PDF, written into that folder
tools/ops_hub/labels /path/to/Labels -o /path/to/Printed   # write there instead (created if missing)
tools/ops_hub/labels /path/to/Labels --group product       # one PDF per product that has labels
```

The labels folder is passed on every run. Output goes **into the labels folder itself** unless `-o` is given
(the folder is created if it does not exist). Only PDFs are written - no CSV or other side files unless you ask
(`--manifest`). Every file carries the run's **date and time** (`labels_2026-12-14_233746_20-orders.pdf`), so
runs never overwrite each other. Files made by this tool are recognised and ignored on the next
run, so running it twice never doubles anything.

Alias (add to `~/.zshrc`): `alias labels='~/sourcecode/Deethya/sanskatots/tools/ops_hub/labels'`
On **Windows** use `labels.bat` / `daily.bat` instead - see [Windows](#windows).

## What happens to each platform

| Platform | Raw input | Output |
| --- | --- | --- |
| **Meesho** | A4 "label + invoice" sheet, or a 4x6 label | **Nothing is trimmed or restyled.** A 4x6 label is kept exactly as it is; an A4 sheet is scaled **whole** (label, tax invoice and the product name) onto a **4x6** page. A small thank-you / review card with a folded-hands (namaskara) doodle is added **only where the rendered page is blank** - every pixel is checked, so outlines, hairlines and a taller multi-quantity label are respected. If there isn't enough blank space the card is skipped and the label stays untouched (a warning is printed). |
| **Flipkart** | A4 page: label on top, invoice below | The label is cropped out and placed on a **4x6** page; the invoice is dropped. A black "QTY n" strip is added when the quantity is more than 1. |
| **Amazon** | Per order: label page + invoice page(s) | The label on a **4x6** page with `QTY n \| product name [SKU]` written on it (read from the invoice), in the label's blank area, using the **same font logic as `amazon_label_packer`** (largest size that fits, 13 pt down to 7.5 pt on the original label, scaled with it) - so one item is a single small line and several items still fit. The invoice is dropped. |

Every output page is **4x6** (change with `--size`), so per-product files print with one printer setting. Anything the
tool does not recognise is copied unchanged and listed as a warning; a bad page never stops the run.

## Group by product (`--group product`, alias `--sort product`)

One PDF per product that has labels - across all platforms, so 50 orders of which 20 are Montessori Busy Book gives
one `Montessori Busy Book - 20 labels - <date>_<time>.pdf` holding exactly those 20 labels.

* The product comes from the label's SKU via the shared catalogue `tools/pnl_studio/config/catalog.json`, so every
  SKU of a book (including Amazon's auto-generated ones) lands in the same file.
* Inside a file: Amazon, then Flipkart, then Meesho, then courier, then the order the labels came in.
* Products with no labels get no file. A label holding two different products goes to `Multi-product orders`.
* The count is **labels (orders)**, not units.
* `--cover-sheet` adds a first page to each file with the label count, units and platform split.
* `--manifest` (optional) also writes `labels_manifest_*.csv` (one row per label) and, when grouping,
  `labels_summary_*.csv` (one row per file, with units) as an audit trail. Either way the tool checks that labels in =
  labels out and fails loudly otherwise.

## New SKUs and products

When a label carries a SKU that is in neither the catalogue nor `config/product_names.json`, the tool suggests a
product (an existing one if the label title names it, otherwise a name derived from the title) and **asks before
saving anything**:

```
New SKU 'HL01'  (1 of 1) - 4 label(s) on meesho
  Suggestion  : new product 'Self-Adhesive Hook and Loop Velcro Dots'
Add 'HL01' to config/product_names.json?  [y] yes  [e] edit name  [m] map to an existing product  [n] not now  [q] stop asking >
```

Approved SKUs are written to `tools/ops_hub/config/product_names.json` and never asked again. (The P&L catalogue is
not touched - it needs a cost per SKU.) Not in a terminal? It only warns; use `--yes` to accept the suggestions,
`--product SKU=Name` to name one for a single run, or `--no-prompt` to never ask.

## The Meesho note

Edit `tools/ops_hub/config/meesho_note.txt` (one static text for every label, **English only**):

```
thanks: Thank you for your purchase!
review: Please take a moment to rate and review your order in the Meesho app. Your honest feedback helps other families choose and helps us improve.
signoff: - Team SanskaTots
doodle: on
```

The review request is the main block (bold). The card is deliberately small (9 pt at most) and is only ever drawn into
blank space: the tool renders the label, finds the lowest visible ink (text, outlines and hairlines included), leaves
a clear gap, and after drawing compares everything above the card with what it was before - any difference undoes
the card. When there is too little room (for example a label with several order lines), the sign-off, then the thank-you
line are dropped first; if even the smallest card does not fit, no card is added and the label is left as it was.
On every run the text is checked, and the tool **refuses to
run** if it offers a reward or discount, asks for a particular rating ("5 star", star symbols), steers unhappy buyers
away, contains a phone number / link / QR / social handle, or is not English. Marketplace rules change - confirm them
in the Meesho Supplier Panel. `--no-note` turns the note off, `--no-doodle` drops just the drawing.

## Options

| Option | Meaning |
| --- | --- |
| `-o, --output-dir DIR` | Write results here (created if missing). Default: the labels folder |
| `--group product` | One PDF per product |
| `--cover-sheet` | With `--group`: summary page at the front of each product file |
| `--no-note`, `--no-doodle`, `--note-file F` | Meesho note controls |
| `--yes`, `--no-prompt`, `--product SKU=NAME` | New-SKU handling (see above) |
| `--catalog F` | Use another SKU catalogue |
| `--size 4x6` | Page size for Flipkart/Amazon (`a6`, `a5`, `100x150mm`, ...) |
| `--max-title N` | Max characters of the Amazon product name (default 90, as in `amazon_label_packer`) |
| `--no-recursive`, `--dry-run`, `-v` | Skip sub-folders / show the plan only / one line per label |

Exit codes: `0` ok, `2` bad input or a note that breaks the rules, `3` labels in and out do not add up.

## Daily Orders

```bash
tools/ops_hub/daily Labels                               # your Labels folder: today's label batch (IST)
tools/ops_hub/daily /path/to/Orders                      # a folder of order exports
tools/ops_hub/daily Labels --date yesterday
tools/ops_hub/daily /path/to/Orders --date 2026-12-14
tools/ops_hub/daily Labels --md --csv -o /path/to/Reports   # only if you also want files saved
```

The folder can hold **label PDFs** (the same ones Label Studio reads), **order exports**, or both.

**By default the report is only printed on the screen - nothing is written.** Files are opt-in, each by its own flag:
`--md` (the report as `daily_orders_<date>_<time>.md`), `--csv` (`daily_quantities_*.csv` and
`daily_order_lines_*.csv`, for a spreadsheet) and `--history` (see below). They go into the folder you passed, or
into `-o` (created if missing); `-o` on its own saves nothing. Saved files carry the run's date and time, so a re-run
never overwrites an earlier one.

**From label PDFs** (what you get by pointing it at `Labels`): every label is one order, with its SKU and quantity
read off the label. By default **all labels in the folder count as the label batch of `--date`** (today unless you
say otherwise); the report also prints the order dates the labels carry (e.g. "12 to 14 Dec"), because a batch often
holds orders placed on earlier days. `--by-order-date` counts each label on the order date printed on it instead
(labels without one go on `--date`). Cancelled orders never get a label, so none shows as cancelled; for that, use an
order export. If a platform has an order export in the same folder, the export is used and that platform's labels are
ignored, so nothing is counted twice. Label Studio's own output PDFs are ignored.

"Month to date" and "last sold" need earlier days. For order exports they come from the file itself. A folder of
labels only describes one batch, so there they show `n/a` (or are left out) unless you record each day with
`--history`, which keeps a small `daily_history.csv` that later runs read back. There are **no comparisons** with
yesterday or the last 7 days.

**From order exports** (several days per file is fine). Platforms are recognised by their columns, not by file name:

| Platform | Export to download | Notes |
| --- | --- | --- |
| Meesho | Supplier Panel -> Orders report (`.csv`) | `CANCELLED` marks cancellations |
| Flipkart | Seller Hub -> Orders -> Download (`.xlsx`, `Orders` sheet) | SKUs like `"SKU:ST-MBB-01"` are cleaned |
| Amazon | Seller Central -> Order Reports -> **All Orders** (`.txt` / `.tsv`) | UTC times are converted to IST. The plain *Order Report* has no status column, so cancellations cannot be seen (a warning says so) |

What you get (a console summary; the files above only if you ask for them):

* **Every product in the list gets a row - including the ones that sold zero** - with orders, units, cancelled,
  **net units**, qty mix ("7x1, 1x2"), units per platform and its share of the day. Zero-sold
  products are listed under "Sold nothing today" with when they last sold. Every SKU is listed too.
* A headline (orders, net units, cancelled, "7 of 12 products sold, 5 sold zero", platform split, month to date),
  a product x platform view, a units-per-order split, the order statuses as exported and a data-quality section.
* **`no data` is never shown as zero.** If a platform's export is missing, or ends before the day, its column says
  `no data` (and `partial` if the export may have been taken before the day ended). `-` means the product is not
  sold on that platform.
* SKUs not in the product list get their own "Unmapped" row (totals still add up) and, in a terminal, the same
  suggest -> ask -> save flow as the labels (`--yes` / `--no-prompt` / `--product` work too).
* Alert: **stopped selling** (usually sells 0.5+/day but nothing for 3 days) - only when earlier days are available.

Counts are **ordered** units placed on the day, net of cancellations. Returns and RTO that happen later are not
deducted, so they will be a little higher than `pnl_studio`'s "units sold". Customer names and addresses are never
read. The product list is every book in the catalogue plus the saved names plus `config/product_master.json`
(`extra_books` such as "3D Paper Toy Crafts" that have no SKU yet, `inactive` to hide a product, `listed_on` to force
the platforms).

## Windows

Both tools run on **Windows 10/11** exactly as on a Mac (same output, same file names). Needs Python 3.9 or newer and
an internet connection once.

**1. Install Python.** Download it from python.org, and on the first installer screen tick **"Add python.exe to PATH"**
(keep "py launcher" ticked too). Open a new Command Prompt and check: `py -3 --version` (or `python --version`).

**2. Get the tool.** Either `git clone https://github.com/pmgtivo/sanskatots.git`, or copy two things and keep this
layout, because Label Studio reads the product catalogue from the sibling folder:

```
sanskatots\tools\ops_hub\                         (this folder)
sanskatots\tools\pnl_studio\config\catalog.json   (the shared SKU -> book catalogue)
```

**3. One-time setup.** Double-click `setup_windows.bat` (or run `hub.bat setup`). It builds a private Python
environment in `tools\ops_hub\.venv` (about 75 MB, nothing is installed system-wide), installs PyMuPDF and openpyxl,
and ends with a self-check that must say **`All good.`**

**4. Every day.** Open Command Prompt (or PowerShell) in `tools\ops_hub` and pass your labels folder:

```bat
labels.bat C:\Users\you\Labels                        :: one merged PDF, written into that folder
labels.bat C:\Users\you\Labels --group product        :: one PDF per product
labels.bat "C:\Users\you\My Labels" -o D:\Printed     :: a folder with spaces, output elsewhere
daily.bat  C:\Users\you\Labels                        :: today's quantities (printed on screen)
daily.bat  C:\Users\you\Labels --md --csv             :: ... and also save the report / CSVs
```

In PowerShell put `.\` in front (`.\labels.bat ...`). To type just `labels ...` from any folder, add
`...\sanskatots\tools\ops_hub` to your PATH (Start -> "Edit environment variables for your account" -> Path -> New).
`hub.bat check` re-runs the self-check and `hub.bat tests` runs the automated tests on that machine.

Things that behave differently on Windows:

* **A quoted folder must not end with a backslash.** `"C:\My Labels\"` is read wrongly by Windows; write
  `"C:\My Labels"`. The tool detects this and says so.
* **Close the file first.** Windows will not let the tool overwrite a PDF / CSV that is open in a viewer or Excel
  (only matters for the one fixed file `daily_history.csv`; every other file has a new date-time name).
* **Keep folder paths short.** Windows stops at about 260 characters; the tool refuses with a clear message and
  suggests a shorter `-o` folder instead of failing half-way. Product names in file names are cut to 70 characters.
* File names are made Windows-safe (no `: * ? " < > |`, no trailing dot, no device names such as `CON`), and `.PDF`
  in capitals is found like `.pdf`. Files that macOS leaves behind (`._name.pdf`) are ignored.
* Unusual characters the console font cannot show appear as `?`; nothing crashes.

| Problem | Fix |
| --- | --- |
| `'python' is not recognized` / `No suitable Python found` | Install Python 3.9+ and tick "Add to PATH", then open a **new** terminal. |
| Setup stops at "installation failed" | Needs internet (or your proxy). Delete `tools\ops_hub\.venv` and run `setup_windows.bat` again. |
| Windows SmartScreen blocks the `.bat` | Right-click the file -> Properties -> **Unblock** (files from a downloaded ZIP), or "Run anyway". |
| Self-check says the catalogue is NOT FOUND | `tools\pnl_studio\config\catalog.json` must sit next to `tools\ops_hub` (or use `--catalog`). |
| Nothing found in the folder | Labels must be `.pdf` files directly in it (sub-folders are searched too). |

macOS / Linux keep working as before (`tools/ops_hub/labels`, `tools/ops_hub/daily`); `python3 tools/ops_hub/hub.py
labels <folder>` works there too and is what the `.bat` files call.

## Layout

```
labels, daily           macOS/Linux launchers (use the repo .venv)
labels.bat, daily.bat   Windows launchers      hub.bat (any command)     setup_windows.bat (one-time setup)
hub.py                  cross-platform entry point: setup | check | tests | labels | daily (private .venv)
label_studio/           scan.py (page types, pairing)  extract.py (SKU/qty/order id)  compose.py (output pages)
                        note.py (note text, lint, layout)  doodle.py  learn.py (new SKUs)  catalog.py
                        grouping.py  pipeline.py  cli.py  geometry.py  draw.py  console.py (Windows-safe output)
daily_orders/           loader.py (exports -> order lines)  analysis.py (quantities, alerts)  render.py  cli.py
config/                 meesho_note.txt, product_names.json, product_master.json
tests/                  synthetic PDFs and exports, no customer data
```

Run the tests: `cd tools/ops_hub && ../../.venv/bin/python -m unittest discover -s tests -t .`
(on Windows: `hub.bat tests`).

## Not included yet (see REQUIREMENTS.md)

For labels: the barcode-decode check, raster / sharpen / mono output modes (use `tools/shipping_label_cropper`
for those), and the not-picked-up helper (`myOrdersNotPickedUpTool`). For the daily report: the ship-by / dispatch
board, state and COD breakdown, trend charts, a date range and stock cover. The older tools still work as before.
