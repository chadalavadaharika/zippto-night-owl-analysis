import streamlit as st
import pandas as pd
from pathlib import Path
st.set_page_config(page_title="Zippto Night Owl",layout="wide")
@st.cache_data
def load():
    return pd.read_csv(Path(__file__).with_name("dashboard_cube.csv.gz"),dtype={"hour":str})
cube=load()
st.title("Zippto Night Owl")
st.caption("Delivered orders since 28 September 2026 | IST | INR")
dims=["city","band","hour","week","experiment_group"]
labels=["City","Time band","Hour (IST)","Week","Experiment group"]
sel={}
for d,label in zip(dims,labels):
    vals=sorted(v for v in cube[d].unique() if v!="All")
    if d=="hour": vals=sorted(vals,key=int)
    sel[d]=st.sidebar.selectbox(label,["All"]+vals)
def select(s):
    m=pd.Series(True,index=cube.index)
    for k,v in s.items(): m &= cube[k].eq(v)
    return cube.loc[m].copy()
def metrics(f):
    f["aov"]=f.gmv/f.orders
    f["margin_per_order"]=f.margin/f.orders
    f["repeat_pct"]=100*f.repeat_customers/f.customers
    f["ontime_pct"]=100*f.ontime/f.orders
    return f
f=select(sel)
if f.empty:
    st.info("No orders match these filters.")
    st.stop()
r=metrics(f).iloc[0]
for cols,items in [(st.columns(4),[("Orders",f"{r.orders:,.0f}"),("GMV",f"INR {r.gmv:,.0f}"),("Net GMV",f"INR {r.net_gmv:,.0f}"),("AOV",f"INR {r.aov:,.2f}")]),(st.columns(3),[("Margin / order",f"INR {r.margin_per_order:,.2f}"),("Repeat",f"{r.repeat_pct:.1f}%"),("On time",f"{r.ontime_pct:.1f}%")])]:
    for col,(label,value) in zip(cols,items): col.metric(label,value)
st.caption("Repeat means 2+ orders within the selected filters. Fixed costs include idle store-nights.")
label=st.selectbox("Drill down by",labels)
dim=dims[labels.index(label)]
parts=[]
for v in cube[dim].unique():
    if v=="All": continue
    s=sel.copy(); s[dim]=v
    parts.append(select(s))
detail=pd.concat(parts,ignore_index=True)
if not detail.empty:
    detail=metrics(detail)
    st.bar_chart(detail.set_index(dim)["margin_per_order"])
    st.dataframe(detail[[dim,"orders","net_gmv","aov","margin_per_order","repeat_pct","ontime_pct"]],hide_index=True)
