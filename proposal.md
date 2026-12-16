# One-Page Client Proposal — Smart Pharmacy Inventory & Cold-Chain System

**Prepared For:** Pharmacy Chain Owner (5 Stores)  
**Project Name:** Smart Pharmacy Inventory Management, Near-Expiry Tracking & Cold-Chain Monitoring System  
**Target Environment:** Web-based Dashboard (Python + Streamlit + SQLite)

---

## 1. Client Problem Summary
Across 5 pharmacy stores, the business currently loses approximately **₹1,20,000 per month (₹14,40,000 annually)** due to unmonitored medicine expiries, duplicate ordering, and delayed inter-store stock transfers. Additionally, an unmonitored refrigerator failure caused **₹80,000** in vaccine and insulin spoilage. Inventory relies heavily on manual memory and standalone billing CSV exports, with no automated alerts or weekly executive reporting.

## 2. Proposed Solution
Deploy a centralized, lightweight **5-Store Pharmacy Operations Dashboard** that consolidates billing CSV exports into a relational SQLite database, ranks near-expiry batches automatically, recommends **FEFO (First Expiry, First Out)** inter-store stock transfers, monitors vaccine/insulin storage against the **2°C–8°C** safe range (via CSV logger import and built-in simulator until IoT probes are installed), sends configurable **WhatsApp alerts**, and exports **weekly PDF/CSV executive reports**.

## 3. Features to Be Delivered
| Module | Key Capabilities |
| :--- | :--- |
| **1. Executive Dashboard** | Chain-wide KPIs across 5 stores, expiry exposure charts, cold-chain status, and transparent loss/savings calculations. |
| **2. Multi-Store Inventory & CSV Import** | Full CRUD for batches across 5 stores, search/filtering, and validated billing software CSV import with row-level error reporting. |
| **3. Near-Expiry Tracking Board** | Color-coded urgency classification: Critical (≤7d), High (≤30d), Medium (≤60d), Upcoming (≤90d), and Expired quarantine (never transferable). |
| **4. Inter-Store FEFO Transfers** | Matches excess near-expiry stock with low-stock branches; supports request, approval/rejection, atomic stock updates, and duplicate/expired guards. |
| **5. Cold-Chain Monitoring (2°C–8°C)** | Store-wise fridge cards, historical trend chart, High (>8°C), Low (<2°C), and Failure (≥12°C / ≤0°C) warnings via CSV logger & simulator. |
| **6. WhatsApp Alert System** | Configurable Meta WhatsApp Cloud API / Twilio integration via `.env`, plus clearly labelled Demo/Simulated mode and alert history log. |
| **7. Weekly Executive Reports** | One-click weekly summary with downloadable **CSV** and **ReportLab PDF** files covering inventory, expiries, transfers, and violations. |

## 4. Estimated Delivery Timeline (4 Weeks)
- **Week 1:** Database schema, billing CSV format mapping, and core inventory + expiry calculation engine.
- **Week 2:** Multi-store inventory UI, Near-Expiry Board, and FEFO inter-store transfer approval workflow.
- **Week 3:** Cold-chain monitoring (2°C–8°C), WhatsApp API/Demo integration, and Weekly PDF/CSV report generator.
- **Week 4:** Automated testing, staff onboarding across 5 stores, pilot validation with real billing CSVs, and handover.

## 5. Rough Development & Setup Cost Estimate
| Item | Estimated Cost (INR) | Assumptions |
| :--- | ---: | :--- |
| **Software Design & Core Development** | ₹35,000 | Internship / MVP build using open-source Python, Streamlit, and SQLite (zero software license fees). |
| **CSV Mapping, Testing & Staff Training** | ₹8,000 | Assumes existing billing software exports standard CSVs; 2 remote/on-site training sessions for 5 managers. |
| **Optional Cloud Hosting & WhatsApp API** | ₹1,500 – ₹3,000 / mo | Optional if hosted on a cloud VM instead of local owner PC; Meta/Twilio messaging billed per conversation. |
| **Optional Physical IoT Temperature Sensors** | ₹15,000 – ₹25,000 | ~₹3,000–₹5,000 per Wi-Fi/USB logger for 5 fridges (excluded from software scope; CSV logger supported immediately). |
| **Total One-Time Software MVP Estimate** | **₹43,000** | Excludes optional hardware sensors and ongoing third-party WhatsApp conversation fees. |

## 6. Major Project Risks & 7. Risk Mitigation
| Risk | Mitigation Strategy |
| :--- | :--- |
| **Inconsistent billing CSV exports or missing dates** | Strict row-level CSV validator with clear error tables and downloadable CSV templates. |
| **Staff skipping transfer approvals or data entry** | Weekly owner PDF/CSV report highlights pending transfers and stale store updates; simple browser UI. |
| **Expired stock accidentally moved between branches** | Hard system-level block preventing creation or approval of transfers for any batch with `days_to_expiry < 0`. |
| **False confidence without physical cold-chain sensors** | UI explicitly labels Simulator vs CSV logger readings; recommends pairing with digital probes for 24/7 live telemetry. |

## 8. Success Measurement & Targets
*(Target outcomes are operational goals to be measured against real store billing data over a 90-day pilot; actual financial results are not guaranteed without live operational data.)*
- **Reduce expiry losses by ≥50% within 3 months** (target benchmark: ₹60,000/month saved vs ₹1,20,000 baseline).
- **Reduce medicine wastage** by flagging Critical (≤7d) and High (≤30d) batches early.
- **Improve inter-store stock transfers** by matching surplus stock to branch shortages before fresh reorders.
- **Ensure zero cold-chain breaches go unnoticed** via automated 2°C–8°C threshold alerts.
- **Deliver weekly executive reports** every week in CSV and PDF formats.
- **Achieve 100% centralized inventory visibility** across all 5 pharmacy stores.
