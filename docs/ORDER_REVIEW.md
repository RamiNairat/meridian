# Order review · Data dictionary and buyer guide

Use this tool for repeat products at one store, from one supplier. Start with the order you would actually place. Reserve money for prior commitments and unrelated purchases before setting the cash limit. The tool cannot submit orders.

## Reproduce the worked decision

Select **Load private files** in local mode. Use the [four synthetic files](../samples/review) with store **Harbour Shop**, supplier **Field & Finch**, close **2026-11-30**, budget **360.00**, lead **3**, holding **0.02**. Use draft.csv first. Check the landed cost, simple terms, open delivery completeness, sales history, unplaced draft and complete item list boxes. Leave “no open deliveries” and “omitted dates had zero sales” unchecked. Choose **Preview files**. Verify the source columns, row counts and original quantities before **Review this draft**.

The private source label describes the input route. These sample files are artificial. The example and file route use the same validation and calculation. Their source identifiers differ.

**When to keep the order.** Repeat with [keep-draft.csv](../samples/review/keep-draft.csv) as your draft. It already orders 12, 0 and 8 units of A, B and C. Spend is CAD 304, expected sales are 40 units and contribution is CAD 466.44. No supported improvement was found, so the draft stands. [Download the full decision](../results/v22/keep-draft.csv).

## Before loading business data

Use a trusted single-user computer and browser profile. Keep files outside the project, Git, shared folders and cloud sync. Use product identifiers and business aliases. Remove personal details and unrelated columns before loading. Even unused columns travel to the local preview. Keep the server on loopback. The pilot has no user authentication.

| Review detail | Meaning |
|---|---|
| Store and supplier | One of each. Use the identifier rules below. |
| Close of business | Local calendar date of the stock count, history cutoff and commitments. The following day is day 0. |
| Budget | CAD available for this new order only, from 0 to 1,000,000.00. |
| Lead days | One whole number from 0 to 21 for all items. Day 0 delivery precedes the first sale. |
| Holding | CAD per unit remaining after sales each night, including the final night. |
| Review | Fixed at seven days. The comparison ends after lead plus seven calendar days. |

Confirm that costs include all per-unit landed expenses, prices are net of selling fees, and no additional order rules apply. Minimum spend, freight tiers, variable taxes, bundles, preorders, mixed lead times and foreign currencies are outside scope. Confirm all known receipts, sales coverage and the separation of draft and placed orders. The software cannot independently verify those declarations. An unconfirmed condition limits the result to arithmetic checks. Resolve ambiguous commitments with the buyer before comparing orders.

## File format

Use UTF-8, a comma separator and a header row. A UTF-8 BOM is accepted. Use 1–30 unique, nonempty column names up to 80 characters each. Exact field names map automatically. For different names, preview, assign a distinct column to each required field and preview again. Check the first three records. The first 60 validation issues can be shown at once. A change invalidates the previous preview.

- No file may exceed 750,000 bytes. The complete JSON request, including escaped text, must fit within 1,100,000 bytes. Retain the most recent 42 calendar days if history makes a request too large.
- Identifiers are case-sensitive. Use 1–60 letters, digits or underscores. Spaces, periods, apostrophes, ampersands and hyphens are also allowed after the first character. Preserve leading zeros in spreadsheets. Surrounding field whitespace is trimmed.
- Dates are YYYY-MM-DD in 2000–2099. Counts are unsigned integers, normally 0–99,999. Use plain CAD amounts such as 12 or 12.50, up to two decimal places. Omit currency symbols, thousands separators and exponents. Unit money fields and holding are capped at CAD 9,999.99.

| File and grain | Columns and rules |
|---|---|
| [items.csv](../samples/review/items.csv) · 1–60 unique SKUs | **sku** identifies the product. **on_hand_units** is sellable stock at close. **landed_cost_cad** is cost per unit. Blank or zero prevents advice. **net_sale_price_cad** is revenue per sale after selling fees, before landed cost. **units_per_pack** is 1–999. **max_packs** is the supplier cap for the new order, 0–100. |
| [sales.csv](../samples/review/sales.csv) · up to 20,000 SKU-date rows | **date** must be on or before close. **sku** must exist in items. **units_sold** is gross fulfilled units, excluding returns. **in_stock** is 1 for fully available or 0 for unavailable. Use zero units when unavailable. Resolve partial-day records before import. Do not label lost sales as measured demand. |
| [inbound.csv](../samples/review/inbound.csv) · up to 500 open lines | **line_id** is unique across the file. **sku** references items. **due_date** must be after close. **outstanding_units** is 1–99,999 remaining units. Include all obligations known at close. Resolve overdue lines and update stock first. For no deliveries, supply the header only and confirm absence. |
| [draft.csv](../samples/review/draft.csv) · up to 60 unique SKUs | **sku** references items. **units** is the exact proposed unplaced quantity in individual units. A missing SKU becomes zero only if the complete product list is confirmed. Enter zero explicitly when possible. |

