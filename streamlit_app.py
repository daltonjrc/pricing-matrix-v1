import streamlit as st
import requests
from requests.auth import HTTPBasicAuth
import uuid 
import streamlit.components.v1 as components

# --- 1. THE MATH ENGINE (Identical) ---
def get_tier_data(qty, override="Auto-Calculate"):
    tiers = {
        "12-24": {"markup": 2.0, "p_chg": 1.25, "setup": 60.0, "div": 12, "lbl": "12-24"},
        "25-49": {"markup": 1.9, "p_chg": 1.10, "setup": 60.0, "div": 25, "lbl": "25-49"},
        "50-99": {"markup": 1.8, "p_chg": 0.85, "setup": 60.0, "div": 50, "lbl": "50-99"},
        "100-249": {"markup": 1.7, "p_chg": 0.60, "setup": 60.0, "div": 100, "lbl": "100-249"},
        "250-499": {"markup": 1.6, "p_chg": 0.45, "setup": 60.0, "div": 250, "lbl": "250-499"},
        "500-999": {"markup": 1.5, "p_chg": 0.35, "setup": 60.0, "div": 500, "lbl": "500-999"},
        "1000+": {"markup": 1.4, "p_chg": 0.28, "setup": 60.0, "div": 1000, "lbl": "1000+"}
    }
    if override != "Auto-Calculate": return tiers.get(override, tiers["12-24"])
    if qty < 25: return tiers["12-24"]
    elif 25 <= qty < 50: return tiers["25-49"]
    elif 50 <= qty < 100: return tiers["50-99"]
    elif 100 <= qty < 250: return tiers["100-249"]
    elif 250 <= qty < 500: return tiers["250-499"]
    elif 500 <= qty < 1000: return tiers["500-999"]
    else: return tiers["1000+"]

# --- 2. S&S API (Identical) ---
@st.cache_data(show_spinner=False)
def get_ss_catalog(sku):
    sku = str(sku).strip()
    if not sku or len(sku) < 2: return {}
    try:
        user, key = st.secrets["SS_USER"], st.secrets["SS_KEY"]
        res = requests.get("https://api.ssactivewear.com/v2/products/", auth=HTTPBasicAuth(user, key), params={"style": sku})
        if res.status_code == 200:
            cat = {}
            for item in res.json():
                clr = item.get('colorName', 'Default')
                if clr not in cat: cat[clr] = {'img': item.get('colorFrontImage') or item.get('styleImage') or '', 'sizes': {}}
                sz = item.get('sizeName', 'OS')
                if sz not in cat[clr]['sizes']: cat[clr]['sizes'][sz] = {'price': 0.0, 'qty': 0, 'wh': {}}
                p_list = [float(p) for p in [item.get('customerPrice'), item.get('salePrice')] if p]
                if p_list:
                    best = min(p_list)
                    if cat[clr]['sizes'][sz]['price'] == 0.0 or best < cat[clr]['sizes'][sz]['price']: cat[clr]['sizes'][sz]['price'] = best
                cat[clr]['sizes'][sz]['qty'] += int(item.get('qty', 0))
                for w in item.get('warehouses', []):
                    w_abbr, w_q = w.get('warehouseAbbr', 'Loc'), int(w.get('qty', 0))
                    if w_q > 0: cat[clr]['sizes'][sz]['wh'][w_abbr] = cat[clr]['sizes'][sz]['wh'].get(w_abbr, 0) + w_q
            return cat
    except: pass
    return {}

# --- 3. STATE MANAGEMENT (Identical) ---
if "order_list" not in st.session_state:
    st.session_state.order_list = [str(uuid.uuid4())]
if "scroll_to" not in st.session_state:
    st.session_state.scroll_to = None

def handle_dup(src_id):
    new_id = str(uuid.uuid4())
    protected_prefixes = ["dup_b_", "del_b_", "add_b_"]
    for k in list(st.session_state.keys()):
        if f"_{src_id}" in k and not any(k.startswith(pre) for pre in protected_prefixes):
            st.session_state[k.replace(f"_{src_id}", f"_{new_id}")] = st.session_state[k]
    idx = st.session_state.order_list.index(src_id)
    st.session_state.order_list.insert(idx + 1, new_id)
    st.session_state.scroll_to = new_id

def handle_del(target_id):
    st.session_state.order_list.remove(target_id)
    for k in list(st.session_state.keys()):
        if f"_{target_id}" in k: del st.session_state[k]

# --- 4. THE APP ---
st.set_page_config(page_title="Apparel Quote Tool", layout="wide")

# Forced centering and max-width logic
st.markdown(
    """
    <style>
    /* Centers the main container and forces margins */
    .block-container {
        max-width: 900px !important;
        padding-top: 2rem;
        padding-bottom: 5rem;
        margin-left: auto !important;
        margin-right: auto !important;
        display: block !important;
    }
    
    /* Removes extra padding that sometimes offsets the center */
    section.main > div {
        display: flex;
        justify-content: center;
    }
    </style>
    """,
    unsafe_allow_html=True
)

