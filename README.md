# Hanoi Air Quality Monitoring and Alert System

COMP50065 Data Structures & Algorithms — web app version.

A Streamlit web app that loads real hourly air-pollution data from three Hanoi monitoring stations
(published by OpenAQ), stores it in a SQLite database, turns it into daily US EPA Air Quality Index
(AQI) scores, and shows in plain language how clean the air is and what to do about it.

The menu has four pages: **Overview**, **Look up a day**, **Compare stations** and **Bad air days**. 

The **benchmark** (timing tests) is not in the app. It is in the separate Google Colab notebook
`Air_Quality_Tests_and_Benchmark.ipynb`, which holds an exact copy of this code, the automatic
tests and the benchmark.

## Run it on your computer

You need Python 3.10 or newer.

### In VS Code

1. Unzip the folder, then **File → Open Folder** and choose `hanoi_air_quality_app` (the folder itself, not the one above it).
2. Open a terminal: **Terminal → New Terminal**.
3. Install what the app needs (once):
   ```
   python -m pip install -r requirements.txt
   ```
   On a Mac, use `python3` instead of `python`.
4. Start the app in **any one** of these ways:
   - type `python -m streamlit run app.py` in the terminal, or
   - open `app.py` and press the **Run** button (▷), or
   - press **F5** and choose **Run the air quality app**.
5. Your web browser opens the app at `http://localhost:8501`. If it does not, open that address
   yourself. To stop the app, click in the terminal and press **Ctrl+C**.

The app appears in your **web browser**, not inside VS Code.

If the terminal says Streamlit is not installed although you installed it, VS Code is using a
different Python: press **Ctrl+Shift+P**, choose **Python: Select Interpreter**, pick the one you
installed into, and open a new terminal.

### From any terminal

```
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Your browser opens the app, and it downloads the last year of data from OpenAQ by itself. The data is saved in
`data/reading.db`, so next time the app starts with it already loaded.

## Data from OpenAQ, automatically

The app downloads the measurements itself from OpenAQ's free public archive: **no account or API
key needed**. It checks for new data each time it opens (at most once an hour), and the
**Get the latest data** button in the sidebar checks any time. The first download fetches the
last year (a minute or two); later checks only fetch new files and take a few seconds.

OpenAQ writes each day's file about 72 hours after the day ends, so the newest data is usually
3–4 days old.

How it works: `fetch_archive()` in `data.py` downloads one small file per station per day
(8 at a time), skipping days it already has, and passes each file to `import_csv()`. Everything
after that (Validate → Build → daily AQI) is the same as for uploaded files.

Other commands:

```
python tests.py      # 39 automatic tests, prints PASS / FAIL
                     # (the download tests use a small stand-in server, no internet needed)
python main.py       # the same system as a simple text menu
```
## Where the data comes from

| OpenAQ ID | Station | Reporting since |
| --- | --- | --- |
| [2161292](https://explore.openaq.org/locations/2161292) | Số 46, phố Lưu Quang Vũ | 29 Jan 2024 |
| [2161306](https://explore.openaq.org/locations/2161306) | Minh Khai – Bắc Từ Liêm | 29 Jan 2024 |
| [4946812](https://explore.openaq.org/locations/4946812) | Công viên Nhân Chính – Khuất Duy Tiến | 3 Jul 2025 |

The app downloads this data from OpenAQ's public archive by itself: one small `.csv.gz` file per
station per day. The text menu (`python main.py`) can still import a CSV file by hand.
Some stations report every few minutes; the app averages these into one value per hour.

## How the code is organised

The files follow the five-layer system architecture:

| Layer | Files | What it does |
| --- | --- | --- |
| Presentation | `app.py`, `main.py` | The web screens, and `MainMenu`, which connects the layers |
| Application logic | `report.py`, `alerts.py` | Daily AQI, reports, alerts |
| Algorithms | `sorting.py`, `searching.py` | Quick sort; binary search (chosen from the benchmark) |
| Data structures | `models.py`, `structures.py` | `Reading`, `Alert`, `Queue`, `Stack`, `StationIndex` |
| Data access | `data.py` | `fetch_archive()` (automatic download) and `import_csv()` (files) fill the database; `DataLoader`: Connect → Query → Validate → Build |

`app.py` only displays results. Every calculation happens in `MainMenu` and the layers below it,
so the web app and the text menu (`main.py`) give the same answers.

The database only stores data. All sorting, searching and averaging is done by the project's own
algorithms, never by SQL.

## What µg/m³ means

All pollutant values are in **µg/m³** (micrograms per cubic metre): how many millionths of a gram of
pollution are in a 1 m × 1 m × 1 m box of air. Higher means dirtier air. The app explains this, and
what each AQI level means for your health, on the Overview page.

## Sources

- Hanoi Air Quality Monitoring Network, via OpenAQ (locations 2161292, 2161306, 4946812).
- OpenAQ, *About the OpenAQ data archive on AWS* (file names, columns, 72-hour delay): https://docs.openaq.org/aws/about
- US EPA (2024) *40 CFR Part 58, Appendix G — Uniform Air Quality Index (AQI) and Daily Reporting*.
- US EPA, *Particulate Matter (PM) Basics* (particle sizes and health effects): https://www.epa.gov/pm-pollution/particulate-matter-pm-basics
- US EPA / AirNow, *AQI health advice by category*: https://www3.epa.gov/airnow/mobile/AQItable.htm
- Cormen, T.H. et al. (2022) *Introduction to Algorithms*, 4th edn. MIT Press.
- Sedgewick, R. and Wayne, K. (2011) *Algorithms*, 4th edn. Addison-Wesley.
