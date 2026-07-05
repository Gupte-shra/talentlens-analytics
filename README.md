# 🔭 TalentLens — People & Recruiting Analytics

A compact, end-to-end analytics project that turns raw HR/ATS data into the
dashboards a talent leader actually makes decisions from — plus an AI assistant
that answers questions about the data in plain English.

Built to demonstrate the full analyst stack in one place: **synthetic data →
Python ETL → SQL → an interactive dashboard → applied GenAI (Claude).**

> All data is **fully synthetic and seeded** (`data/generate_data.py`) — no real
> people, and anyone can regenerate the exact same dataset.

---

## What it shows

| Layer | Tech | File |
|---|---|---|
| Synthetic data generation | Python, NumPy | `data/generate_data.py` |
| ETL → metric tables → warehouse | pandas, SQLite | `etl/build_warehouse.py` |
| Analytical SQL | SQLite | `sql/metrics.sql` |
| Interactive dashboard | Streamlit, Plotly | `app/dashboard.py` |
| NL→SQL AI assistant | Anthropic Claude API | `ai/ask_your_data.py` |

---

## Quickstart

```bash
pip install -r requirements.txt
python data/generate_data.py      # writes employees.csv + applications.csv
python etl/build_warehouse.py     # builds warehouse.db
streamlit run app/dashboard.py    # opens the dashboard
```

Or just: `bash run.sh`

**Optional — enable the live AI tab** (falls back to curated examples without it):

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

---

## The five dashboard views

1. **Overview** — headline KPIs (headcount, attrition, time-to-fill, offer acceptance) + trends.
2. **Recruiting Funnel** — applied → screen → interview → offer → hire conversion, the **bottleneck stage**, source-of-hire effectiveness, and time-to-fill by department.
3. **Retention & Engagement** — engagement as the leading attrition driver, first-year attrition risk, and a department attrition-vs-engagement view.
4. **Diversity & Inclusion** — funnel equity by group (interview → offer conversion), tied to fair-hiring goals.
5. **Ask Your Data (AI)** — ask a question in plain English; Claude writes the SQL, it runs against the warehouse, and the answer is charted. Read-only SELECT guardrail included.

---

## What the (synthetic) data says

Because the generator bakes in realistic signal, the dashboards surface genuine,
defensible insights:

- **Referrals are the strongest channel** — highest hire rate and offer-acceptance; a clear case for shifting sourcing spend toward referrals.
- **Engagement predicts attrition** — low-engagement employees churn several times more than highly-engaged ones; engagement is a leading indicator worth monitoring.
- **First-year risk** — attrition is concentrated in the first 12 months of tenure.
- **Funnel-equity gap** — groups reach interviews at similar rates but convert to offers unevenly, flagging a structured-interview / calibration opportunity.

---

## Design notes

- **Stakeholder-first metrics.** KPIs were chosen to answer real talent-leadership
  questions (efficiency, quality, equity), not just to show charts.
- **Trustworthy numbers.** The ETL layer cleans and validates before any metric is
  computed, so the dashboard reads from one consistent source.
- **AI as a draft, not an oracle.** The NL→SQL assistant treats model output as a
  draft to verify: it only executes read-only SELECTs and degrades gracefully to
  curated examples when no API key is present.

---

*Author: Shraddha Gupte — People & Data Analyst.
SQL · Python · Power BI/Tableau · ETL · applied GenAI.*
