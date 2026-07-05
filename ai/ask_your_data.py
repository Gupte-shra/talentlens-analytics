"""
TalentLens — "Ask Your Data" (NL -> SQL via Claude)
===================================================
Turns a plain-English question into a SQL query using the Anthropic Claude API,
runs it against the local SQLite warehouse, and shows the result + a chart.

Design choices that matter for a demo:
  * Graceful fallback: if ANTHROPIC_API_KEY isn't set (or the `anthropic`
    package isn't installed), the tab still works using a set of curated
    example questions with pre-written SQL. The demo NEVER hard-fails.
  * Read-only guardrail: only SELECT statements are executed. This mirrors the
    validation/human-in-the-loop lesson from the Intelmatix capstone — treat
    LLM output as a draft to verify, not as trusted code.

Set a key to enable live NL->SQL:  export ANTHROPIC_API_KEY="sk-ant-..."
"""

from __future__ import annotations

import os
import re
import sqlite3

import pandas as pd
import plotly.express as px

# Schema description handed to the model so it writes correct SQL.
SCHEMA_DOC = """
You write SQLite SELECT queries against a people & recruiting analytics warehouse.
Return ONLY the SQL query — no prose, no markdown fences, no explanation.

Tables:
- employees(employee_id, department, job_level, location, gender, ethnicity,
    hire_date, tenure_months, salary_band, engagement_score, performance_rating,
    is_attrited, attrition_date, tenure_band)
- applications(application_id, req_id, department, source, recruiter, location,
    gender, ethnicity, applied_date, screen_date, interview_date, offer_date,
    hired_date, furthest_stage, reached_screen, reached_interview, reached_offer,
    hired, offer_extended, offer_accepted, status, time_to_fill_days)

Notes:
- is_attrited / hired / reached_* / offer_* are 0/1 integer flags.
- For rates, AVG() a 0/1 flag. departments include 'Engineering','Sales', etc.
- Keep queries simple and valid SQLite. Always start with SELECT.
"""

# Curated fallbacks (used when no API key) — question -> SQL.
EXAMPLES = {
    "Which source has the best hire rate?":
        "SELECT source, ROUND(AVG(hired),3) AS hire_rate "
        "FROM applications GROUP BY source ORDER BY hire_rate DESC",
    "What is attrition by department?":
        "SELECT department, ROUND(AVG(is_attrited),3) AS attrition_rate "
        "FROM employees GROUP BY department ORDER BY attrition_rate DESC",
    "Average time-to-fill by department (hires only)":
        "SELECT department, ROUND(AVG(time_to_fill_days),1) AS avg_ttf "
        "FROM applications WHERE hired=1 GROUP BY department ORDER BY avg_ttf DESC",
    "Interview-to-offer conversion by gender":
        "SELECT gender, ROUND(1.0*SUM(reached_offer)/SUM(reached_interview),3) AS interview_to_offer "
        "FROM applications GROUP BY gender ORDER BY interview_to_offer DESC",
}


def _has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _clean_sql(text: str) -> str:
    """Strip markdown fences / stray prose; keep the SQL."""
    text = re.sub(r"```(?:sql)?", "", text).strip().rstrip(";")
    return text


def _is_safe_select(sql: str) -> bool:
    """Read-only guardrail: exactly one SELECT, no mutations."""
    low = sql.strip().lower()
    if not low.startswith("select"):
        return False
    banned = ("insert", "update", "delete", "drop", "alter", "create",
              "attach", "pragma", "replace", ";")
    return not any(b in low for b in banned)


def nl_to_sql(question: str) -> str:
    """Ask Claude to translate a question to SQL. Uses the current Anthropic SDK."""
    import anthropic  # imported lazily so the app runs without the package

    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    response = client.messages.create(
        model="claude-opus-4-8",
        max_tokens=400,
        system=SCHEMA_DOC,
        messages=[{"role": "user", "content": question}],
    )
    text = next((b.text for b in response.content if b.type == "text"), "")
    return _clean_sql(text)


def render_ai_tab(st, q) -> None:
    """Render the Streamlit UI for this tab. `q(sql)` runs SQL -> DataFrame."""
    live = _has_key()
    if live:
        st.success("Live mode: questions are translated to SQL by Claude "
                   "(claude-opus-4-8), then run against the warehouse.")
        question = st.text_input(
            "Ask a question about the data",
            placeholder="e.g. Which department has the highest attrition?",
        )
        run = st.button("Ask")
        sql = None
        if run and question:
            try:
                with st.spinner("Claude is writing SQL…"):
                    sql = nl_to_sql(question)
            except Exception as e:  # missing pkg, bad key, rate limit, etc.
                st.warning(f"Live NL→SQL unavailable ({type(e).__name__}). "
                           f"Showing a curated example instead.")
                sql = None
        if sql is None and run:
            sql = EXAMPLES["Which source has the best hire rate?"]
    else:
        st.info("Demo mode: no ANTHROPIC_API_KEY set, so I'm showing curated "
                "example questions with pre-written SQL. Set the key to enable "
                "live natural-language → SQL via Claude.")
        question = st.selectbox("Pick a question", list(EXAMPLES.keys()))
        run = st.button("Run")
        sql = EXAMPLES[question] if run else None

    if sql:
        # Guardrail: only run read-only SELECTs (verify the model's output).
        if not _is_safe_select(sql):
            st.error("For safety, only single read-only SELECT queries are run. "
                     "The generated query was blocked.")
            st.code(sql, language="sql")
            return

        st.markdown("**Generated SQL**")
        st.code(sql, language="sql")
        try:
            df = q(sql)
        except Exception as e:
            st.error(f"Query failed: {e}")
            return

        st.markdown("**Result**")
        st.dataframe(df, use_container_width=True)

        # Auto-chart: if there's a text/label column + a numeric column, bar it.
        if df.shape[1] >= 2 and len(df) <= 30:
            label_col = df.columns[0]
            num_cols = [c for c in df.columns[1:]
                        if pd.api.types.is_numeric_dtype(df[c])]
            if num_cols:
                fig = px.bar(df, x=label_col, y=num_cols[0],
                             color_discrete_sequence=["#1798c1"])
                fig.update_layout(height=360, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(fig, use_container_width=True)
