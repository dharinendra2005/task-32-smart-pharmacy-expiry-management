# Client Problem Statement — Smart Pharmacy Chain (5 Stores)

## 1. Client Background
A regional retail pharmacy chain operates **5 neighborhood and clinic-attached pharmacy stores** across the city. Each branch stocks fast-moving prescription medicines, chronic-care drugs (cardiovascular and antidiabetic), antibiotics, and temperature-sensitive biologics including **insulin pens and vaccines**.

Although the chain uses standalone billing software at the counter to print customer invoices, its inventory coordination across the 5 stores remains completely manual. Store managers rely on memory, phone calls, and periodic physical shelf checks to track stock levels and expiry dates.

---

## 2. Current Business Situation
- **Billing export limitation:** Existing point-of-sale billing software only exports static `.csv` files; it provides neither cross-store stock visibility nor expiry forecasting.
- **Siloed store operations:** Each of the 5 stores places purchase orders independently without checking whether another branch already holds surplus stock of the exact same medicine.
- **Cold-chain vulnerability:** Each store operates medical refrigerators to hold vaccines and insulin between **2°C and 8°C**, but there is no centralized monitoring or automated breach alerting.
- **Reactive management:** The chain owner only discovers expired medicines during quarterly stock audits—or after a financial loss has already occurred.

---

## 3. Core Problems Identified
1. **Severe Monthly Expiry Losses (~₹1,20,000/month):** Medicines expire silently on shelves because near-expiry batches are not flagged early enough for discounting or inter-store redistribution.
2. **Duplicate Purchasing Across Stores:** Store A may hold excess near-expiry stock of a slow-moving medicine while Store B reorders fresh batches of the exact same item from a distributor.
3. **Delayed Inter-Store Transfers:** Without a centralized near-expiry board and transfer approval workflow, stock transfers happen too late—or not at all.
4. **Zero Centralized Expiry Visibility:** Managers lack a single view showing which batches expire within 7, 30, 60, or 90 days across all 5 branches.
5. **Cold-Chain Excursion Risk (₹80,000 Loss Incident):** Vaccines and insulin spoil rapidly when refrigerator temperatures drift outside **2°C–8°C**. During the previous summer, an undetected refrigerator failure ruined an entire batch of cold-chain stock worth **₹80,000**.
6. **No Automated Owner Alerts or Weekly Digests:** The owner needs timely **WhatsApp alerts** for urgent situations and structured **weekly executive reports** instead of manual spreadsheet compilation.

---

## 4. Who Is Affected?
| Stakeholder | How They Are Affected |
| :--- | :--- |
| **Pharmacy Chain Owner** | Suffers direct working-capital loss (₹14.4 lakh/year in expiry + ₹80,000 cold-chain spoilage) and lacks chain-wide oversight. |
| **Store Managers (5 Branches)** | Spend hours manually checking shelves, handling emergency stockouts, and writing off expired stock. |
| **Pharmacists & Dispensers** | Risk inadvertently handling near-expiry or compromised cold-chain products without automated safety gates. |
| **Patients & Customers** | Face medicine stockouts at one store even when stock sits idle at another, or risk reduced potency if cold-chain vaccines/insulin experience unlogged excursions. |

---

## 5. Root Causes — Why the Problem Occurs
1. **Memory-driven tracking:** Human memory cannot reliably track hundreds of medicine batches with staggered expiry dates across 5 locations.
2. **Lack of FEFO (First Expiry, First Out) visibility:** Without automated sorting by earliest expiry date, newer stock is often dispensed or transferred while older stock sits behind.
3. **Disconnected CSV billing data:** Valuable stock and batch data sits trapped in local billing CSV exports without centralized validation or consolidation.
4. **Unmonitored refrigeration:** Without automated threshold checks against the **2°C–8°C** window, compressor trips, power cuts, or door-ajar events go unnoticed overnight or during peak summer heat.

---

## 6. Transparent Financial Impact Calculations

### A. Monthly Expiry Loss
- **Average monthly medicine expiry loss across 5 stores:** **₹1,20,000** (equivalent to ~₹24,000 average loss per store per month).

$$\text{Monthly Expiry Loss} = ₹1,20,000$$

### B. Annual Expiry Loss
- Extrapolated over 12 operating months at the current wastage rate:

$$\text{Annual Expiry Loss} = ₹1,20,000 \times 12 = ₹14,40,000$$

### C. Cold-Chain Refrigerator Failure Impact
- Last summer, a single unmonitored refrigerator failure spoiled high-value vaccines and insulin:

$$\text{Recorded Cold-Chain Incident Loss} = ₹80,000$$

- Combined baseline annual exposure (recurring expiry + 1 major cold-chain outage):

$$\text{Total Annual Risk Exposure} = ₹14,40,000 + ₹80,000 = ₹15,20,000$$

### D. Projected Savings at 50% Expiry Loss Reduction
If centralized expiry tracking, FEFO inter-store transfers, and duplicate-order prevention reduce expiry losses by **50%**:

$$\text{Projected Monthly Savings} = ₹1,20,000 \times 50\% = ₹60,000\text{ / month}$$

$$\text{Projected Annual Savings} = ₹14,40,000 \times 50\% = ₹7,20,000\text{ / year}$$

$$\text{Remaining Monthly Expiry Loss (Post-Target)} = ₹1,20,000 - ₹60,000 = ₹60,000\text{ / month}$$

*(Note: Realized savings depend on operational adoption, timely transfer approvals, and consistent CSV data imports across all 5 stores.)*

---

## 7. Business Risks & Need for Automation
- **Margin Erosion:** Retail pharmacy net margins are tight; losing ₹14.4 lakh annually directly erodes store profitability.
- **Compliance & Patient Safety Risk:** Dispensing expired medicines or thermally degraded vaccines/insulin carries severe legal, ethical, and reputational penalties.
- **Why Automation Is Necessary:** A centralized SQLite-backed web dashboard solves these issues systematically by ingesting billing CSVs, classifying near-expiry batches into actionable urgency tiers, recommending FEFO transfers while blocking expired stock, monitoring 2°C–8°C cold-chain thresholds, dispatching instant WhatsApp alerts, and generating weekly owner reports automatically.
