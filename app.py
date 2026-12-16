"""Main Streamlit entry point for Smart Pharmacy Inventory, Near-Expiry & Cold-Chain System."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from database.database import ensure_initialized, reset_and_reseed_db
from modules.cold_chain import render_cold_chain
from modules.dashboard import render_dashboard
from modules.expiry_tracking import render_expiry_tracking
from modules.inventory import render_inventory
from modules.stock_transfer import render_stock_transfer
from modules.weekly_reports import render_weekly_reports
from modules.whatsapp_alerts import get_whatsapp_config, render_whatsapp_alerts


def main() -> None:
    """Configure Streamlit app, initialize SQLite database, and route selected module."""
    st.set_page_config(
        page_title="Smart Pharmacy Chain | Expiry & Cold-Chain System",
        page_icon="💊",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    ensure_initialized()

    # Subtle clean UI styling
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.5rem; padding-bottom: 2rem; }
        div[data-testid="stMetric"] {
            background-color: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 12px 14px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    pages = {
        "1. Executive Dashboard": render_dashboard,
        "2. Multi-Store Inventory & CSV": render_inventory,
        "3. Near-Expiry Tracking Board": render_expiry_tracking,
        "4. Inter-Store Stock Transfers": render_stock_transfer,
        "5. Cold-Chain Monitoring (2°C–8°C)": render_cold_chain,
        "6. WhatsApp Alert System": render_whatsapp_alerts,
        "7. Weekly Executive Reports": render_weekly_reports,
    }

    with st.sidebar:
        st.title("Smart Pharmacy Chain")
        st.caption("5-Store Operations, FEFO Transfers & Cold-Chain Protection")

        query_page = st.query_params.get("page", "")
        page_names = list(pages.keys())
        default_index = 0
        if query_page:
            for idx, name in enumerate(page_names):
                if query_page.lower() in name.lower():
                    default_index = idx
                    break

        selected_page = st.radio("Navigation", page_names, index=default_index)

        st.divider()
        wa_cfg = get_whatsapp_config()
        st.markdown("**System Status**")
        st.write(f"- Database: `SQLite (5 Stores)`")
        st.write(f"- Cold-Chain: `Simulator / CSV Mode`")
        st.write(f"- WhatsApp: `{wa_cfg['effective_mode']}`")

        st.divider()
        if st.button("Reset Synthetic Sample Data", help="Restores initial synthetic sample data across all 5 stores"):
            reset_and_reseed_db()
            st.success("Database reset with fresh synthetic sample data.")
            st.rerun()

    pages[selected_page]()


if __name__ == "__main__":
    main()
