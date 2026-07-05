#!/usr/bin/env bash
# TalentLens — one-command setup + launch
set -e
cd "$(dirname "$0")"

echo "1/3  Generating synthetic data…"
python3 data/generate_data.py

echo "2/3  Building the warehouse (ETL)…"
python3 etl/build_warehouse.py

echo "3/3  Launching the dashboard… (Ctrl+C to stop)"
streamlit run app/dashboard.py
