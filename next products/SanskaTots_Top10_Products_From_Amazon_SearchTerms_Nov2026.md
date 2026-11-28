# SanskaTots™ R&D — Top 10 Products to Develop, from Amazon India Search-Term Data
**Prepared:** 26 Nov 2026 | **Source:** Amazon Brand Analytics "Top Search Terms" (India), the 16 files in `Amazon search terms/` — Q1/Q2/Q3 2026 quarterly (all categories, ~175k ranked terms each), Feb and Oct 2026 monthly (Toys, Books, Office, and brand views for Skillmatics, Imagimake, PepPlay, SparkLPlay, WONDRBOX). Dates are as supplied in the files.
**Evidence file:** [SanskaTots_Top10_SearchTerm_Evidence_Nov2026.csv](./SanskaTots_Top10_SearchTerm_Evidence_Nov2026.csv) — 114 anchor terms with Q1/Q2/Q3/Feb/Oct ranks and top-clicked product for all 17 candidate lines.

---

## 0. How to read this (and what the data can't tell you)

- Brand Analytics gives **rank, not volume**. I used `1,000,000 ÷ rank` as a demand index and compared **themes**, not absolute searches. Rank 921 is ~15× the demand of rank 14,000, so head terms dominate any index.
- **Click share** = share of clicks on the #1 product for that term. **Conversion share** = share of purchases that go to it. If the top product has low conversion share (≈1–10%), *no single product satisfies the shopper* — that's an opening. If click share is high but conversion share is low, shoppers click and don't buy (price, quality or mismatch).
- Quarterly files cover Q1–Q3 only. **Q4 (Diwali, gifting) is seen only through the October monthly file.** A big Q1→Q3 jump can be seasonality (festival terms), not growth — flagged where it applies.
- Scoring (heuristic, in §2): **Demand 30%** (log of demand index) · **Momentum 10%** (Q1→Q3 rank movement) · **Gap 20%** (low top-product conversion share) · **Fit 40%** (brand fit + compliance lane + ease of build, my judgement, 1–5 each).
- **Compliance lane** follows your Oct 2026 BIS analysis in `SanskaTots_PrintingDIY_Kits_Paper_3D_DeepDive_Top10_Oct2026.md` (bound book / stationery / ornamental décor = no BIS; puzzles, games, puppets, play figures = BIS toys). I did not re-verify BIS; get the one written opinion that report recommends.

---

## 1. What the search terms say (7 findings)

1. **The loudest demand in your age band is "toys for X-year-old" and gifting — and nobody converts it.** "toys for 4 year boy" is rank **974**; "return gifts for birthday party" rank **921**; "gift for girls age 8–10" **1,784**. Top-product conversion share on these is only **1–3%**. Shoppers are searching for an *answer*, not a brand.
2. **Print-based products already win "toy" queries.** The top-clicked result for "toys for 2+ year old girl" is a Qlect Busy Binder; for "educational toys for 3 year old" it is a Skillmatics activity book; for "toys for 2 year old boy / 3 years old girl" it is Storio flash cards. Paper learning products can rank on toy keywords — you don't need BIS toys to capture this demand.
3. **Learning-book terms sit at rank 10k–45k, and the leaders convert badly.** Examples: "phonics reading books level 1" (12.3k, click 22.8% / conversion 7.3%), "tracing books for kids ages 3–5" (27k, 15% / 5.6%), "colouring book for kids" (7.3k, 11% / 9.8%). Wonder House / PW / Pegasus own the shelf with generic, thin-paper, cheap sets.
4. **Festival demand is the steepest curve in the data.** "ganpati decoration setup for home": Q1 rank 59,237 → Q2 28,736 → **Q3 342**. "krishna dress for baby boy": 52,186 → 34,425 → **350**. "janmashtami decoration items": 168,031 → **2,985**. "diwali decor" is **1,005** in October. Top results are generic décor with ~10% click and ~4–5% conversion share on the Ganesh/Janmashtami terms.
5. **Sticker books are climbing every quarter.** "sticker book": 2,985 → 2,017 → **1,459** (top click 15% / conversion 6%). "mini sticker book": 113,477 → 37,726 → 15,459. "sticker book for girls": 98,349 → 86,161 → 24,285.
6. **Indian art is a stable high-rank lane.** "mandala art kit for adults" holds **~2,400–3,000** all year; "lippan art kit" 8.4k; "madhubani paintings" 13k; "rangoli" 14.7k (up from 44.6k in Q1).
7. **The funded competitors have thin coverage.** Skillmatics (466 Oct terms) and Imagimake (254) rank mostly 10k–60k. PepPlay (5), SparkLPlay (6) and WONDRBOX (3) are nearly invisible. Imagimake owns "mapology", "mystery mosaic", "mandala art kit for kids 6–12"; Skillmatics earns clicks on "flash cards for new born baby", "high contrast flash cards" and "doctor set". **A new Indian brand can take the unowned head terms.**

