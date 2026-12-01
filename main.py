"""
main.py - Presentation layer: MainMenu, the controller that connects every layer.

The web app (app.py) calls these methods and shows the results on screen.
Running this file directly gives a simple text menu instead:  python main.py
The timing benchmark is in the separate Google Colab notebook.
"""
import os
import time

from data import DB_PATH, STATIONS, DataLoader, fetch_archive, fetch_recent, import_csv
from report import Report
from searching import binary_search
from sorting import quick_sort
from structures import Queue, StationIndex


class MainMenu:
    def __init__(self, db_path=DB_PATH):
        self.loader = DataLoader(db_path)
        self.readings = []              # list[Reading]
        self.queue = Queue()
        self.station_index = StationIndex()
        self.by_date = []               # readings sorted by date, for binary search
        self.daily = []                 # one summary per station-day (with AQI)
        self.daily_by_date = []

    # ---------- 1. Import and load ----------
    def load(self, csv_paths=()):
        """Import any new files, then load new rows: Connect -> Query -> Validate -> Build.
        Returns (list of import reports, load report)."""
        imports = [import_csv(p, self.loader.db_path) for p in csv_paths]
        new_readings, report = self.loader.load_new()
        if new_readings:
            for r in new_readings:              # Queue keeps arrival order
                self.queue.enqueue(r)
            while not self.queue.is_empty():
                r = self.queue.dequeue()
                self.readings.append(r)         # into list[Reading]
                self.station_index.add(r)       # O(1), no full rebuild
            # Quick sort is not stable, so sort by the full date AND hour: the hours of each day
            # stay in order, and the list is still in date order for binary search.
            self.by_date = quick_sort(self.readings, "time_local")
            self.daily = Report.daily_summaries(self.readings)
            self.daily_by_date = quick_sort(self.daily, "date")
        return imports, report

    def fetch_latest(self, days=30, progress=None):
        """Download the daily files from OpenAQ's public archive (no key), then the newest
        hours from the OpenAQ API (only if there is a key), then load the new rows.
        Returns (download report, load report); the API's report is in download report["recent"]."""
        fetched = fetch_archive(days, self.loader.db_path, progress=progress)
        fetched["recent"] = fetch_recent(self.loader.db_path, progress=progress)
        _, report = self.load()
        return fetched, report

    def has_data(self):
        return bool(self.readings)

    def date_range(self):
        return (self.by_date[0].date, self.by_date[-1].date) if self.by_date else (None, None)

    # ---------- 2. Sort ----------
    def sort(self, field="pm25", descending=True, level="hourly"):
        """Quick sort. Returns (sorted list, seconds taken)."""
        data = self.readings if level == "hourly" else self.daily
        t0 = time.perf_counter()
        result = quick_sort(data, field, descending)
        return result, time.perf_counter() - t0

    # ---------- 3. Search by date ----------
    def search_date(self, day):
        """Binary search on the date-sorted lists. Returns (daily summaries, hourly readings, seconds)."""
        t0 = time.perf_counter()
        hours = binary_search(self.by_date, "date", day)
        days = binary_search(self.daily_by_date, "date", day)
        seconds = time.perf_counter() - t0
        # Quick sort may put the stations of one day in any order: show them in a fixed order
        days = [d for loc in STATIONS for d in days if d["location_id"] == loc]
        return days, hours, seconds

    # ---------- 4. Station summary ----------
    def station(self, location_id):
        """Hash-table lookup. Returns (hourly readings, complete daily summaries)."""
        hours = self.station_index.get(location_id)
        days = [d for d in self.daily_by_date if d["location_id"] == location_id and d["aqi"] is not None]
        return hours, days

    # ---------- 5. The most recent day ----------
    def latest_day(self):
        """The newest day in the data: (date, stations ranked worst first, its 5 worst hours).
        Binary search finds the day's hours; quick sort ranks them."""
        if not self.by_date:
            return None, [], []
        day = self.by_date[-1].date                              # by_date is in time order
        hours = binary_search(self.by_date, "date", day)         # O(log N + k)
        so_far = Report.daily_summaries(hours, min_hours=1)      # score from the hours so far
        ranking = quick_sort(so_far, "aqi", descending=True)
        scored = [{"reading": r, "score": Report.hour_score(r)} for r in hours]
        worst_hours = quick_sort(scored, "score", descending=True)[:5]
        return day, ranking, worst_hours

    # ---------- 6. Report ----------
    def report(self):
        return {"top_5": Report.top_5(self.daily),
                "worst_day": Report.worst_day(self.daily),
                "ranking": Report.rank_stations(self.daily),
                "categories": Report.category_counts(self.daily)}

    # ---------- Text menu (python main.py) ----------
    def run(self):
        def ask(prompt):
            try:
                return input(prompt).strip()
            except (EOFError, KeyboardInterrupt):
                return "7"
        while True:
            print("\n1 Import/load  2 Sort  3 Search by date  4 Station  5 Latest day  6 Report  7 Exit")
            choice = ask("Choose 1-7: ")
            try:
                if choice == "1":
                    path = ask("CSV file to import, 'latest' to download from OpenAQ, or Enter to just load: ")
                    if path.lower() == "latest":
                        fetched, rep = self.fetch_latest(progress=print)
                        imports = [fetched] + ([] if fetched["recent"]["skipped"] else [fetched["recent"]])
                    else:
                        imports, rep = self.load([path] if path else [])
                    for i in imports:
                        print(i["error"] or f"{i['file']}: {i['inserted']} added, {i['duplicates_ignored']} duplicates")
                    print(rep["error"] or f"{rep['readings_built']} new readings; rejected {rep['rejected']}")
                elif not self.has_data() and choice in "23456":
                    print("No data loaded yet - choose 1 first.")
                elif choice == "2":
                    result, secs = self.sort(ask("Field [pm25]: ") or "pm25")
                    print(f"quick sort: {secs * 1000:.1f} ms"); [print(" ", r) for r in result[:10]]
                elif choice == "3":
                    days, hours, _ = self.search_date(ask("Date YYYY-MM-DD: "))
                    [print(f"  {d['location']}: AQI {d['aqi']} ({d['category']})") for d in days] or print("No data.")
                elif choice == "4":
                    hours, days = self.station(ask(f"Station {list(STATIONS)}: "))
                    print(f"{len(hours)} readings, {len(days)} complete days")
                elif choice == "5":
                    day, ranking, worst_hours = self.latest_day()
                    print(f"Latest day: {day}. Stations, worst first:")
                    for i, d in enumerate(ranking, 1):
                        print(f"  {i}. {d['location']}: AQI {d['aqi']} ({d['category']}), {d['hours']} hour(s) so far")
                    print("5 worst hours:")
                    for w in worst_hours:
                        r = w["reading"]
                        print(f"  {r.hour:02d}:00 {r.location}: score {w['score']}, PM2.5 {r.pm25}")
                elif choice == "6":
                    rep = self.report()
                    [print(f"  {d['date']} {d['location']} AQI {d['aqi']}") for d in rep["top_5"]]
                    print("Worst day:", rep["worst_day"])
                elif choice == "7":
                    print("Goodbye."); return
                else:
                    print("Please enter a number from 1 to 7.")
            except Exception as e:                   # bad input never crashes the menu
                print("Problem:", e)


if __name__ == "__main__":
    menu = MainMenu()
    if os.path.exists(menu.loader.db_path):
        menu.load()
    menu.run()
