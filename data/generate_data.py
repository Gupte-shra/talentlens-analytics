"""
TalentLens — Synthetic Data Generator
=====================================
Creates two realistic, fully synthetic datasets for the People & Recruiting
analytics demo:

  1) employees.csv     — active + former employees (workforce / retention)
  2) applications.csv  — recruiting funnel (applied -> hired/rejected)

Everything is seeded, so the data is 100% reproducible. No real people.

Design note: the generator intentionally bakes in *signal* so the dashboards
surface real, defensible insights, e.g.
  - Referral hires convert better and are cheaper/faster
  - Sales has higher attrition; early-tenure (<12mo) attrition is elevated
  - Low engagement is the strongest attrition driver
  - A diversity drop-off appears at the interview->offer stage (actionable)

Run:  python data/generate_data.py
"""

from __future__ import annotations

import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

SEED = 42
rng = np.random.default_rng(SEED)

HERE = os.path.dirname(os.path.abspath(__file__))
TODAY = date(2026, 7, 5)  # fixed "as of" date for reproducibility

# ----------------------------------------------------------------------------
# Reference dimensions
# ----------------------------------------------------------------------------
DEPARTMENTS = [
    "Engineering", "Sales", "Marketing", "Customer Success",
    "Product", "Data & Analytics", "G&A",
]
# Relative size of each department (used to weight headcount + hiring volume)
DEPT_WEIGHTS = np.array([0.28, 0.22, 0.10, 0.15, 0.09, 0.08, 0.08])

LEVELS = ["Entry", "Associate", "Senior", "Lead", "Manager", "Director"]
LEVEL_WEIGHTS = np.array([0.22, 0.30, 0.25, 0.10, 0.09, 0.04])

LOCATIONS = [
    "San Francisco", "Chicago", "Atlanta", "New York",
    "Seattle", "Austin", "Remote - US",
]

GENDERS = ["Woman", "Man", "Non-binary"]
GENDER_WEIGHTS = np.array([0.44, 0.53, 0.03])

ETHNICITIES = [
    "Asian", "White", "Hispanic/Latino", "Black/African American",
    "Two or More", "Prefer not to say",
]
ETHNICITY_WEIGHTS = np.array([0.27, 0.42, 0.13, 0.09, 0.05, 0.04])

SOURCES = ["Referral", "LinkedIn", "Company Careers", "Agency", "University"]
SOURCE_WEIGHTS = np.array([0.24, 0.34, 0.18, 0.12, 0.12])

# Base attrition propensity by department (Sales/CS churn more)
DEPT_ATTRITION_BASE = {
    "Engineering": 0.10, "Sales": 0.22, "Marketing": 0.14,
    "Customer Success": 0.18, "Product": 0.11,
    "Data & Analytics": 0.12, "G&A": 0.13,
}

N_EMPLOYEES = 2000
N_APPLICATIONS = 3200