---

## 2. Scoreboard (17 candidate lines tested; top 10 chosen)

Anchor terms per line are in the evidence CSV. "Best rank" = best rank across all files.

| Line in §3 | Candidate line | Best rank | Top-product click / conv. share | Q1→Q3 | Fit /100 | Score |
|---|---|---|---|---|---|---|
| #1 | Festival craft & décor boxes | 342 | 9.8% / 5.4% | ↑↑ (seasonal) | 80 | **87.2** |
| #2 | Birthday return-gift activity packs | 921 | 8.0% / 1.8% | ≈ flat, strong | 80 | **75.1** |
| #3 | Premium Indian colouring & drawing books | 5,763 | 16.5% / 10.1% | ↑ | 93 | **73.4** |
| #4 | Indian sticker activity books | 1,459 | 24.7% / 15.3% | ↑↑ | 87 | **69.5** |
| #5 | Age-stage learning gift boxes (3/4/5 yr) | 11,962 | 7.2% / 2.8% | ↑ | 73 | **67.5** |
| #6 | Reusable brain-booster activity books (4–8) | 15,668 | 18.5% / 9.3% | ≈ | 93 | **63.6** |
| #7 (merged) | Moral/Panchatantra story sets | 12,216 | 19.1% / 12.1% | ≈ | 87 | **61.8** |
| #8 | Phonics & first reading (write-wipe) | 12,262 | 18.4% / 10.3% | ↑ (on key term) | 93 | **58.7** |
| — | Indian-themed clay craft kit | 1,392 | 19.6% / 15.6% | ↑ | 53 | 58.2 (wildcard, see §4) |
| #7 (merged) | Devotional kids (Chalisa / naam-lekhan) | 8,137 | 26.7% / 22.0% | ≈ | 100 | **57.8** |
| #9 | Mandala / Indian folk-art kits | 2,447 | 28.4% / 19.5% | ≈ | 80 | **55.7** |
| — | Scissor-skills / cut-and-paste books | 68,428 | 19.1% / 12.1% | ↑ | 93 | 53.7 (demand too small in this data) |
| #10 | Cursive handwriting write-wipe (5–8) | 10,040 | 29.1% / 19.2% | ≈ | 93 | 52.9 (reserve) |
| — | Baby 0–12m high-contrast & first books | 8,554 | 24.6% / 18.6% | ≈ | 73 | 48.9 (wildcard) |
| — | Hindi & regional write-wipe | 28,229 | 28.9% / 18.8% | ↑ on chart terms | 93 | 46.4 (extend later) |
| — | Science kits | 4,397 | 19.4% / 19.1% | ≈ | 33 | 32.6 (Red/BIS lane) |
| — | Magic water-reveal books | 31,468 | 24.7% / 23.0% | ≈ | 60 | 30.5 (Amber, weak demand) |

