"""
app.py - the web app (Streamlit). This is the screen the user sees.

It only DISPLAYS things: every calculation is done by MainMenu (main.py) and the
layers below it. Start it with:   streamlit run app.py
(Pressing Run in VS Code, i.e. "python app.py", also works: it starts Streamlit for you.)

The timing benchmark is not part of the app; it is in the separate Google Colab
notebook, together with a copy of this code and the automatic tests.
"""
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from data import DB_PATH, STATIONS, get_api_key

# Always work inside this folder, so data/reading.db is found
os.chdir(os.path.dirname(os.path.abspath(__file__)))

try:
    import matplotlib.pyplot as plt
    import streamlit as st
    from streamlit.runtime import exists as running_in_streamlit
except ImportError:
    print("Streamlit or matplotlib is not installed for this Python.\n"
          "In the VS Code terminal, run:   python -m pip install -r requirements.txt")
    sys.exit(1)

# Started with "python app.py" Then start it properly with Streamlit.
if __name__ == "__main__" and not running_in_streamlit():
    print("Starting the app... it will open in your web browser. Press Ctrl+C here to stop it.")
    subprocess.run([sys.executable, "-m", "streamlit", "run", os.path.abspath(__file__)])
    sys.exit()

from main import MainMenu
from report import PM25_TABLE, category, sub_index

LAST_UPDATE_FILE = os.path.join("data", "last_update.txt")    # when OpenAQ was last checked
AUTO_UPDATE_MINUTES = 60
st.set_page_config(page_title="Hanoi Air Quality", layout="wide")

# ---------- What each AQI level means (US EPA colours and advice) ----------
# name: (lowest AQI, background colour, text colour, what to do)
LEVELS = {
    "Good": (0, "#00E400", "#000000",
             "The air is clean. A good day to be outside."),
    "Moderate": (51, "#FFFF00", "#000000",
                 "Fine for most people. People who are unusually sensitive to air pollution "
                 "should cut down on long or hard activity outdoors."),
    "Unhealthy for Sensitive Groups": (101, "#FF7E00", "#000000",
                 "Children, teenagers, older adults and people with asthma, heart or lung disease "
                 "should cut down on long or hard activity outdoors."),
    "Unhealthy": (151, "#FF0000", "#FFFFFF",
                  "Everyone may start to feel effects. Cut down on long or hard activity outdoors; "
                  "sensitive groups should avoid it. Exercise indoors instead."),
    "Very Unhealthy": (201, "#8F3F97", "#FFFFFF",
                       "Health alert. Everyone should limit time outdoors; sensitive groups should "
                       "avoid outdoor activity."),
    "Hazardous": (301, "#7E0023", "#FFFFFF",
                  "Health warning of emergency conditions. Everyone should avoid going outside."),
    "Incomplete": (None, "#D0D0D0", "#000000",
                   "Not enough measurements that day (fewer than 18 hours) to give a score."),
}

PLAIN_UNITS = """
**What does µg/m³ mean?** It is read *micrograms per cubic metre*.

- A **microgram (µg)** is one millionth of a gram, far too little to see.
- A **cubic metre (m³)** is the air inside a box 1 metre wide, 1 metre deep and 1 metre tall.

So **"PM2.5 = 40 µg/m³"** means that every box of air that size holds 40 millionths of a gram of
tiny particles. It sounds small, but you breathe in thousands of litres of air every day, and the
particles are small enough to get deep into your lungs. **Higher numbers mean dirtier air.**
"""

