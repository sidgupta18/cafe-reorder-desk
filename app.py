import csv
from pathlib import Path

import streamlit as st

from reorder import apply_usage, inventory_from_csv, new_state, receive_request, requests_csv

SAMPLES = Path(__file__).parent


def load_inventory(data):
    try:
        st.session_state.workspace = new_state(inventory_from_csv(data))
        st.success("Inventory loaded.")
    except (ValueError, csv.Error) as error:
        st.error(str(error))


def log_usage(data):
    try:
        updated, created, skipped = apply_usage(st.session_state.workspace, data)
        st.session_state.workspace = updated
        st.success(f"{created} new draft(s). {skipped} previously logged event(s) skipped.")
    except (ValueError, csv.Error) as error:
        st.error(str(error))


st.set_page_config(page_title="Café Reorder Desk", page_icon="☕")
st.title("Café Reorder Desk")
st.write("Log ingredient usage and automatically draft a purchase request when stock falls below its reorder point.")

if "workspace" not in st.session_state:
    st.session_state.workspace = None

with st.expander("Sample CSVs", expanded=st.session_state.workspace is None):
    for filename, label in (
        ("inventory.csv", "Inventory"),
        ("usage-1.csv", "Usage 1 · crosses reorder point"),
        ("usage-2.csv", "Usage 2 · checks duplicate prevention"),
    ):
        st.download_button(label, (SAMPLES / filename).read_bytes(), filename, "text/csv", key=filename)

with st.form("inventory"):
    opening = st.file_uploader("Inventory CSV", type="csv", disabled=st.session_state.workspace is not None)
    stock_submit = st.form_submit_button("Load inventory", disabled=st.session_state.workspace is not None)
if stock_submit:
    if opening is None:
        st.error("Choose an inventory CSV first.")
    else:
        load_inventory(opening.getvalue())
if st.session_state.workspace is None:
    if st.button("Load sample inventory"):
        load_inventory((SAMPLES / "inventory.csv").read_bytes())
        st.rerun()
    st.stop()

with st.form("usage"):
    usage = st.file_uploader("Ingredient usage CSV", type="csv")
    usage_submit = st.form_submit_button("Log usage")
if usage_submit:
    if usage is None:
        st.error("Choose a usage CSV first.")
    else:
        log_usage(usage.getvalue())

st.subheader("Inventory")
workspace = st.session_state.workspace
st.dataframe([
    {
        "Ingredient": name, "Unit": item["unit"], "Stock": str(item["stock"]),
        "Reorder point": str(item["reorder_point"]),
        "Status": "Below reorder point" if item["stock"] < item["reorder_point"] else "In stock",
    }
    for name, item in workspace["inventory"].items()
], hide_index=True)

st.subheader("Open purchase requests")
st.caption("Drafts stay open until received. An open draft retains its original quantity; later usage does not create another draft.")
requests = workspace["requests"]
if requests:
    st.table(list(requests.values()))
    st.download_button("Download purchase requests CSV", requests_csv(requests), "purchase-requests.csv", "text/csv")
    name = st.selectbox("Request received in full", list(requests), format_func=lambda name: f'{requests[name]["request_id"]} · {name}')
    if st.button("Record receipt"):
        st.session_state.workspace = receive_request(workspace, name)
        st.rerun()
else:
    st.info("No open purchase requests.")

with st.expander("Reset demo"):
    st.caption("Clears inventory, usage and open requests for this session.")
    if st.button("Clear session data"):
        st.session_state.workspace = None
        st.rerun()
