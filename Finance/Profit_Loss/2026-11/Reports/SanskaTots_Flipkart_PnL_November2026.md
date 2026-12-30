# SanskaTots Flipkart P&L — November 2026

> Order cohort: every order **placed** in November 2026, regardless of which payment file it arrived in or when it settled.

## 1. Headline

| Metric | Value |
| --- | ---: |
| Net profit | Rs 12,402.58 |
| Gross profit (before ads) | Rs 13,880.71 |
| Gross sale value | Rs 39,506.00 |
| Settlement received/receivable | Rs 33,359.71 |
| Ad spend (incl. GST) | Rs 1,478.13 |
| Units sold | 126 |
| Orders | 152 |
| ASP per order | Rs 259.91 |
| ASP per unit | Rs 313.54 |
| Net profit per unit | Rs 98.43 |
| Net margin on gross sale | 31.39% |
| Gross margin | 35.14% |
| Avg COGS per unit | Rs 146.62 |
| ACOS | 3.74% |
| TACOS | 4.42% |
| ROAS | 26.73x |
| Return % (closed orders) | 3.29% |
| RTO % (closed orders) | 15.13% |

## 2. Cohort build

| Step | Rows |
| --- | ---: |
| Rows across all de-duplicated payment files | 731 |
| Excluded (order placed outside November 2026) | 579 |
| Kept (order placed in November 2026) | 152 |
| — real order lines | 152 |
| — fee-adjustment lines | 0 |
| Unique orders | 152 |

## 3. Order funnel

| Status | Orders | Units | Gross sale | Settlement | % of orders |
| --- | ---: | ---: | ---: | ---: | ---: |
| Delivered | 124 | 126 | Rs 33,433.00 | Rs 34,207.76 | 81.58% |
| RTO | 23 | 23 | Rs 4,922.00 | Rs 60.20 | 15.13% |
| Return | 5 | 5 | Rs 1,151.00 | Rs -908.25 | 3.29% |

- Return rate on closed orders: **3.29%** (excludes 0 still in transit)
- RTO rate on closed orders: **15.13%**
- Combined return + RTO leakage on all orders: **18.42%**

## 4. Ad spend

Base Rs 1,252.45 · GST Rs 225.68 · credits Rs 0.00 · **total Rs 1,478.13** across 8 of 30 days.

> Flipkart ad spend is the wallet consumption (Wallet Redeem + GST on Ads Fees) of campaigns settled in this month's payouts. Wallet top-ups are not used here: Flipkart deducts them from a later payout, so they lag the spend. They stay in the bank view.

| Campaign | Days | Spend | Share |
| --- | ---: | ---: | ---: |
| RH5IDJRWYKO2 | 8 | Rs 1,379.87 | 93.4% |
| QIR4FL4WFV48 | 8 | Rs 56.70 | 3.8% |
| HMJ6QXLCUKOS | 1 | Rs 41.56 | 2.8% |

## 5. Book-level P&L