A genuine zero with availability 1 enters the forecast. Unavailable days are censored. An absent date has unknown sales unless the buyer explicitly confirms zero sales on omitted dates. Either way, its availability stays unknown and it cannot count toward the history threshold. Present stock says nothing about past availability.

Invalid keys, dates, values and contradictory declarations prevent activation. Nonpositive margin, unknown cost, insufficient history or unsupported terms withhold the basket recommendation. An unknown spend remains blank. Known spend is a lower bound. Full-pack, cap and cash violations preserve the draft for correction and can still allow a separate feasible alternative. The application suppresses economic comparisons to an infeasible draft.

## How to interpret a decision

1. For each item take the last 42 dates through close. Require at least 28 fully available days and positive sales on at least half of them. Use their arithmetic mean as daily demand. This heuristic targets regular sellers. It does not adjust for promotions, trend, seasonality, substitution or stockouts within a day.
2. Draw 128 paths by independently resampling available days with replacement for each future date and SKU. NumPy uses `default_rng([2201, key])`, where key is the first eight SHA-256 bytes of the UTF-8 SKU interpreted as an unsigned little-endian integer. Every order sees the same paths. This empirical distribution can miss future shocks and correlated demand.
3. Receive committed units before sales on their due date. Show later receipts separately. Receive the new order before sales on day equal to lead. Sell up to available stock and lose unmet demand. The **early** loss occurs before the new order can arrive.
4. The request rounds the 90th percentile of avoidable post-arrival shortages up to full packs, using the higher observed quantile. The quantile limits the search grid. Actual service can fall below it. Greedy ranks positive marginal contribution per dollar and skips unaffordable packs. The optimizer searches whole packs through the lower of request and cap, subject to cash. There is no extra service premium. A certificate covers this grid only. At a deadline, the existing engine compares verified candidates and labels an unproven fallback.
5. Drafts and edits are simulated at their actual units even above the request. A feasible draft stands unless the best supported alternative strictly improves expected contribution. An edited basket is always uncertified. Use **Discard edit** to return to the prior comparison.
6. **Spend** is new units times landed cost. **Contribution** sums served units times unit margin, less nightly holding on all closing stock. Unsold inventory retains its landed value. There is no terminal markdown, financing adjustment or estimate of later effects. **Fill** is total expected served units divided by total expected demand. Higher contribution need not maximize fill or minimize spend.

## Export and follow-up

**Print summary** includes up to five item rows and the omitted count. Long warnings and reasons may be abbreviated. **Detailed CSV** includes every accepted SKU, including unscored lines, once per case. Invalid files must be corrected at preview. The detailed file uses cents for money, including fractional cents for expectations. Displayed CAD is rounded. Import identifiers as text.

| Export fields | Interpretation |
|---|---|
| run, input_hash, solver_hash, version, source | Run fingerprint, normalized input digest, solver source digest, adapter version and source type. A change in edit quantities changes the run. |
| asof, origin, arrival, end, lead, review_days, budget, holding, confirmations | Close, first forecast day, new receipt date, inclusive final date and shared assumptions. |
| case, selected, choice, case_scored, case_feasible, case_problems | Draft, greedy, optimizer or edit. Selection identifies the software recommendation. Buyer choice is recorded separately. Blank economics are unavailable. |
| case_spend, case_known_spend, case_served, case_fill, case_contribution | Basket totals repeat on each line. Use one row per case for totals. Fill is a fraction. |
| available, unavailable, missing, zero, positive, observed, daily | Counts of days, fulfilled units on available days and estimated daily rate. |
| stock, inbound, later, receipts, early, request, pack, cap | Opening units, in-period and later commitments, line details, pre-arrival lost units, requested packs, units per pack and maximum packs. |
| units, spend, served, demand, held, ending, contribution | Order units, line cash, expected sales, demand, unit-nights, closing units and projected contribution. Sum within a case. |
| checks, item_warnings, line_warnings, recommendation_reason, case_status, optimizer_status | Blockers and changes. Solver diagnostics apply only to the optimizer. |

For a pilot, save the buyer's dated draft before revealing any advice. Preview confirms the original. Under **Pilot record**, pick the feasible basket actually chosen, give a reason for each line, then download. The record classifies changes as accepted, declined, modified or unchanged. Elapsed seconds run from opening the private form to download and include idle time. Preserve the detailed CSV with the same run ID.

After the horizon, manually complete the downloaded record for the chosen order. Enter receipt dates and units, gross fulfilled units, observed stockout days, closing units and the last date observed. Leave unknowns blank. A stockout is evidence of constrained sales. It does not reveal unmet demand. Other orders remain counterfactual.

**Clear session** discards the active review and cancels pending UI updates. Leaving the review section clears it too. The review API revalidates each request without sharing the original demo's model or order caches. Private review data is held in memory and excluded from application logs and web storage. The legacy analytics import is a different workflow with its own storage. Clear cannot recall downloads or print jobs, erase operating-system traces, or control browser extensions. In read-only mode the server rejects private review requests and offers synthetic inputs only.