# ----------------------------------------------------------------------------
# 1) EMPLOYEES  (workforce / retention / engagement)
# ----------------------------------------------------------------------------
def make_employees() -> pd.DataFrame:
    n = N_EMPLOYEES
    dept = rng.choice(DEPARTMENTS, size=n, p=DEPT_WEIGHTS)
    level = rng.choice(LEVELS, size=n, p=LEVEL_WEIGHTS)
    location = rng.choice(LOCATIONS, size=n)
    gender = rng.choice(GENDERS, size=n, p=GENDER_WEIGHTS)
    ethnicity = rng.choice(ETHNICITIES, size=n, p=ETHNICITY_WEIGHTS)

    # Tenure (months): mixture of newer and tenured staff
    tenure_months = np.clip(
        rng.gamma(shape=2.2, scale=14, size=n), 1, 160
    ).round().astype(int)
    hire_date = [TODAY - timedelta(days=int(m * 30.4)) for m in tenure_months]

    # Salary band 1..6 loosely tied to level
    level_idx = np.array([LEVELS.index(l) for l in level])
    salary_band = np.clip(level_idx + 1 + rng.integers(-1, 2, size=n), 1, 6)

    # Engagement score (1-10): dept/level baseline + noise; lower for some depts
    dept_eng_offset = {
        "Engineering": 0.3, "Sales": -0.6, "Marketing": 0.1,
        "Customer Success": -0.3, "Product": 0.4,
        "Data & Analytics": 0.2, "G&A": 0.0,
    }
    base_eng = 7.3 + np.array([dept_eng_offset[d] for d in dept])
    engagement = np.clip(base_eng + rng.normal(0, 1.1, size=n), 1, 10).round(1)

    # Performance rating 1-5
    performance = np.clip(
        rng.normal(3.4, 0.8, size=n) + (engagement - 7.3) * 0.15, 1, 5
    ).round().astype(int)

    # ---- Attrition model: engagement is the strongest driver ----
    dept_base = np.array([DEPT_ATTRITION_BASE[d] for d in dept])
    early_tenure_bump = np.where(tenure_months < 12, 0.10, 0.0)
    low_eng_effect = (7.3 - engagement) * 0.035          # low engagement -> higher risk
    low_perf_effect = (3.4 - performance) * 0.03
    attrition_prob = np.clip(
        dept_base + early_tenure_bump + low_eng_effect + low_perf_effect,
        0.02, 0.75,
    )
    is_attrited = rng.random(n) < attrition_prob

    # Attrition date: somewhere within the person's tenure window
    attrition_date = []
    for i in range(n):
        if is_attrited[i]:
            days_since_hire = int(tenure_months[i] * 30.4)
            if days_since_hire <= 30:
                attrition_date.append(TODAY - timedelta(days=int(rng.integers(1, 15))))
            else:
                off = int(rng.integers(30, max(31, days_since_hire)))
                attrition_date.append(hire_date[i] + timedelta(days=off))
        else:
            attrition_date.append(pd.NaT)

    df = pd.DataFrame({
        "employee_id": [f"E{100000 + i}" for i in range(n)],
        "department": dept,
        "job_level": level,
        "location": location,
        "gender": gender,
        "ethnicity": ethnicity,
        "hire_date": pd.to_datetime(hire_date),
        "tenure_months": tenure_months,
        "salary_band": salary_band,
        "engagement_score": engagement,
        "performance_rating": performance,
        "is_attrited": is_attrited.astype(int),
        "attrition_date": pd.to_datetime(attrition_date),
    })
    return df


# ----------------------------------------------------------------------------
# 2) APPLICATIONS  (recruiting funnel)
# ----------------------------------------------------------------------------
STAGES = ["Applied", "Screen", "Interview", "Offer", "Hired"]

# Baseline stage-to-stage pass-through rates (funnel conversion)
BASE_PASS = {
    "Applied->Screen": 0.45,
    "Screen->Interview": 0.50,
    "Interview->Offer": 0.35,
    "Offer->Hired": 0.82,   # offer acceptance
}

# Source quality multipliers (referrals are better; agency/university weaker at top)
SOURCE_MULT = {
    "Referral":         {"Applied->Screen": 1.45, "Screen->Interview": 1.25, "Interview->Offer": 1.20, "Offer->Hired": 1.10},
    "LinkedIn":         {"Applied->Screen": 1.05, "Screen->Interview": 1.05, "Interview->Offer": 1.00, "Offer->Hired": 1.00},
    "Company Careers":  {"Applied->Screen": 0.95, "Screen->Interview": 1.00, "Interview->Offer": 1.00, "Offer->Hired": 1.02},
    "Agency":           {"Applied->Screen": 1.15, "Screen->Interview": 1.10, "Interview->Offer": 0.95, "Offer->Hired": 0.90},
    "University":       {"Applied->Screen": 0.80, "Screen->Interview": 0.90, "Interview->Offer": 0.95, "Offer->Hired": 1.05},
}

RECRUITERS = [f"R{i:02d}" for i in range(1, 13)]


def _passes(rate: float) -> bool:
    return rng.random() < min(max(rate, 0.01), 0.98)