| Book | Units | ASP | Gross sale | Settlement | COGS | Write-off | Gross profit | Ad alloc. | Net profit | NP/unit | NP % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Montessori Busy Book | 35 | Rs 314.71 | Rs 12,544.00 | Rs 10,508.92 | Rs -6,195.00 | Rs -318.60 | Rs 3,995.32 | Rs -469.34 | Rs 3,525.98 | Rs 100.74 | 28.1% |
| All In One Busy Book | 18 | Rs 450.44 | Rs 8,950.00 | Rs 8,307.68 | Rs -4,716.00 | Rs -157.20 | Rs 3,434.48 | Rs -334.87 | Rs 3,099.61 | Rs 172.20 | 34.6% |
| Animals Busy Book | 14 | Rs 274.43 | Rs 4,966.00 | Rs 4,042.68 | Rs -2,100.00 | Rs -180.00 | Rs 1,762.68 | Rs -185.80 | Rs 1,576.88 | Rs 112.63 | 31.8% |
| Indian Mythology Busy Book | 8 | Rs 369.12 | Rs 2,953.00 | Rs 2,973.02 | Rs -1,280.00 | Rs 0.00 | Rs 1,693.02 | Rs -110.49 | Rs 1,582.53 | Rs 197.82 | 53.6% |
| BhagavadGita Busy Book | 19 | Rs 134.61 | Rs 2,939.00 | Rs 2,283.70 | Rs -1,083.00 | Rs -68.40 | Rs 1,132.30 | Rs -109.96 | Rs 1,022.34 | Rs 53.81 | 34.8% |
| Learn Kannada Book | 12 | Rs 188.92 | Rs 3,217.00 | Rs 2,277.72 | Rs -1,272.00 | Rs -159.00 | Rs 846.72 | Rs -120.37 | Rs 726.35 | Rs 60.53 | 22.6% |
| Pencil Control Tracing Book | 9 | Rs 186.33 | Rs 1,677.00 | Rs 1,703.29 | Rs -1,098.00 | Rs 0.00 | Rs 605.29 | Rs -62.75 | Rs 542.54 | Rs 60.28 | 32.4% |
| Shloka and Mantras Book | 9 | Rs 122.78 | Rs 1,902.00 | Rs 899.04 | Rs -522.00 | Rs -121.80 | Rs 255.24 | Rs -71.16 | Rs 184.08 | Rs 20.45 | 9.7% |
| My First World Atlas | 2 | Rs 179.00 | Rs 358.00 | Rs 363.64 | Rs -208.00 | Rs 0.00 | Rs 155.64 | Rs -13.39 | Rs 142.25 | Rs 71.12 | 39.7% |

> Ad spend is reported by the marketplace at campaign level, not SKU level. It is allocated here pro-rata by gross sale, so per-book ACOS is a modelling assumption, not an observed figure.

## 6. Returns by book

| Book | Units sold | Units returned | Returns | RTO | Return % | Refunded | Return fees | Stock write-off | Total return cost | Cost per failure |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Montessori Busy Book | 35 | 6 | 3 | 3 | 7.50% | Rs 1,844.00 | Rs -536.55 | Rs -318.60 | Rs -855.15 | Rs -142.53 |
| All In One Busy Book | 18 | 2 | 0 | 2 | 0.00% | Rs 842.00 | Rs 0.00 | Rs -157.20 | Rs -157.20 | Rs -78.60 |
| Animals Busy Book | 14 | 4 | 0 | 4 | 0.00% | Rs 1,124.00 | Rs 0.00 | Rs -180.00 | Rs -180.00 | Rs -45.00 |
| Indian Mythology Busy Book | 8 | 0 | 0 | 0 | 0.00% | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 0.00 |
| BhagavadGita Busy Book | 19 | 4 | 1 | 3 | 4.55% | Rs 516.00 | Rs -164.85 | Rs -68.40 | Rs -233.25 | Rs -58.31 |
| Learn Kannada Book | 12 | 5 | 0 | 5 | 0.00% | Rs 950.00 | Rs 0.00 | Rs -159.00 | Rs -159.00 | Rs -31.80 |
| Pencil Control Tracing Book | 9 | 0 | 0 | 0 | 0.00% | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 0.00 |
| Shloka and Mantras Book | 9 | 7 | 1 | 6 | 6.25% | Rs 797.00 | Rs -206.85 | Rs -121.80 | Rs -328.65 | Rs -46.95 |
| My First World Atlas | 2 | 0 | 0 | 0 | 0.00% | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 0.00 |

Total return cost **Rs 1,913.25** = 15.4% of net profit.

## 7. SKU detail