PLAIN_POLLUTANTS = """
| Name | What it is | Main sources |
| --- | --- | --- |
| **PM2.5** | Very fine particles, 2.5 micrometres across or smaller: about 30 times thinner than a human hair. They can get deep into the lungs and some reach the blood. The most harmful one. | Traffic, burning fuel and rubbish, industry, construction |
| **PM10** | Particles up to 10 micrometres across, such as dust and pollen. | Roads, building sites, dust |
| **NO₂** (nitrogen dioxide) | A gas that irritates the airways. | Vehicle exhausts, power plants |
| **O₃** (ozone) | A gas formed when sunlight reacts with other pollution. | Traffic and industry fumes on sunny days |
| **CO** (carbon monoxide) | A gas that reduces how much oxygen the blood can carry. | Vehicles, cooking and heating with fuel |
| **SO₂** (sulphur dioxide) | A gas that irritates the airways. | Burning coal and oil, industry |
"""

PLAIN_AQI = """
**What is the AQI?** The Air Quality Index turns the PM2.5 and PM10 measurements for a whole day
into **one score from 0 to 500**. The higher the score, the worse the air. We use the method of the
US Environmental Protection Agency. A day needs at least 18 hours of measurements to get a score.
"""

COLUMN_HELP = {
    "AQI": "Air Quality Index for the day: 0 to 500, higher is worse.",
    "level": "What the AQI score means for your health.",
    "score": "The AQI formula applied to this one hour: a rough guide only.",
    "PM2.5 (µg/m³)": "Very fine particles, in millionths of a gram per cubic metre of air.",
    "PM10 (µg/m³)": "Dust-sized particles, in millionths of a gram per cubic metre of air.",
    "PM2.5 day average (µg/m³)": "Average of the hourly PM2.5 measurements that day.",
    "PM10 day average (µg/m³)": "Average of the hourly PM10 measurements that day.",
    "worst pollutant": "Which particle size gave the higher score that day.",
    "hours measured": "How many of the 24 hours had measurements.",
}


# ---------- shared helpers ----------
def last_update():
    """When OpenAQ was last checked (a datetime), or None."""
    try:
        with open(LAST_UPDATE_FILE) as f:
            return datetime.fromisoformat(f.read().strip())
    except (OSError, ValueError):
        return None


def get_latest(menu, days=365):
    """Download the newest OpenAQ files and load them. Shows progress while it works."""
    with st.status("Getting the latest data from OpenAQ...", expanded=False) as status:
        fetched, report = menu.fetch_latest(days, progress=lambda msg: status.update(label=msg))
        if fetched["error"] and not fetched["recent"]["rows_read"]:
            status.update(label=f"Could not get new data: {fetched['error']}", state="error")
        else:
            os.makedirs("data", exist_ok=True)
            with open(LAST_UPDATE_FILE, "w") as f:
                f.write(datetime.now().isoformat(timespec="seconds"))
            status.update(label=f"Up to date: {report['readings_built']:,} new hours of measurements.",
                          state="complete")
    st.session_state.last_fetch = (fetched, report)


def get_menu():
    """One MainMenu per browser session. Loads the database, then downloads new data if the last check was over an hour ago."""
    if "menu" not in st.session_state:
        menu = MainMenu()
        if os.path.exists(DB_PATH):
            with st.spinner("Loading readings from the database..."):
                menu.load()
        st.session_state.menu = menu
        updated = last_update()
        if updated is None or datetime.now() - updated > timedelta(minutes=AUTO_UPDATE_MINUTES):
            get_latest(menu)
    return st.session_state.menu


def table(rows):
    """Show a list of dictionaries as a table, with help text on the column headings."""
    if not rows:
        st.write("Nothing to show.")
        return
    config = {k: st.column_config.Column(help=v) for k, v in COLUMN_HELP.items() if k in rows[0]}
    st.dataframe(rows, hide_index=True, column_config=config)


def one_dp(x):
    return None if x is None else round(x, 1)


def daily_row(d):
    return {"date": d["date"], "station": d["location"], "AQI": d["aqi"], "level": d["category"],
            "worst pollutant": d["main_pollutant"], "hours measured": d["hours"],
            "PM2.5 day average (µg/m³)": one_dp(d["pm25_mean"]),
            "PM10 day average (µg/m³)": one_dp(d["pm10_mean"])}


