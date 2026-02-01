# Actions Analyser

A simple Flask app to analyse CSV task logs and visualize durations by tag and over time.

## Quick Start (Windows)

```powershell
Push-Location "C:\Users\Ldl\Desktop\ldl\actions_analyser"
python -m pip install -r requirements.txt
python app.py
```

App runs at: http://127.0.0.1:5000

## Data

- Place CSV files under `actions/` (already present).
- App reads all `.csv` files in `actions/` (first 8 columns) and normalizes column names (lowercase, spaces removed).

## Views

- Home: `/` — shows tag pills, pie chart, and a per-day scatter chart.
- Tag details: `/tasks/<id>` — shows progress bar, per-day table, and action list.

## Ranges

All views accept `?range=week|month|all`.
- `week`: last 7 days
- `month`: last 30 days
- `all`: all entries

## Tag Mapping

CSV `tag` letters are mapped:
- `l` → `ldl`
- `p` → `palestra`
- `o` → `other-tasks`
- `u` → `unavoidable`
- `w` → `wasted`
- `s` → `spanish`

If `tag` is missing, it tries `category` with similar names.

## Notes

- Matplotlib uses the non-GUI backend (`Agg`) to avoid GUI issues.
- `requirements.txt` lists only the essential dependencies for this app.