| SKU | Book | Cost/unit | Orders | Units | Returns | RTO | ASP | Settle/unit | Contribution/unit | Succeeded | Return ship | Damage loss | Loss / succeeded per order | Net contribution/unit | Gross profit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ST-MBB-01 | Montessori Busy Book | Rs 177.00 | 40 | 35 | 3 | 3 | Rs 314.71 | Rs 323.94 | Rs 146.94 | 34 | Rs -536.55 | Rs -318.60 | Rs -25.15 | Rs 121.79 | Rs 3,995.32 |
| ST-AIOB-01 | All In One Busy Book | Rs 262.00 | 20 | 18 | 0 | 2 | Rs 450.44 | Rs 461.54 | Rs 199.54 | 18 | Rs 0.00 | Rs -157.20 | Rs -8.73 | Rs 190.81 | Rs 3,434.48 |
| ST-ABB-01 | Animals Busy Book | Rs 150.00 | 18 | 14 | 0 | 4 | Rs 274.43 | Rs 286.71 | Rs 136.71 | 14 | Rs 0.00 | Rs -180.00 | Rs -12.86 | Rs 123.85 | Rs 1,762.68 |
| ST-IMB-01 | Indian Mythology Busy Book | Rs 160.00 | 8 | 8 | 0 | 0 | Rs 369.12 | Rs 371.63 | Rs 211.63 | 8 | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 211.63 | Rs 1,693.02 |
| ST-BGK-01 | BhagavadGita Busy Book | Rs 57.00 | 22 | 19 | 1 | 3 | Rs 134.61 | Rs 136.03 | Rs 79.03 | 18 | Rs -164.85 | Rs -68.40 | Rs -12.96 | Rs 66.07 | Rs 1,132.30 |
| ST-LK-01 | Learn Kannada Book | Rs 106.00 | 17 | 12 | 0 | 5 | Rs 188.92 | Rs 189.81 | Rs 83.81 | 12 | Rs 0.00 | Rs -159.00 | Rs -13.25 | Rs 70.56 | Rs 846.72 |
| ST-PCB-01 | Pencil Control Tracing Book | Rs 122.00 | 9 | 9 | 0 | 0 | Rs 186.33 | Rs 189.25 | Rs 67.25 | 9 | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 67.25 | Rs 605.29 |
| ST-SMB-01 | Shloka and Mantras Book | Rs 58.00 | 16 | 9 | 1 | 6 | Rs 122.78 | Rs 122.88 | Rs 64.88 | 9 | Rs -206.85 | Rs -121.80 | Rs -36.52 | Rs 28.36 | Rs 255.24 |
| MFWA01 | My First World Atlas | Rs 104.00 | 2 | 2 | 0 | 0 | Rs 179.00 | Rs 181.82 | Rs 77.82 | 2 | Rs 0.00 | Rs 0.00 | Rs 0.00 | Rs 77.82 | Rs 155.64 |

> Return loss (return shipping + 30% damage on returned/RTO stock) is spread over succeeded orders (delivered + exchange; in-transit excluded): loss / succeeded per order = loss ÷ succeeded, and net contribution/unit = contribution/unit − that loss.

## 8. P&L statement

| Line | Amount | % of gross sale |
| --- | ---: | ---: |
| Gross sale value (incl. shipping & GST) | Rs 39,506.00 | 100.00% |
| Less: returns & RTO revenue reversal | Rs -6,073.00 | -15.37% |
| **NET REVENUE** | Rs 33,433.00 | 84.63% |
| Marketplace commission / selling fees | Rs 0.00 | 0.00% |
| Forward shipping & handling fees | Rs 0.00 | 0.00% |
| Return shipping / return handling fees | Rs -908.25 | -2.30% |
| Affiliate fee | Rs 0.00 | 0.00% |
| Claims recovered | Rs 60.20 | 0.15% |
| TDS / TCS | Rs -34.24 | -0.09% |
| Platform-funded offers / cashback | Rs 809.00 | 2.05% |
| **TOTAL SETTLEMENT (marketplace pays you)** | Rs 33,359.71 | 84.44% |
| Less: manufacturing cost of units sold | Rs -18,474.00 | -46.76% |
| Less: write-off on returns (30% of returned stock) | Rs -1,005.00 | -2.54% |
| **GROSS PROFIT** | Rs 13,880.71 | 35.14% |
| Less: marketplace ads (incl. GST) | Rs -1,478.13 | -3.74% |
| **NET PROFIT (November 2026 order cohort)** | Rs 12,402.58 | 31.39% |

## 9. Cash position

| Item | Amount |
| --- | ---: |
| Settlement already banked | Rs 33,359.71 |
| Settlement still receivable | Rs 0.00 |
| Total earned on November 2026 orders | Rs 33,359.71 |
| Ads charged this month | Rs 1,478.13 |
| Manufacturing outlay on units sold | Rs 18,474.00 |