def hourly_row(r):
    return {"station": r.location, "date": r.date, "time": f"{r.hour:02d}:00",
            "PM2.5 (µg/m³)": r.pm25, "PM10 (µg/m³)": r.pm10, "NO₂ (µg/m³)": r.no2,
            "O₃ (µg/m³)": r.o3, "CO (µg/m³)": r.co, "SO₂ (µg/m³)": r.so2}


def badge(level):
    _, bg, fg, _ = LEVELS[level]
    return (f"<span style='background:{bg};color:{fg};padding:2px 10px;border-radius:12px;"
            f"font-weight:600'>{level}</span>")


def day_card(d, title):
    """A coloured box: station, AQI score, level and what to do."""
    _, bg, fg, advice = LEVELS[d["category"]]
    score = d["aqi"] if d["aqi"] is not None else "–"
    extra = ("" if d["aqi"] is not None else
             f"<div style='margin-top:6px;font-size:0.85em;opacity:0.75'>Only {d['hours']} of 24 hours measured.</div>")
    st.markdown(f"""
<div style="border:1px solid #ddd;border-left:10px solid {bg};
            border-radius:8px;padding:12px 16px;margin-bottom:12px">
  <div style="font-weight:600">{title}</div>
  <div style="font-size:0.85em;opacity:0.7">{d['date']}</div>
  <div style="font-size:2.2em;font-weight:700;margin:4px 0">{score}</div>
  {badge(d['category'])}
  <div style="margin-top:8px;font-size:0.92em">{advice}</div>
  {extra}
</div>""", unsafe_allow_html=True)


def aqi_chart(daily_by_date, station_ids, title):
    """Daily AQI lines over coloured bands showing each health level."""
    fig, ax = plt.subplots(figsize=(11, 3.8))
    top = 0
    for loc_id in station_ids:
        days = [d for d in daily_by_date if d["location_id"] == loc_id and d["aqi"] is not None]
        if days:
            top = max(top, max(d["aqi"] for d in days))
            ax.plot([date.fromisoformat(d["date"]) for d in days], [d["aqi"] for d in days],
                    linewidth=1, marker="o" if len(days) < 40 else None, markersize=4,
                    color="black" if len(station_ids) == 1 else None, label=STATIONS[loc_id])
    edges = [lo for lo, *_ in LEVELS.values() if lo is not None] + [501]
    for (name, (lo, bg, _, _)), hi in zip(LEVELS.items(), edges[1:]):
        if lo is not None and lo <= top + 20:
            ax.axhspan(lo, hi, color=bg, alpha=0.18, linewidth=0)
            ax.text(1.005, min((lo + hi) / 2, top + 10), name, transform=ax.get_yaxis_transform(),
                    fontsize=7, va="center")
    ax.set_ylim(0, top + 20)
    ax.set_ylabel("Daily AQI (higher is worse)"); ax.set_title(title)
    if len(station_ids) > 1:
        ax.legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=len(station_ids), frameon=False)
    fig.tight_layout()
    st.pyplot(fig); plt.close(fig)


def short_data_warning(menu):
    """Explain when the uploaded files cover too little time to say much."""
    first, last = menu.date_range()
    complete = sum(1 for d in menu.daily if d["aqi"] is not None)
    if (date.fromisoformat(last) - date.fromisoformat(first)).days < 7 or complete == 0:
        st.warning(f"The data only covers **{first} to {last}**, and {complete} station-day(s) have "
                   "enough measurements for a score (at least 18 of 24 hours). Press **Get the latest data** "
                   "in the sidebar to download more.")


def last_problem():
    """The reason the last download failed, or "" if it worked (or has not run)."""
    last = st.session_state.get("last_fetch")
    return last[0]["error"] if last else ""

def api_problem():
    """The reason the last API call (newest hours) failed, or ""."""
    last = st.session_state.get("last_fetch")
    return last[0]["recent"]["error"] if last else ""