def make_applications() -> pd.DataFrame:
    n = N_APPLICATIONS
    rows = []
    for i in range(n):
        dept = rng.choice(DEPARTMENTS, p=DEPT_WEIGHTS)
        source = rng.choice(SOURCES, p=SOURCE_WEIGHTS)
        gender = rng.choice(GENDERS, p=GENDER_WEIGHTS)
        ethnicity = rng.choice(ETHNICITIES, p=ETHNICITY_WEIGHTS)
        location = rng.choice(LOCATIONS)
        recruiter = rng.choice(RECRUITERS)
        req_id = f"JR{2026000 + int(rng.integers(1, 260))}"

        applied_date = TODAY - timedelta(days=int(rng.integers(5, 220)))

        # ---- Walk the funnel ----
        mult = SOURCE_MULT[source]
        reached = {"Applied": True, "Screen": False, "Interview": False,
                   "Offer": False, "Hired": False}

        # Baked-in D&I signal: a modest, *unwarranted* drop at Interview->Offer
        # for under-represented groups -> creates an actionable diversity insight.
        dei_penalty = 1.0
        if gender in ("Woman", "Non-binary") or ethnicity in (
            "Black/African American", "Hispanic/Latino"
        ):
            dei_penalty = 0.82  # only applied at the Interview->Offer gate below

        stage_dates = {"applied_date": applied_date}
        cur = applied_date
        final_stage = "Applied"

        if _passes(BASE_PASS["Applied->Screen"] * mult["Applied->Screen"]):
            reached["Screen"] = True
            cur = cur + timedelta(days=int(rng.integers(2, 10)))
            stage_dates["screen_date"] = cur
            final_stage = "Screen"

            if _passes(BASE_PASS["Screen->Interview"] * mult["Screen->Interview"]):
                reached["Interview"] = True
                cur = cur + timedelta(days=int(rng.integers(3, 14)))
                stage_dates["interview_date"] = cur
                final_stage = "Interview"

                if _passes(BASE_PASS["Interview->Offer"] * mult["Interview->Offer"] * dei_penalty):
                    reached["Offer"] = True
                    cur = cur + timedelta(days=int(rng.integers(2, 12)))
                    stage_dates["offer_date"] = cur
                    final_stage = "Offer"

                    if _passes(BASE_PASS["Offer->Hired"] * mult["Offer->Hired"]):
                        reached["Hired"] = True
                        cur = cur + timedelta(days=int(rng.integers(1, 10)))
                        stage_dates["hired_date"] = cur
                        final_stage = "Hired"

        offer_extended = int(reached["Offer"])
        offer_accepted = int(reached["Hired"])
        # Rejected = did not get hired and didn't stall at the very top by chance
        status = "Hired" if reached["Hired"] else "In Process" \
            if final_stage in ("Offer",) and rng.random() < 0.15 else "Rejected"
        if reached["Hired"]:
            status = "Hired"

        time_to_fill = None
        if reached["Hired"]:
            time_to_fill = (stage_dates["hired_date"] - applied_date).days

        rows.append({
            "application_id": f"A{500000 + i}",
            "req_id": req_id,
            "department": dept,
            "source": source,
            "recruiter": recruiter,
            "location": location,
            "gender": gender,
            "ethnicity": ethnicity,
            "applied_date": stage_dates.get("applied_date"),
            "screen_date": stage_dates.get("screen_date"),
            "interview_date": stage_dates.get("interview_date"),
            "offer_date": stage_dates.get("offer_date"),
            "hired_date": stage_dates.get("hired_date"),
            "furthest_stage": final_stage,
            "reached_screen": int(reached["Screen"]),
            "reached_interview": int(reached["Interview"]),
            "reached_offer": int(reached["Offer"]),
            "hired": int(reached["Hired"]),
            "offer_extended": offer_extended,
            "offer_accepted": offer_accepted,
            "status": status,
            "time_to_fill_days": time_to_fill,
        })

    df = pd.DataFrame(rows)
    for c in ["applied_date", "screen_date", "interview_date", "offer_date", "hired_date"]:
        df[c] = pd.to_datetime(df[c])
    return df


def main() -> None:
    employees = make_employees()
    applications = make_applications()

    emp_path = os.path.join(HERE, "employees.csv")
    app_path = os.path.join(HERE, "applications.csv")
    employees.to_csv(emp_path, index=False)
    applications.to_csv(app_path, index=False)

    print("TalentLens synthetic data generated (seed=%d)" % SEED)
    print(f"  employees.csv     : {len(employees):>5} rows -> {emp_path}")
    print(f"  applications.csv  : {len(applications):>5} rows -> {app_path}")
    print()
    print("Quick sanity check:")
    print(f"  Attrition rate        : {employees['is_attrited'].mean():.1%}")
    print(f"  Overall hire rate     : {applications['hired'].mean():.1%}")
    print(f"  Avg time-to-fill (d)  : {applications['time_to_fill_days'].dropna().mean():.1f}")
    print(f"  Offer acceptance rate : {applications.loc[applications.offer_extended==1,'offer_accepted'].mean():.1%}")


if __name__ == "__main__":
    main()