**Bank settled in November 2026: Rs 28,920.29** across 16 payout(s), whichever month the orders were placed. It differs from the cohort's settled amount (Rs 33,359.71) by Rs -4,439.42: payouts also settle earlier months' orders, and this month's late orders are paid next month.

| Date | Reference | Kind | Amount |
| --- | --- | --- | ---: |
| 02 Nov 2026 | NFT-/XUTR/DEUTH026306A0CPXX | NEFT payout | Rs 1,597.40 |
| 02 Nov 2026 | NFT-/XUTR/DEUTH026306A0KA0X | NEFT payout | Rs 368.63 |
| 04 Nov 2026 | NFT-/XUTR/DEUTH02630870796X | NEFT payout | Rs 3,623.37 |
| 06 Nov 2026 | NFT-/XUTR/DEUTH02631028527X | NEFT payout | Rs 1,727.27 |
| 06 Nov 2026 | NFT-/XUTR/DEUTH026310A056CX | NEFT payout | Rs 426.96 |
| 09 Nov 2026 | AXISCN1527937416 | NEFT payout | Rs 2,088.91 |
| 09 Nov 2026 | NFT-/XUTR/DEUTH02631307533X | NEFT payout | Rs 1,491.51 |
| 11 Nov 2026 | NFT-/XUTR/DEUTH02631544715X | NEFT payout | Rs 799.20 |
| 11 Nov 2026 | NFT-/XUTR/DEUTH02631550694X | NEFT payout | Rs 903.10 |
| 13 Nov 2026 | NFT-/XUTR/DEUTH02631726970X | NEFT payout | Rs 450.62 |
| 13 Nov 2026 | NFT-/XUTR/DEUTH02631730084X | NEFT payout | Rs 861.87 |
| 16 Nov 2026 | AXISCN1534259304 | NEFT payout | Rs 2,040.96 |
| 16 Nov 2026 | NFT-/XUTR/DEUTH02632026395X | NEFT payout | Rs 1,152.85 |
| 18 Nov 2026 | ZERO_PAYMENT_ADVICE | NEFT payout | Rs 0.00 |
| 25 Nov 2026 | NFT-/XUTR/DEUTH02632947792X | NEFT payout | Rs 8,875.04 |
| 25 Nov 2026 | NFT-/XUTR/DEUTH026329A15X1X | NEFT payout | Rs 2,512.61 |

## 10. Break-even & sensitivity

- Break-even ad spend (gross profit before ads): **Rs 13,880.71** — you spent Rs 1,478.13 (10.6% of it).
- Break-even blended COGS per unit: **Rs 253.03** vs actual Rs 146.62 (headroom Rs 106.41).

Each failed order costs Rs 113.99 (return shipping Rs 70.00 + 30% stock write-off on a Rs 146.62 average unit):

| Return rate | Return cost | Net profit |
| --- | ---: | ---: |
| 3.29% | Rs 570.02 | Rs 12,402.49 |
| 4.00% | Rs 693.03 | Rs 12,279.48 |
| 6.00% | Rs 1,039.55 | Rs 11,932.96 |
| 8.00% | Rs 1,386.07 | Rs 11,586.44 |
| 10.00% | Rs 1,732.58 | Rs 11,239.93 |
| 12.00% | Rs 2,079.10 | Rs 10,893.41 |
| 15.00% | Rs 2,598.87 | Rs 10,373.63 |

## 11. Conservative view

Applying the observed 18.42% failure rate to the 0 orders still in transit:

| Item | Amount |
| --- | ---: |
| Settlement at risk | Rs 0.00 |
| Stock recovered (70% resellable) | Rs 0.00 |
| Extra return shipping | Rs 0.00 |
| **Reported net profit** | Rs 12,402.58 |
| **Conservative net profit** | Rs 12,402.58 |
| Downside risk | Rs 0.00 (0.0%) |
| Worst case (every in-transit order fails) | Rs 12,402.58 |

## 12. Returns & claims

