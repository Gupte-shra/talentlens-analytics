"""
TalentLens — ETL: build the analytics warehouse
================================================
Reads the raw CSVs, cleans/enriches them with pandas, computes the metric
tables the dashboard needs, and loads everything into a local SQLite
"warehouse" (warehouse.db).

Pipeline:  raw CSV  ->  clean + enrich  ->  metric tables  ->  SQLite

Run (after generating data):  python etl/build_warehouse.py
"""

from __future__ import annotations

import os
import sqlite3

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
DB_PATH = os.path.join(ROOT, "warehouse.db")

TENURE_BANDS = [(0, 12, "0-12 mo"), (12, 24, "12-24 mo"),
                (24, 48, "24-48 mo"), (48, 999, "48+ mo")]


# ----------------------------------------------------------------------------
# Load + clean
# ----------------------------------------------------------------------------
def load_clean() -> tuple[pd.DataFrame, pd.DataFrame]:
    emp = pd.read_csv(os.path.join(DATA, "employees.csv"),
                      parse_dates=["hire_date", "attrition_date"])
    app = pd.read_csv(os.path.join(DATA, "applications.csv"),
                      parse_dates=["applied_date", "screen_date", "interview_date",
                                   "offer_date", "hired_date"])

    # --- basic data-quality guards (the kind you'd narrate in an interview) ---
    emp = emp.drop_duplicates(subset="employee_id")
    app = app.drop_duplicates(subset="application_id")
    emp["engagement_score"] = emp["engagement_score"].clip(1, 10)
    emp["performance_rating"] = emp["performance_rating"].clip(1, 5)

    # tenure band (enables lifecycle / 30-60-90-style cohort analysis)
    def band(m):
        for lo, hi, label in TENURE_BANDS:
            if lo <= m < hi:
                return label
        return "48+ mo"
    emp["tenure_band"] = emp["tenure_months"].apply(band)

    return emp, app


# ----------------------------------------------------------------------------
# Metric tables
# ----------------------------------------------------------------------------
def kpi_summary(emp: pd.DataFrame, app: pd.DataFrame) -> pd.DataFrame:
    offers = app[app.offer_extended == 1]
    kpis = {
        "headcount_active": int((emp.is_attrited == 0).sum()),
        "attrition_rate": round(emp.is_attrited.mean(), 4),
        "avg_engagement": round(emp.engagement_score.mean(), 2),
        "total_applications": int(len(app)),
        "total_hires": int(app.hired.sum()),
        "overall_hire_rate": round(app.hired.mean(), 4),
        "avg_time_to_fill": round(app.time_to_fill_days.dropna().mean(), 1),
        "offer_acceptance_rate": round(offers.offer_accepted.mean(), 4),
        "open_reqs": int(app.req_id.nunique()),
    }
    return pd.DataFrame([{"metric": k, "value": v} for k, v in kpis.items()])


def funnel_by_dept(app: pd.DataFrame) -> pd.DataFrame:
    g = app.groupby("department").agg(
        applied=("application_id", "count"),
        screened=("reached_screen", "sum"),
        interviewed=("reached_interview", "sum"),
        offered=("reached_offer", "sum"),
        hired=("hired", "sum"),
        avg_time_to_fill=("time_to_fill_days", "mean"),
    ).reset_index()
    g["applied_to_screen"] = (g.screened / g.applied).round(3)
    g["screen_to_interview"] = (g.interviewed / g.screened).round(3)
    g["interview_to_offer"] = (g.offered / g.interviewed).round(3)
    g["offer_to_hire"] = (g.hired / g.offered).round(3)
    g["avg_time_to_fill"] = g.avg_time_to_fill.round(1)
    return g


def funnel_overall(app: pd.DataFrame) -> pd.DataFrame:
    stages = {
        "Applied": len(app),
        "Screen": int(app.reached_screen.sum()),
        "Interview": int(app.reached_interview.sum()),
        "Offer": int(app.reached_offer.sum()),
        "Hired": int(app.hired.sum()),
    }
    df = pd.DataFrame({"stage": list(stages), "count": list(stages.values())})
    df["pct_of_applied"] = (df["count"] / stages["Applied"]).round(3)
    df["step_conversion"] = (df["count"] / df["count"].shift(1)).round(3)
    return df


