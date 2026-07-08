"""
TalentLens — People & Recruiting Analytics Dashboard (Streamlit)
================================================================
A multi-tab dashboard over the SQLite warehouse:
  Overview · Recruiting Funnel · Retention & Engagement · Diversity & Inclusion · Ask Your Data (AI)

Run:  streamlit run app/dashboard.py
"""

from __future__ import annotations

import os
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "warehouse.db")

st.set_page_config(page_title="TalentLens · People & Recruiting Analytics",
                   page_icon="🔭", layout="wide")

BRAND = "#1798c1"  # calm teal-blue


@st.cache_data
def q(sql: str) -> pd.DataFrame:
    con = sqlite3.connect(DB_PATH)
    try:
        return pd.read_sql(sql, con)
    finally:
        con.close()


def kpi_dict() -> dict:
    df = q("SELECT metric, value FROM kpi_summary")
    return dict(zip(df.metric, df.value))


# ----------------------------------------------------------------------------
# Header
# ----------------------------------------------------------------------------
@st.cache_resource
def _ensure_warehouse():
    """Build the SQLite warehouse on first load if it's missing.
    On Streamlit Cloud only `streamlit run` executes (not run.sh), and
    warehouse.db is git-ignored — so generate the data + run the ETL here."""
    if os.path.exists(DB_PATH):
        return
    import subprocess
    import sys
    data_csv = os.path.join(ROOT, "data", "employees.csv")
    if not os.path.exists(data_csv):
        subprocess.run([sys.executable, os.path.join(ROOT, "data", "generate_data.py")], check=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "etl", "build_warehouse.py")], check=True)


with st.spinner("Preparing the analytics warehouse…"):
    try:
        _ensure_warehouse()
    except Exception as e:
        st.error(f"Could not build the warehouse automatically: {e}")
        st.stop()

st.title("🔭 TalentLens")
st.caption("People & Recruiting Analytics — a demo built on fully synthetic data. "
           "SQL + Python ETL + Streamlit + an AI 'Ask Your Data' assistant.")

tab_overview, tab_funnel, tab_retention, tab_dei, tab_ai = st.tabs(
    ["Overview", "Recruiting Funnel", "Retention & Engagement",
     "Diversity & Inclusion", "Ask Your Data (AI)"]
)

# ----------------------------------------------------------------------------
# Overview
# ----------------------------------------------------------------------------
with tab_overview:
    k = kpi_dict()
    st.subheader("Headline KPIs")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Active Headcount", f"{int(k['headcount_active']):,}")
    c2.metric("Attrition Rate", f"{k['attrition_rate']*100:.1f}%")
    c3.metric("Avg Engagement", f"{k['avg_engagement']:.1f} / 10")
    c4.metric("Open Reqs", f"{int(k['open_reqs']):,}")
    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Applications", f"{int(k['total_applications']):,}")
    c6.metric("Hires", f"{int(k['total_hires']):,}")
    c7.metric("Avg Time-to-Fill", f"{k['avg_time_to_fill']:.0f} days")
    c8.metric("Offer Acceptance", f"{k['offer_acceptance_rate']*100:.0f}%")

    st.divider()
    left, right = st.columns(2)
    with left:
        st.markdown("**Attrition rate by department**")
        d = q("SELECT department, attrition_rate FROM attrition_by_dept ORDER BY attrition_rate DESC")
        fig = px.bar(d, x="attrition_rate", y="department", orientation="h",
                     color="attrition_rate", color_continuous_scale="RdYlGn_r")
        fig.update_layout(showlegend=False, coloraxis_showscale=False,
                          xaxis_tickformat=".0%", height=340, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.markdown("**Hire rate by source**")
        d = q("SELECT source, hire_rate FROM source_performance ORDER BY hire_rate DESC")
        fig = px.bar(d, x="hire_rate", y="source", orientation="h", color_discrete_sequence=[BRAND])
        fig.update_layout(xaxis_tickformat=".0%", height=340, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)

    st.info("**Read of the data:** Referrals produce ~3x the hire rate of other "
            "channels; Sales carries the highest attrition and lowest engagement; "
            "engagement is the strongest attrition signal (see Retention tab).")

# ----------------------------------------------------------------------------
# Recruiting Funnel
# ----------------------------------------------------------------------------
with tab_funnel:
    st.subheader("Recruiting funnel — where do candidates drop off?")
    f = q("SELECT stage, count, step_conversion FROM funnel_overall")
    fig = px.funnel(f, x="count", y="stage", color_discrete_sequence=[BRAND])
    fig.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)

    # find bottleneck (lowest step conversion, excluding the Applied row)
    step = f.dropna(subset=["step_conversion"])
    if not step.empty:
        bn = step.loc[step.step_conversion.idxmin()]
        st.warning(f"**Bottleneck:** the **{bn['stage']}** step has the lowest "
                   f"conversion ({bn['step_conversion']*100:.0f}%). That's where a "
                   f"process fix would move the most volume.")

    st.divider()
    st.markdown("**Source performance**")
    sp = q("SELECT source, applications, hires, hire_rate, offer_accept_rate, avg_time_to_fill "
           "FROM source_performance ORDER BY hire_rate DESC")
    st.dataframe(sp.style.format({"hire_rate": "{:.1%}", "offer_accept_rate": "{:.1%}",
                                  "avg_time_to_fill": "{:.0f}"}), use_container_width=True)

    st.markdown("**Time-to-fill by department**")
    ttf = q("SELECT department, avg_time_to_fill FROM funnel_by_dept ORDER BY avg_time_to_fill DESC")
    fig = px.bar(ttf, x="department", y="avg_time_to_fill", color_discrete_sequence=[BRAND])
    fig.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="days")
    st.plotly_chart(fig, use_container_width=True)