if st.session_state.scroll_to:
    components.html(f"<script>window.parent.document.getElementById('{st.session_state.scroll_to}').scrollIntoView({{behavior: 'smooth'}});</script>", height=0)
    st.session_state.scroll_to = None

st.title("Custom Quote Portal")

st.subheader("1. Quote Parameters")
c1, c2 = st.columns([1, 1])
with c1: ink_colors = st.number_input("Total Ink Colors", min_value=1, value=1)
with c2: tier_override = st.selectbox("Tier Override", ["Auto-Calculate", "12-24", "25-49", "50-99", "100-249", "250-499", "500-999", "1000+"])

st.divider()

# CALCULATION PRE-PASS
global_qty = 0
for uid in st.session_state.order_list:
    for k, v in st.session_state.items():
        if k.startswith(f"qty_{uid}_") and isinstance(v, (int, float)):
            global_qty += v

current_tier = get_tier_data(global_qty, override=tier_override)
grand_subtotal = 0

st.subheader("2. Order Builder")

for i, uid in enumerate(st.session_state.order_list):
    st.markdown(f'<div id="{uid}"></div>', unsafe_allow_html=True)
    head_col, dup_col, del_col = st.columns([10, 0.6, 0.6])
    with dup_col: st.button("⧉", key=f"dup_b_{uid}", type="tertiary", on_click=handle_dup, args=(uid,))
    with del_col: st.button("✕", key=f"del_b_{uid}", type="tertiary", disabled=(len(st.session_state.order_list)<=1), on_click=handle_del, args=(uid,))
    
    sku_val = st.session_state.get(f"sku_{uid}", "")
    clr_val = st.session_state.get(f"clr_{uid}", "")
    with head_col:
        st.write(f"### Garment {i+1}: {sku_val} {clr_val}")

    with st.expander("Details", expanded=True):
        col_img, col_info = st.columns([1, 3])
        with col_info:
            sku = st.text_input("Style ID", key=f"sku_{uid}")
            cat = get_ss_catalog(sku)
            if cat:
                sel_clr = st.selectbox("Color", sorted(cat.keys()), key=f"clr_{uid}")
                prof = cat[sel_clr]
            else:
                prof = {'img': '', 'sizes': {}}
        with col_img:
            if prof['img']:
                url = prof['img'] if prof['img'].startswith("http") else f"https://www.ssactivewear.com/{prof['img']}"
                st.image(url, use_container_width=True)

        if prof['sizes']:
            sz_list = list(prof['sizes'].keys())
            sz_cols = st.columns(len(sz_list))
            f_qty, f_cost_total = 0, 0
            for idx, s in enumerate(sz_list):
                with sz_cols[idx]:
                    q = st.number_input(s, min_value=0, key=f"qty_{uid}_{s}")
                    api_price = float(prof['sizes'][s]['price'])
                    c_key = f"cost_{uid}_{s}_{sel_clr}"
                    if c_key not in st.session_state: st.session_state[c_key] = api_price
                    whl = st.number_input("Whl", format="%.2f", key=c_key, label_visibility="collapsed")
                    if prof['sizes'][s]['qty'] > 0:
                        with st.popover(f"📦{prof['sizes'][s]['qty']}"):
                            for w, wq in prof['sizes'][s]['wh'].items(): st.write(f"**{w}:** {wq}")
                    else: st.error("Out")
                    fee = ink_colors * (current_tier["p_chg"] + (current_tier["setup"] / current_tier["div"]))
                    f_qty += q
                    f_cost_total += (q * ((whl * current_tier["markup"]) + fee))

            if f_qty > 0:
                suggested_avg = f_cost_total / f_qty
                st.write("---")
                calc_l, calc_r = st.columns([2, 1])
                with calc_r:
                    final_p = st.number_input("Unit Price", format="%.2f", value=suggested_avg, key=f"final_{uid}_{global_qty}")
                    total = f_qty * final_p
                    st.write(f"### Folder Total: **${total:,.2f}**")
                    grand_subtotal += total
    st.divider()

if st.button("➕ Add Garment", type="primary"):
    st.session_state.order_list.append(str(uuid.uuid4()))
    st.rerun()

st.write("---")
st.subheader("3. Quote Summary")
if global_qty > 0:
    res_l, res_r = st.columns(2)
    with res_l:
        st.metric("Total Items", f"{global_qty} units")
        st.metric("Pricing Bracket", current_tier["lbl"])
    with res_r:
        st.metric("Subtotal", f"${grand_subtotal:,.2f}")
        tax_exempt = st.toggle("Tax Exempt", key="tax_toggle")
        tax = 0.00 if tax_exempt else (grand_subtotal * 0.062)
        st.metric("Sales Tax (6.2%)", f"${tax:,.2f}")
        st.divider()
        st.metric("GRAND TOTAL", f"${grand_subtotal + tax:,.2f}")
else:
    st.info("Add some quantities to see the quote summary.")