def latest_hour(menu, loc_id):
    """The newest hourly reading of one station (by_date is in time order), or None."""
    return next((r for r in reversed(menu.by_date) if r.location_id == loc_id), None)

def latest_line(menu):
    """One line under the cards: the newest hour's PM2.5 at every station."""
    latest = [(name, latest_hour(menu, loc_id)) for loc_id, name in STATIONS.items()]
    latest = [(name, r) for name, r in latest if r and r.pm25 is not None]
    if not latest:
        return
    times = {r.time_local for _, r in latest}
    if len(times) == 1:
        parts = [f"{name} {r.pm25:.0f}" for name, r in latest]
        st.caption(f"Latest hour ({times.pop():%d %b, %H:%M}), PM2.5 in µg/m³: " + " · ".join(parts))
    else:
        parts = [f"{name} {r.pm25:.0f} ({r.time_local:%d %b, %H:%M})" for name, r in latest]
        st.caption("Latest hour, PM2.5 in µg/m³: " + " · ".join(parts))
def need_data(menu):
    if not menu.has_data():
        problem = last_problem()
        if problem:
            st.error(f"There is no data yet, because the download did not work: {problem}")
        else:
            st.info("There is no data yet. Press **Get the latest data** in the sidebar.")
        return False
    return True


# ---------- pages ----------
def page_overview(menu):
    st.header("How clean is Hanoi's air?")
    st.write("Each box shows the most recent full day of measurements at one monitoring station.")
    if menu.has_data():
        short_data_warning(menu)
        cols = st.columns(len(STATIONS))
        for col, (loc_id, name) in zip(cols, STATIONS.items()):
            _, complete = menu.station(loc_id)
            any_day = [d for d in menu.daily_by_date if d["location_id"] == loc_id]
            with col:
                if complete:
                    day_card(complete[-1], name)
                elif any_day:
                    day_card(any_day[-1], name)       # shows "Incomplete" and how many hours
                else:
                    st.caption(f"{name}: no measurements uploaded yet")
        latest_line(menu)
        if any(d["aqi"] is not None for d in menu.daily):
            aqi_chart(menu.daily_by_date, list(STATIONS), "Daily air quality score at each station")
    else:
        need_data(menu)

    st.subheader("What do the numbers mean?")
    st.markdown(PLAIN_AQI)
    st.markdown("<br>".join(f"{badge(name)} &nbsp; {'' if lo is None else f'**{lo}+** – '}{advice}"
                            for name, (lo, _, _, advice) in LEVELS.items()), unsafe_allow_html=True)
    st.markdown(PLAIN_UNITS)
    with st.expander("Try it: what does a PM2.5 measurement mean?"):
        value = st.number_input("Average PM2.5 over a day (µg/m³)", 0.0, 1000.0, 40.0, step=5.0)
        score = sub_index(value, PM25_TABLE, 1)
        st.markdown(f"A daily average of **{value:g} µg/m³** gives an AQI of **{score}**: "
                    f"{badge(category(score))}", unsafe_allow_html=True)
    with st.expander("What is each pollutant?"):
        st.markdown(PLAIN_POLLUTANTS)