# ----------------------------------------------------------------------------
# Retention & Engagement
# ----------------------------------------------------------------------------
with tab_retention:
    st.subheader("Retention & engagement")
    left, right = st.columns(2)
    with left:
        st.markdown("**Engagement is the strongest attrition driver**")
        e = q("SELECT eng_bucket, employees, attrition_rate FROM engagement_vs_attrition ORDER BY eng_bucket")
        fig = px.bar(e, x="eng_bucket", y="attrition_rate", color_discrete_sequence=["#e4572e"])
        fig.update_layout(yaxis_tickformat=".0%", height=340,
                          xaxis_title="engagement score", margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.markdown("**Attrition by tenure band (first-year risk)**")
        t = q("SELECT tenure_band, attrition_rate FROM attrition_by_tenure")
        fig = px.bar(t, x="tenure_band", y="attrition_rate", color_discrete_sequence=[BRAND])
        fig.update_layout(yaxis_tickformat=".0%", height=340, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)

    st.divider()
    st.markdown("**Department: attrition vs. engagement**")
    d = q("SELECT department, headcount, attrition_rate, avg_engagement FROM attrition_by_dept")
    fig = px.scatter(d, x="avg_engagement", y="attrition_rate", size="headcount",
                     text="department", color="attrition_rate",
                     color_continuous_scale="RdYlGn_r")
    fig.update_traces(textposition="top center")
    fig.update_layout(yaxis_tickformat=".0%", height=420, coloraxis_showscale=False,
                      margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)
    st.info("Clear inverse relationship: departments with lower engagement (Sales, "
            "Customer Success) carry higher attrition — engagement is a leading indicator.")

# ----------------------------------------------------------------------------
# Diversity & Inclusion
# ----------------------------------------------------------------------------
with tab_dei:
    st.subheader("Diversity & inclusion — funnel equity")
    df = q("SELECT gender, applied, interview_rate, interview_to_offer, hire_rate FROM diversity_funnel")
    fig = px.bar(df, x="gender", y=["interview_rate", "interview_to_offer", "hire_rate"],
                 barmode="group",
                 color_discrete_sequence=[BRAND, "#e4572e", "#3f8f5b"])
    fig.update_layout(yaxis_tickformat=".0%", height=380, legend_title="", margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, use_container_width=True)
    st.warning("**Action item:** interview *rates* are essentially equal across groups, "
               "but the **interview→offer** conversion is materially lower for women. "
               "Equal top-of-funnel access, unequal offer-stage outcomes — worth an "
               "interviewer-calibration / structured-scorecard review.")
    st.dataframe(df.style.format({"interview_rate": "{:.1%}", "interview_to_offer": "{:.1%}",
                                  "hire_rate": "{:.1%}"}), use_container_width=True)

# ----------------------------------------------------------------------------
# Ask Your Data (AI)
# ----------------------------------------------------------------------------
with tab_ai:
    st.subheader("Ask Your Data 🤖")
    st.caption("Type a question in plain English. It's translated to SQL (via Claude), "
               "run against the warehouse, and charted. Falls back to curated examples "
               "if no API key is set — so it always demos.")
    try:
        from ai.ask_your_data import render_ai_tab
    except Exception:
        import sys
        sys.path.append(ROOT)
        from ai.ask_your_data import render_ai_tab
    render_ai_tab(st, q)
