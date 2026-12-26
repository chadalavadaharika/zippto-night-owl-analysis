# Zippto Night Owl

## Files
- report.pdf: decision report with 12 SQL answers and methodology
- CFO-memo.pdf: one-page decision memo
- analysis.py: cleaning, SQLite queries, experiment and dashboard aggregation
- queries.sql and queries.json: 12 executable SQL queries
- app.py: Streamlit dashboard
- dashboard_cube.csv.gz: aggregated dashboard data without customer IDs
- results/: audit, economics and experiment outputs
- results/unit_economics.csv: city and hour costs with margin per order
- results/city_band_economics.csv: city and time-band economics
- results/bonus_day_behavior.csv: descriptive day-order comparison
- results/bonus_forecast.csv: four-week flat forecast from the last four weeks

## Run locally
In PowerShell, from this folder:
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Rebuild
Extract the supplied dataset into a local data folder. Run:
```powershell
.\.venv\Scripts\python.exe analysis.py --data data
```
The local SQLite database is written to .local. Do not upload it or raw data.

## Publish
1. Create a new public GitHub repository after the brief unlocks.
2. Upload this folder's contents, keeping app.py and requirements.txt at the root.
3. Sign in at https://share.streamlit.io/ with GitHub and create an app.
4. Select the public repository, main branch and app.py, then deploy.
5. Check the app URL in a signed-out window. Copy it for the dashboard field.
6. Copy the repository URL and the GitHub file URL for report.pdf for the other fields.

## Definitions
Night is 00:00 to 04:00 IST, excluding 04:00. Launch is 28 September 2026.
Refunds are linked by removing -R. UTC timestamps are converted before classification.
Net revenue = 22% x (GMV - discount - refund) + delivery fee.
Contribution subtracts rider, packaging and night store costs. Each enabled store
incurs INR 2,300 per night, including idle nights. Idle costs are spread across
night orders in the same city. All assigned users are included in the experiment.