def page_day(menu):
    st.header("Look up a day")
    if not need_data(menu):
        return
    first, last = menu.date_range()
    day = st.date_input("Choose a date", value=date.fromisoformat(last),
                        min_value=date.fromisoformat(first), max_value=date.fromisoformat(last))
    days, hours, t = menu.search_date(day.isoformat())
    if not days:
        st.warning("There are no measurements on this date.")
        return
    cols = st.columns(len(days))
    for col, d in zip(cols, days):
        with col:
            day_card(d, d["location"])

    st.subheader("PM2.5 hour by hour")
    st.caption("µg/m³ = millionths of a gram of fine particles in each cubic metre of air. Higher is worse.")
    fig, ax = plt.subplots(figsize=(11, 3))
    for loc_id, name in STATIONS.items():
        pts = [(h.hour, h.pm25) for h in hours if h.location_id == loc_id and h.pm25 is not None]
        if pts:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", markersize=3, label=name)
    ax.set_xlabel("Time of day (Hanoi)"); ax.set_ylabel("PM2.5 (µg/m³)")
    ax.set_xticks(range(0, 24, 2)); ax.set_xticklabels([f"{h:02d}:00" for h in range(0, 24, 2)])
    ax.legend(fontsize=8); ax.grid(alpha=0.3); fig.tight_layout()
    st.pyplot(fig); plt.close(fig)

    with st.expander("All measurements for this day"):
        table([hourly_row(h) for h in hours])

def page_stations(menu):
    st.header("Compare stations")
    if not need_data(menu):
        return
    loc_id = st.selectbox("Station", list(STATIONS), format_func=lambda x: STATIONS[x])
    t0 = time.perf_counter()
    hours, days = menu.station(loc_id)
    lookup_us = (time.perf_counter() - t0) * 1e6
    if not days:
        st.warning("This station has no complete days yet.")
        return
    worst = max(days, key=lambda d: d["aqi"])
    c1, c2, c3 = st.columns(3)
    c1.metric("Days measured", f"{len(days):,}")
    c2.metric("Average score (AQI)", f"{sum(d['aqi'] for d in days) / len(days):.0f}")
    c3.metric("Worst day", worst["date"])
    c3.caption(f"AQI {worst['aqi']} – {worst['category']}")

    st.subheader("How often was the air good or bad?")
    counts = {}
    for d in days:
        counts[d["category"]] = counts.get(d["category"], 0) + 1
    names = [n for n in LEVELS if n in counts]
    fig, ax = plt.subplots(figsize=(9, 0.5 + 0.45 * len(names)))
    ax.barh(names[::-1], [counts[n] for n in names[::-1]],
            color=[LEVELS[n][1] for n in names[::-1]], edgecolor="#555")
    for i, n in enumerate(names[::-1]):
        ax.text(counts[n], i, f"  {counts[n]} days ({100 * counts[n] / len(days):.0f}%)", va="center", fontsize=9)
    ax.set_xlabel("Number of days"); ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlim(0, max(counts.values()) * 1.3); fig.tight_layout()
    st.pyplot(fig); plt.close(fig)

    aqi_chart(menu.daily_by_date, [loc_id], f"Daily air quality score — {STATIONS[loc_id]}")

    st.subheader("Which station has the worst air on average?")
    ranking = menu.report()["ranking"]
    table([{"rank": i, "station": s["location"], "average AQI": round(s["mean_aqi"]),
            "level": category(round(s["mean_aqi"])), "days measured": s["days"]}
           for i, s in enumerate(ranking, 1)])
    st.caption("Stations that started measuring at different times cover different seasons, "
               "so compare the averages with care.")
    
