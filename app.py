import csv
import io
from pathlib import Path
from uuid import uuid4

import streamlit as st

from reorder import USAGE_FIELDS, apply_usage, inventory_from_csv, new_state, receive_request, requests_csv

ROOT = Path(__file__).parent
SAMPLES = ROOT / "samples" if (ROOT / "samples").is_dir() else ROOT


def load_inventory(data):
    try:
        st.session_state.workspace = new_state(inventory_from_csv(data))
        st.rerun()
    except (ValueError, csv.Error) as error:
        st.error(str(error))


def log_usage(data):
    try:
        updated, created, skipped = apply_usage(st.session_state.workspace, data)
        st.session_state.workspace = updated
        return created, skipped
    except (ValueError, csv.Error) as error:
        st.error(str(error))
        return None


st.set_page_config(page_title="Café Reorder Desk", page_icon="☕", layout="centered")
st.markdown(
    """
    <style>
    [data-testid="stAppViewContainer"] {background: #f5f5f7;}
    [data-testid="stMainBlockContainer"] {max-width: 58rem; padding-top: 4rem;}
    h1, h2, h3 {letter-spacing: -.035em;}
    [data-testid="stForm"], [data-testid="stMetric"] {
        background: white; border: 1px solid #dedee3; border-radius: 18px;
        box-shadow: 0 4px 20px #24242b08;
    }
    [data-testid="stMetric"] {padding: 1rem;}
    button {transition: background-color 150ms ease, transform 150ms ease;}
    button:active {transform: scale(.98);}
    @media (prefers-reduced-motion: reduce) {
        button {transition: none;}
        button:active {transform: none;}
    }
    </style>
    """,
    unsafe_allow_html=True,
)
st.title("Café Reorder Desk")
st.write("Record what the café used. Low stock creates a purchase draft for you.")

if "workspace" not in st.session_state:
    st.session_state.workspace = None

if st.session_state.workspace is None:
    st.header("Set up your stock")
    st.write("Start with coffee beans and oat milk to try the workflow.")
    if st.button("Start with sample stock", type="primary"):
        load_inventory((SAMPLES / "inventory.csv").read_bytes())
    with st.expander("Import your own stock from CSV"):
        opening = st.file_uploader("Stock list", type="csv")
        if opening is not None and st.button("Load stock list"):
            load_inventory(opening.getvalue())
        st.download_button("Download stock template", (SAMPLES / "inventory.csv").read_bytes(), "inventory.csv", "text/csv")
    st.stop()

workspace = st.session_state.workspace
name = st.selectbox("Ingredient", list(workspace["inventory"]))
item = workspace["inventory"][name]
left, right = st.columns(2)
stock_metric = left.empty()
request_metric = right.empty()

with st.form("record_usage", clear_on_submit=True):
    st.subheader("Record what you used")
    used = st.number_input(
        f"Amount used ({item['unit']})", min_value=0.0, value=None,
        step=0.1, format="%.3f", placeholder="Enter an amount",
    )
    submitted = st.form_submit_button("Save usage", type="primary")

if submitted:
    if used is None or used <= 0:
        st.error("Enter an amount greater than zero.")
    else:
        data = io.StringIO()
        writer = csv.writer(data)
        writer.writerow(USAGE_FIELDS)
        writer.writerow((uuid4().hex, name, f"{used:.3f}"))
        result = log_usage(data.getvalue().encode())
        if result is not None:
            if result[0]:
                st.success(f"Usage saved. A purchase draft was created for {name}.")
            elif name in st.session_state.workspace["requests"]:
                st.success(f"Usage saved. The existing purchase draft for {name} is still open.")
            else:
                st.success("Usage saved.")

with st.expander("Batch entry and sample CSVs"):
    usage = st.file_uploader("Usage CSV", type="csv")
    if usage is not None and st.button("Save usage from CSV"):
        result = log_usage(usage.getvalue())
        if result is not None:
            created, skipped = result
            st.success(f"File processed. New drafts: {created}. Previously logged rows skipped: {skipped}.")
    for filename, label in (
        ("inventory.csv", "Download sample stock"),
        ("usage-1.csv", "Download sample usage 1"),
        ("usage-2.csv", "Download sample usage 2"),
    ):
        st.download_button(label, (SAMPLES / filename).read_bytes(), filename, "text/csv")

workspace = st.session_state.workspace
requests = workspace["requests"]
item = workspace["inventory"][name]
stock = f"{item['stock']:f}"
if "." in stock:
    stock = stock.rstrip("0").rstrip(".")
stock_metric.metric("On hand", f"{stock} {item['unit']}")
request_metric.metric("Open purchase drafts", len(requests))

st.header("Purchase drafts")
if not requests:
    st.info("No drafts yet. A draft appears when stock drops below the reorder point.")
else:
    for request in requests.values():
        with st.container(border=True):
            st.subheader(f"{request['ingredient']} · {request['quantity']:f} {request['unit']}")
            st.caption(request["request_id"])
    st.download_button("Download drafts CSV", requests_csv(requests), "purchase-requests.csv", "text/csv")
    with st.expander("Record a delivery"):
        delivered = st.selectbox("Draft received in full", list(requests), format_func=lambda key: f"{requests[key]['request_id']} · {key}")
        st.caption("This adds the full draft quantity to stock and closes the draft.")
        if st.button("Confirm full delivery"):
            st.session_state.workspace = receive_request(workspace, delivered)
            st.rerun()

with st.expander("View all stock"):
    st.dataframe([
        {"Ingredient": key, "On hand": f"{value['stock']:f} {value['unit']}",
         "Reorder below": f"{value['reorder_point']:f} {value['unit']}"} 
        for key, value in workspace["inventory"].items()
    ], hide_index=True)

with st.expander("Reset demo"):
    st.caption("Clears the stock list, usage records, and drafts in this session.")
    if st.button("Clear session data"):
        st.session_state.workspace = None
        st.rerun()