def source_performance(app: pd.DataFrame) -> pd.DataFrame:
    g = app.groupby("source").agg(
        applications=("application_id", "count"),
        hires=("hired", "sum"),
        offers=("offer_extended", "sum"),
        offers_accepted=("offer_accepted", "sum"),
        avg_time_to_fill=("time_to_fill_days", "mean"),
    ).reset_index()
    g["hire_rate"] = (g.hires / g.applications).round(3)
    g["offer_accept_rate"] = (g.offers_accepted / g.offers.replace(0, np.nan)).round(3)
    g["avg_time_to_fill"] = g.avg_time_to_fill.round(1)
    return g.sort_values("hire_rate", ascending=False)


def attrition_by_dept(emp: pd.DataFrame) -> pd.DataFrame:
    g = emp.groupby("department").agg(
        headcount=("employee_id", "count"),
        attrition_rate=("is_attrited", "mean"),
        avg_engagement=("engagement_score", "mean"),
    ).reset_index()
    g["attrition_rate"] = g.attrition_rate.round(3)
    g["avg_engagement"] = g.avg_engagement.round(2)
    return g.sort_values("attrition_rate", ascending=False)


def attrition_by_tenure(emp: pd.DataFrame) -> pd.DataFrame:
    order = [b[2] for b in TENURE_BANDS]
    g = emp.groupby("tenure_band").agg(
        headcount=("employee_id", "count"),
        attrition_rate=("is_attrited", "mean"),
    ).reset_index()
    g["attrition_rate"] = g.attrition_rate.round(3)
    g["tenure_band"] = pd.Categorical(g.tenure_band, categories=order, ordered=True)
    return g.sort_values("tenure_band")


def engagement_vs_attrition(emp: pd.DataFrame) -> pd.DataFrame:
    # engagement bucket -> attrition rate (shows the driver clearly)
    emp = emp.copy()
    emp["eng_bucket"] = pd.cut(emp.engagement_score, bins=[0, 4, 5.5, 7, 8.5, 10],
                               labels=["<4", "4-5.5", "5.5-7", "7-8.5", "8.5-10"])
    g = emp.groupby("eng_bucket", observed=True).agg(
        employees=("employee_id", "count"),
        attrition_rate=("is_attrited", "mean"),
    ).reset_index()
    g["attrition_rate"] = g.attrition_rate.round(3)
    return g


def diversity_funnel(app: pd.DataFrame) -> pd.DataFrame:
    """Conversion through the funnel by gender group — surfaces the
    interview->offer drop-off baked into the data."""
    def rates(df):
        applied = len(df)
        return pd.Series({
            "applied": applied,
            "interview_rate": round(df.reached_interview.mean(), 3),
            "interview_to_offer": round(
                df.reached_offer.sum() / max(df.reached_interview.sum(), 1), 3),
            "hire_rate": round(df.hired.mean(), 3),
        })
    g = app.groupby("gender").apply(rates, include_groups=False).reset_index()
    return g


def recruiter_load(app: pd.DataFrame) -> pd.DataFrame:
    g = app.groupby("recruiter").agg(
        applications=("application_id", "count"),
        hires=("hired", "sum"),
        avg_time_to_fill=("time_to_fill_days", "mean"),
    ).reset_index()
    g["hires_per_100_apps"] = (g.hires / g.applications * 100).round(1)
    g["avg_time_to_fill"] = g.avg_time_to_fill.round(1)
    return g.sort_values("hires", ascending=False)


# ----------------------------------------------------------------------------
# Load to SQLite
# ----------------------------------------------------------------------------
def build() -> None:
    emp, app = load_clean()

    tables = {
        "employees": emp,
        "applications": app,
        "kpi_summary": kpi_summary(emp, app),
        "funnel_overall": funnel_overall(app),
        "funnel_by_dept": funnel_by_dept(app),
        "source_performance": source_performance(app),
        "attrition_by_dept": attrition_by_dept(emp),
        "attrition_by_tenure": attrition_by_tenure(emp),
        "engagement_vs_attrition": engagement_vs_attrition(emp),
        "diversity_funnel": diversity_funnel(app),
        "recruiter_load": recruiter_load(app),
    }

    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    con = sqlite3.connect(DB_PATH)
    for name, df in tables.items():
        df.to_sql(name, con, index=False, if_exists="replace")
    con.commit()
    con.close()

    print("TalentLens warehouse built ->", DB_PATH)
    for name, df in tables.items():
        print(f"  {name:<24} {len(df):>5} rows x {df.shape[1]} cols")


if __name__ == "__main__":
    build()