def page_bad_days(menu):
    st.header("Bad air days")
    if not need_data(menu):
        return
    day, ranking, worst_hours = menu.latest_day()
    today = datetime.now().strftime("%Y-%m-%d")                 # dates are kept as "YYYY-MM-DD" text
    nice_day = datetime.strptime(day, "%Y-%m-%d").strftime("%d %b %Y")
    when = "today" if day == today else f"on {nice_day} (the most recent day with data)"
    n_hours = max(d["hours"] for d in ranking)

    # ---- 1. Stations ranked, worst first ----
    st.subheader(f"How bad is the air {when}?")
    st.caption(f"Stations ranked from worst to best air. The score is the air quality index (AQI) worked out "
               f"from the {n_hours} hour(s) measured so far; the official daily score needs at least 18 hours.")
    for rank, d in enumerate(ranking, 1):
        if d["aqi"] is None:
            continue
        _, bg, _, advice = LEVELS[d["category"]]
        pm25 = "–" if d["pm25_mean"] is None else f"{d['pm25_mean']:.0f}"
        st.markdown(f"""
<div style="border:1px solid #ddd;border-left:10px solid {bg};border-radius:8px;padding:10px 16px;margin-bottom:10px">
  <span style="font-size:1.6em;font-weight:700;margin-right:12px">#{rank}</span>
  <span style="font-weight:600">{d['location']}</span>
  <div style="margin:6px 0"><span style="font-size:1.8em;font-weight:700;margin-right:10px">{d['aqi']}</span>{badge(d['category'])}</div>
  <div style="font-size:0.9em">Average PM2.5 so far: <b>{pm25} µg/m³</b> · {d['hours']} hour(s) measured</div>
  <div style="font-size:0.9em;opacity:0.8;margin-top:4px">{advice}</div>
</div>""", unsafe_allow_html=True)
    unhealthy = [d["location"] for d in ranking if d["aqi"] is not None and d["aqi"] >= 151]
    if unhealthy:
        st.error(f"Unhealthy air {when} at: {', '.join(unhealthy)}. Everyone should cut down on time outdoors.")

    # ---- 2. The 5 worst hours of that day ----
    st.subheader(f"The 5 worst hours {when}")
    st.caption("Each hour is scored with the same AQI formula. One hour is only a rough guide; the scores "
               "above use the whole day.")
    table([{"rank": i, "time": f"{w['reading'].hour:02d}:00", "station": w["reading"].location,
            "score": w["score"], "level": category(w["score"]) if w["score"] is not None else "–",
            "PM2.5 (µg/m³)": one_dp(w["reading"].pm25), "PM10 (µg/m³)": one_dp(w["reading"].pm10)}
           for i, w in enumerate(worst_hours, 1)])

    # ---- 3. All-time record ----
    with st.expander("The most polluted hours ever recorded"):
        pollutants = {"pm25": "PM2.5", "pm10": "PM10", "no2": "NO₂", "o3": "O₃", "co": "CO", "so2": "SO₂"}
        field = st.selectbox("Pollutant", list(pollutants), format_func=pollutants.get)
        result, secs = menu.sort(field, descending=True, level="hourly")
        st.caption(f"{len(result):,} hourly readings sorted highest first with quick sort in "
                   f"{secs * 1000:.0f} ms. Values in µg/m³; higher is worse.")
        table([hourly_row(r) for r in result[:20]])

# ---------- layout ----------
menu = get_menu()
PAGES = {"Overview": page_overview, "Look up a day": page_day, "Compare stations": page_stations,
         "Bad air days": page_bad_days}

st.sidebar.title("Hanoi Air Quality")
page = st.sidebar.radio("Menu", list(PAGES), label_visibility="collapsed")
st.sidebar.divider()
if menu.has_data():
    first, last = menu.date_range()
    st.sidebar.caption(f"Measurements from {len(menu.station_index.station_ids())} stations, {first} to {last}.")
updated = last_update()
st.sidebar.caption(f"Last checked OpenAQ: {updated:%d %b %Y, %H:%M}" if updated else "Not checked OpenAQ yet.")
if st.sidebar.button("Get the latest data"):
    get_latest(menu)
    st.rerun()
if last_problem():
    st.sidebar.error(f"Last download did not work: {last_problem()}")
if api_problem():
    st.sidebar.warning(f"Could not get the newest hours: {api_problem()}")
elif not get_api_key():
    st.sidebar.info("Without an OpenAQ API key the data is 3–4 days behind. "
                    "Add a free key to get the newest hours (see README).")
with st.sidebar.expander("What does µg/m³ mean?"):
    st.markdown("Micrograms per cubic metre: how many **millionths of a gram** of pollution are in "
                "a **1 m × 1 m × 1 m box of air**. Higher means dirtier air.")

PAGES[page](menu)