| Metric | Value |
| --- | ---: |
| Closed orders (excludes 0 still in transit) | 152 |
| Customer returns | 5 (3.29%) |
| RTO / courier returns | 23 (15.13%) |
| Failed orders (return + RTO) | 28 (18.42%) |
| Units returned | 28 |
| Value refunded to customers | Rs 6,073.00 (15.37% of gross sale) |
| Return shipping paid | Rs 908.25 |
| Stock written off | Rs 1,005.00 |
| **Total return loss** | Rs 1,913.25 |
| Claims received (platform report) | Rs 60.20 |
| Claim recovery of return loss | 3.1% |
| Cancelled before shipping | 0 (0.0%) |

| Claim reason | Claims | Amount |
| --- | ---: | ---: |
| Seller Protection Fund payout | 2 | Rs 60.20 |

**By book**

| Book | Closed | Returns | RTO | Failed % | Return loss | Claims | Flag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Shloka and Mantras Book | 16 | 1 | 6 | 43.8% | Rs 328.65 | Rs 0.00 | HIGH |
| Learn Kannada Book | 17 | 0 | 5 | 29.4% | Rs 159.00 | Rs 0.00 | HIGH |
| Animals Busy Book | 18 | 0 | 4 | 22.2% | Rs 180.00 | Rs 28.70 |  |
| BhagavadGita Busy Book | 22 | 1 | 3 | 18.2% | Rs 233.25 | Rs 0.00 |  |
| Montessori Busy Book | 40 | 3 | 3 | 15.0% | Rs 855.15 | Rs 31.50 |  |
| All In One Busy Book | 20 | 0 | 2 | 10.0% | Rs 157.20 | Rs 0.00 |  |
| Indian Mythology Busy Book | 8 | 0 | 0 | 0.0% | Rs 0.00 | Rs 0.00 | clean |
| Pencil Control Tracing Book | 9 | 0 | 0 | 0.0% | Rs 0.00 | Rs 0.00 | clean |
| My First World Atlas | 2 | 0 | 0 | 0.0% | Rs 0.00 | Rs 0.00 | low volume |

**By SKU**

| SKU | Closed | Returns | RTO | Failed % | Return loss | Claims | Flag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ST-SMB-01 | 16 | 1 | 6 | 43.8% | Rs 328.65 | Rs 0.00 | HIGH |
| ST-LK-01 | 17 | 0 | 5 | 29.4% | Rs 159.00 | Rs 0.00 | HIGH |
| ST-ABB-01 | 18 | 0 | 4 | 22.2% | Rs 180.00 | Rs 28.70 |  |
| ST-BGK-01 | 22 | 1 | 3 | 18.2% | Rs 233.25 | Rs 0.00 |  |
| ST-MBB-01 | 40 | 3 | 3 | 15.0% | Rs 855.15 | Rs 31.50 |  |
| ST-AIOB-01 | 20 | 0 | 2 | 10.0% | Rs 157.20 | Rs 0.00 |  |
| ST-IMB-01 | 8 | 0 | 0 | 0.0% | Rs 0.00 | Rs 0.00 | clean |
| ST-PCB-01 | 9 | 0 | 0 | 0.0% | Rs 0.00 | Rs 0.00 | clean |
| MFWA01 | 2 | 0 | 0 | 0.0% | Rs 0.00 | Rs 0.00 | low volume |

**By payment mode**

| Mode | Closed | Returns | RTO | Failed % | Return loss | Claims | Flag |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| COD | 95 | 3 | 19 | 23.2% | Rs 1,402.05 | Rs 60.20 |  |
| Prepaid | 57 | 2 | 4 | 10.5% | Rs 511.20 | Rs 0.00 |  |

- Highest failure rate: Shloka and Mantras Book at 43.8% (7 of 16 closed), against 18.4% overall.
- Costliest returns: Montessori Busy Book, 855.15 lost to return shipping and unsellable stock.
- COD orders fail 23.2% of the time against 10.5% for Prepaid.
- Claims recovered 60.20, which is 3.1% of the 1913.25 return loss.
- 26 of 28 failed orders have no claim against them. Check whether any came back wrong, damaged or incomplete.

---

_Assumptions: 70% of returned/RTO stock is resellable (30% written off); return shipping Rs 70.00 per failed order; units sold = delivered + in transit + exchange._