I merged "Devotional kids" and "Moral/Panchatantra stories" into one line (#7 below) because they share a buyer and a series shape. That turns 11 scored rows into the **10 products** in §3. The unnumbered rows (clay, scissor skills, baby, Hindi, science, magic water) are not in the Top 10; see §4.

---

## 3. THE TOP 10 — what to build

Price bands are working assumptions in line with your catalogue (₹249–₹549) and the Oct 2026 printing report; validate against COGS before locking. All lines stay in the **print/book/stationery/décor** lane you already operate.

### 1. 🪔 Utsav Boxes — Festival Craft & Décor Series  *(seasonal, build first)*
- **Evidence:** "ganpati decoration setup for home" 342 (Q3), "ganesh decoration items for home" 1,974, "janmashtami decoration items" 2,985, "diwali decor" 1,005, "diwali lights" 82, "clay for ganesha making" 9.7k, "rangoli stickers for door entrance" 14.3k (29.6k in Q1), "kolam stickers" 12.3k (28.9k in Q1). Top results are generic with ~5% conversion share.
- **Product:** one box per festival — Ganesh Chaturthi (eco-friendly paper mandap/backdrop, toran, activity booklet on the story), Janmashtami (jhanki backdrop, matki/peacock-feather craft, Krishna story), Diwali (paper diya/lantern craft, rangoli sticker sheets, kolam/rangoli guide), Rakhi (card + rakhi craft). Kid-craft + family décor.
- **Lane:** 🟢 ornamental festival décor (excluded from toy scope). **No LEDs, candles, balloons or plush** in the box.
- **Price:** ₹299–₹549. **Timing:** the data peaks in Aug–Oct (Q3 + Oct). Build **Diwali 2027 → Ganesh/Janmashtami 2027** first; photograph in Q1–Q2 2027 to rank before the season.
- **Why #1:** highest demand (rank 342), steepest seasonal curve, weak incumbents, 100% on-brand ("Sanskar").

### 2. 🎁 Return-Gift Activity Packs (birthday party, 6/12/24 packs)
- **Evidence:** "return gifts for birthday party" **921** (Q1 1,157 → Q3 921; Oct 1,623), "return gift for kids age 6–10" 3,421, "birthday return gift for kids" 5,114, "return gift for kids age 10–12" 7,433. Top-product conversion share is only **~1–3%**, so almost nobody is satisfied. Winners are random stationery kits and Butterfly's DIY catapult.
- **Product:** pre-bundled mini packs — mini write-wipe booklet or mini colouring book + sticker sheet + bookmark + doodle card, in a printed pouch with "Thank You" tag; age-banded (3–5, 5–8). SanskaTots branding is the upsell back to your books.
- **Lane:** 🟢 books/stationery. Avoid toys, whistles, projectiles. Ask your CA about mixed-supply GST on bundles (§4.4 of the Oct report).
- **Price:** ₹99–₹179 per pack, ₹599–₹1,499 per 6–12-pack. **Why:** extreme fragmentation + you already print the contents.

### 3. 🎨 Premium Indian Colouring & Drawing Books (thick paper, themed series)
- **Evidence:** "drawing book for kids 6–12" **5,763**, "kids colouring books" 26.5k → 12.2k → **6.1k (Oct)**, "colouring book for kids" 7.3k, "drawing book for kids 3–5" 14.2k, "colouring book for 3 year old" 77.8k → 34.4k. Wonder House leads with 10–26% click but only **~7–10% conversion** on several terms — shoppers click, then don't buy.
- **Product:** a series on Indian themes (Indian animals & birds, festivals, mythology heroes, Indian foods/transport) in 3 age bands; 150–200 GSM paper that survives markers; optional **wipe-clean laminated** edition (fits your reusable pillar).
- **Lane:** 🟢 bound book (colouring *kits* with crayons are BIS #122 — don't bundle crayons into the toy lane). **Price:** ₹199–₹349.

### 4. ⭐ Indian Sticker Activity Books (sticker-by-number, dot-sticker, scene)
- **Evidence:** "sticker book" 2,985 → 2,017 → **1,459**; "stickers for kids activity" 17.9k → 10.2k; "mini sticker book" 113k → 15k; "dot stickers for kids activity" 69.8k; "reward stickers for kids" 69.9k. Top product converts ~6–11%.
- **Product:** *Dot-a-Lot* (2–5, dot stickers), *Sticker Art India* (paint-by-sticker: Wild India, Heritage India), a reward-sticker chart book (ties to routine habits).
- **Lane:** 🟢 sticker-by-number and dot-sticker **books**; 🟡 avoid reusable "play-scene" sticker format until BIS #107 is cleared. **Price:** ₹199–₹549. (This also confirms #4/#5 of the Oct printing report.)

### 5. 📦 Age-Stage Learning Gift Boxes — "Little Learner Box 2+/3+/4+/5+"
- **Evidence:** "toys for 4 year boy" **974**, "toys for 2+ year old boy" 2,785, "educational toys for 3 year old" 12.7k, "toys for 3 years old girl" 12.0k, "gift for 5 year old girl" 22.6k (37.3k in Q1), "toys for 2+ year old girl" 18.3k. **Top-product conversion share 0.5–3%.** Top clicked: Qlect Busy Binder, Skillmatics activity book, Storio cards.
- **Product:** one box per age stage — 1 busy book or write-wipe book + sticker sheet + activity cards + parent guide. Title and A+ built around the exact buyer phrase ("gift for 4 year old", "educational toys for 3 year old").
- **Lane:** 🟡–🟢 stay **books + stationery**, no plastic play pieces. Test the box as a *mixed kit* with your CA/BIS consultant. **Price:** ₹699–₹1,199.
- **Quick win:** even before the box exists, add these exact phrases to your existing Busy Book and Pencil Control listings.

### 6. 🧠 Reusable Brain-Booster Activity Books (age 4–6, 6–8) — write-wipe mazes, patterns, logic
- **Evidence:** "activity book for 5 year old" 15.7k, "activity book for 3+ year old" 17.7k, "activity book for 4 year old" 35.9k, "activity book for 7 year old" 38.5k, "brain games for kids 3–5" 29.3k. Pegasus/PW "1001 Brain Booster" books lead with 15–32% click but **8–17% conversion**.
- **Product:** the same 300 GSM laminated, pen + duster format, with maze/pattern/spot-the-difference/odd-one-out/sequence pages. The competitor is a one-use paperback; yours is infinitely reusable.
- **Lane:** 🟢 book. **Price:** ₹399–₹499.

### 7. 📖 Sanskar Story Library — Panchatantra, Ramayana-for-kids, Hanuman Chalisa with meanings
- **Evidence:** "hanuman chalisa pocket book" 8.1k, "hanuman chalisa book" 15.7k, "vishnu sahasranamam book" 12.5k, "story books for 3+ year old" 12.4k, "panchatantra story books in english" 19k, "ramayana book for kids" 34.9k, "bhagavad gita for kids" 43.5k (your existing keyword). Leaders are generic adult/translation editions; kid editions only show up at ranks 35k–43k.
- **Product:** short illustrated board/picture books with transliteration + meaning + one reflective question; a **Hanuman Chalisa for Kids** and a **Naam-lekhan write-wipe** (Ram/Krishna/Hanuman, reusable) that adults also buy for parents. Pairs with your Shloka and Gita books.
- **Lane:** 🟢 book. **Price:** ₹199–₹399.
- **Honest note:** story sets are a commodity at ₹199–₹299; win on illustration, bilingual meaning, and the reusable naam-lekhan format.

### 8. 🔤 Phonics & First Reading — write-wipe (ladder step after your A–Z book)
- **Evidence:** "phonics reading books level 1" 16.9k → 14.3k → **12.3k**, "phonics flash cards" 26.7k, "phonics book" 64.7k → 44.5k, "phonics sound book" 140.7k → 45.5k, "jolly phonics books" 66.2k. Top product converts only **7–8%**.
- **Product:** sound → blend → CVC word → first sentence, with Indian-English cues, write-wipe pages and a card set. This is Stage 3–4 of your *English Learning Ladder* report.
- **Lane:** 🟢 book. **Price:** ₹399–₹449.

### 9. 🎴 Kala Kits — Mandala, Lippan, Madhubani & Warli starter kits
- **Evidence:** "mandala art kit for adults" **2,447**, "lippan art kit" 8.4k, "mandala art kit for kids 6–12" 11.7k (Imagimake), "madhubani paintings" 13.3k, "lippan art" 28.2k, "rangoli" 14.7k.
- **Product:** printed boards + brush/pen set + step guide; kids (8+) and adult editions. Top-clicked is a Wonder House *book*, not a kit — the kit format is open.
- **Lane:** 🟢 décor output, age-grade 10+/adult. **Price:** ₹399–₹799. Matches *Kala Kits* in the Oct printing report; the search data now backs it with a rank-2.4k anchor term.

### 10. ✍️ Cursive Handwriting Write-&-Wipe (age 5–8) — *reserve slot*
- **Evidence:** "cursive handwriting practice books" **10.0k** (best), "cursive writing book for 5 year old" 24.1k, "handwriting book for kids 5 to 7 years" 37.6k. Wonder House holds 19–50% click share, so this is the hardest fight in the list.
- **Product:** your A–Z write-wipe format extended to cursive and word-joins, with the same Red-Blue-Blue-Red guide. Low build effort because the layout exists.
- **Lane:** 🟢 book. **Price:** ₹399. Swap in **Hindi & regional write-wipe** here if you want language breadth (Hindi: 28.2k, up from 64.6k in Q1).

---

## 4. Wildcards and what I rejected

**Wildcards (high demand, but need a decision first)**
- **Indian-themed clay craft kit** — "clay for kids 3 to 10 years" **1,392**, "clay" 1,647, "air dry clay" 4.5k, "clay for ganesha making" 9.7k in Q3. This is bigger than any print line. But clay for children may be treated as a toy/art material; **get a BIS opinion first**. If green, make it a Utsav Box add-on (Ganesha mould + diya).
- **Baby 0–12m high-contrast cards/cloth book** — "flash cards for new born baby" 8.6k, "high contrast flash cards" 34.5k (↑ from 45.3k), "cloth books for babies" 25.9k. New buyer (new mothers) but Skillmatics, LYNREX and FirstCry hold it and infant-safety claims need care.
- **Hindi & regional write-wipe** — modest ranks (28k) but the strongest brand pillar; extend after the English ladder.

**Rejected or parked**
- **High-demand but out of lane (BIS toys / non-print):** cycles (337), carrom (519), kitchen sets (714), doctor sets (2.6k), Lego/blocks, RC cars, drones, squishies, costumes (Krishna dress 350 — apparel, not yours), science kits, jigsaw puzzles, board/memory games (tambola, ludo). The demand is real; the compliance and sourcing don't fit.
- **Magic water-reveal books** — rank 31k, weak demand, BIS #105 hidden-pictures category.
- **Scissor-skills books** — your Oct report ranks this #2; this data shows only rank 68k, so de-prioritise unless you have separate Meesho/Flipkart evidence.
- **Numbers / maths for kids** — almost no kid-numeracy terms appear above rank 180k apart from abacus (10k) and Vedic maths (35k). Search data doesn't support a standalone numbers book right now.

---

## 5. Suggested build order

| Wave | When | Products | Why |
|---|---|---|---|
| **A — now (Dec 2026–Jan 2027)** | print-ready fastest | #3 Colouring & Drawing, #6 Brain-Booster, #8 Phonics, #4 Sticker books | Same print workflow as existing books; no seasonality |
| **B — Feb–Apr 2027** | | #2 Return-Gift Packs, #5 Age-Stage Boxes, #7 Story Library | Reuse Wave A content as packs; run BIS/CA check on bundles |
| **C — shoot by Jun 2027, live by Jul** | seasonal | #1 Utsav Boxes (Rakhi/Janmashtami/Ganesh first, Diwali next), #9 Kala Kits | Data peaks Aug–Oct; rank needs 8–10 weeks of reviews before |
| **Reserve** | any | #10 Cursive / Hindi write-wipe, clay (if BIS green) | Fill gaps |

## 6. Immediate to-dos
1. Add "toys for 2/3/4 year old", "educational toys for 3 year old", "gift for 4 year old" to the existing Busy Book and Pencil Control listings (cheap test of finding #2).
2. One written BIS/CA opinion covering all 10 lines, plus clay and bundles (return-gift packs, gift boxes).
3. Pull Q4 data (Nov–Dec) and a prior-year Aug–Oct file for festival terms to confirm the seasonal curve before ordering festival stock.
4. Validate price bands with a COGS sheet for each line.
