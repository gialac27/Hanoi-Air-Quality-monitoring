# Hanoi Air Quality Monitoring and Alert System

A Streamlit web app that loads real hourly air-pollution data from three Hanoi monitoring stations
(published by OpenAQ), stores it in a SQLite database, turns it into daily US EPA Air Quality Index
(AQI) scores, and shows in plain language how clean the air is and what to do about it.

The menu has four pages: **Overview**, **Look up a day**, **Compare stations** and **Bad air days**.  
The menu has four pages: **Overview**, **Look up a day**, **Compare stations** and **Bad air days**. 

## Data from OpenAQ, automatically

The app downloads the measurements itself from OpenAQ's free public archive.
It checks for new data each time it opens (at most once an hour), and the
**Get the latest data** button in the sidebar checks any time. The first download fetches the
last year (a minute or two); later checks only fetch new files and take a few seconds.

How it works: `fetch_archive()` in `data.py` downloads one small file per station per day
(8 at a time), skipping days it already has, and passes each file to `import_csv()`. Everything
after that (Validate → Build → daily AQI) is the same as for uploaded files.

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
| Application logic | `report.py` | Daily AQI |
| Algorithms | `sorting.py`, `searching.py` | Quick sort; binary search (chosen from the benchmark) |
| Data structures | `models.py`, `structures.py` | `Reading`, `Queue`, `Stack`, `StationIndex` |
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

- OpenAQ (n.d.a) Công viên Nhân Chính – Khuất Duy Tiến (location 4946812). Available at: https://explore.openaq.org/locations/4946812 
- OpenAQ (n.d.b) Minh Khai – Bắc Từ Liêm (location 2161306). Available at: https://explore.openaq.org/locations/2161306
- OpenAQ (n.d.c) OpenAQ API documentation (version 3). Available at: https://docs.openaq.org/api 
- OpenAQ (n.d.d) Rate limits. Available at: https://docs.openaq.org/using-the-api/rate-limits
- OpenAQ (n.d.e) Số 46, phố Lưu Quang Vũ (location 2161292). Available at: https://explore.openaq.org/locations/2161292
- Streamlit (n.d.a) Deploy your app on Community Cloud. Available at: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy 
- Streamlit (n.d.b) Secrets management. Available at: https://docs.streamlit.io/develop/concepts/connections/secrets-management
- United States Environmental Protection Agency (2024) Technical assistance document for the reporting of daily air quality – the Air Quality Index (AQI). Research Triangle Park, NC: US EPA. Available at: https://document.airnow.gov/technical-assistance-document-for-the-reporting-of-daily-air-quailty.pdf 