"""
data.py - Data access layer.

Two ways in, one database:
    OpenAQ archive (automatic, no key) -> fetch_archive() --+
                                                            +--> reading.db -> DataLoader:
    reading.csv (uploaded)             -> import_csv()    --+    Connect -> Query -> Validate -> Build

The database only STORES the raw rows. Sorting, searching and averaging are
done by the project's own algorithms, never by SQL.
"""
import csv
import gzip
import json          
import math
import os
import sqlite3
import ssl
import time            
import urllib.error
import urllib.parse   
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from models import Reading

DB_PATH = os.path.join("data", "reading.db")

STATIONS = {
    "2161292": "Số 46, phố Lưu Quang Vũ",
    "2161306": "Minh Khai – Bắc Từ Liêm",
    "4946812": "Công viên Nhân Chính – Khuất Duy Tiến",
}
MAX_VALUE = {"pm25": 1000, "pm10": 2000, "no2": 5000, "o3": 5000, "co": 100000, "so2": 5000}
ACCEPTED_UNITS = {"µg/m³", "μg/m³", "ug/m3", "µg/m3", "μg/m3"}   # ways of writing µg/m³
HANOI = timezone(timedelta(hours=7))

# name for a column -> names it may have in a downloaded file
COLUMN_NAMES = {
    "location_id": ["location_id", "locationId"],
    "location":    ["location", "location_name", "locationName"],
    "datetime":    ["datetime", "datetimeUtc", "datetime_utc", "datetimeLocal"],
    "parameter":   ["parameter", "parameter_name"],
    "units":       ["units", "unit"],
    "value":       ["value"],
}
REQUIRED = ["location_id", "datetime", "parameter", "units", "value"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS measurements (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,  -- arrival order
    location_id TEXT, location TEXT, datetime TEXT,
    parameter   TEXT, units TEXT, value TEXT,       -- stored exactly as downloaded
    source_file TEXT,
    UNIQUE (location_id, datetime, parameter)       -- same measurement twice = ignored
)"""


def open_text(path):
    """Open a csv file as text."""
    if path.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8-sig", newline="")
    return open(path, encoding="utf-8-sig", newline="")


def import_csv(csv_path, db_path=DB_PATH):
    """Copy one CSV file into the database. Returns a report dictionary."""
    report = {"file": os.path.basename(csv_path), "rows_read": 0, "inserted": 0,
              "duplicates_ignored": 0, "error": ""}
    try:
        f = open_text(csv_path)
    except FileNotFoundError:
        report["error"] = "file not found"
        return report

    try:
        with f:
            reader = csv.DictReader(f)
            header = reader.fieldnames or []
            col = {ours: next((n for n in options if n in header), None)
                   for ours, options in COLUMN_NAMES.items()}
            missing = [c for c in REQUIRED if col[c] is None]
            if missing:
                report["error"] = f"missing column(s) {missing}; the file has {header}"
                return report
            rows = []
            for row in reader:
                report["rows_read"] += 1
                rows.append((row[col["location_id"]],
                             row[col["location"]] if col["location"] else "",
                             row[col["datetime"]], row[col["parameter"]],
                             row[col["units"]], row[col["value"]], report["file"]))
    except (UnicodeDecodeError, OSError, csv.Error) as e:
        report["error"] = f"could not read the file: {e}"
        return report

    folder = os.path.dirname(db_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        conn.execute(SCHEMA)
        before = conn.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
        # "?" placeholders: values never become part of the SQL text (no SQL injection)
        conn.executemany(
            "INSERT OR IGNORE INTO measurements "
            "(location_id, location, datetime, parameter, units, value, source_file) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
        conn.commit()                                  # one transaction: all or nothing
        after = conn.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
        report["inserted"] = after - before
        report["duplicates_ignored"] = report["rows_read"] - report["inserted"]
    except sqlite3.Error as e:
        conn.rollback()
        report["error"] = f"database error: {e}"
    finally:
        conn.close()
    return report

# ---------------------------------------------------------------------------
ARCHIVE_URL = (os.environ.get("OPENAQ_ARCHIVE_URL", "https://openaq-data-archive.s3.amazonaws.com")
               + "/records/csv.gz/locationid={id}/year={d:%Y}/month={d:%m}/location-{id}-{d:%Y%m%d}.csv.gz")
ARCHIVE_FOLDER = os.path.join("data", "archive")
START_DATES = {"2161292": date(2024, 1, 29), "2161306": date(2024, 1, 29), "4946812": date(2025, 7, 3)}
RECHECK_DAYS = 5          # files this recent are downloaded again: OpenAQ may still be adding them

# Website security certificates: use the up-to-date list that comes with Streamlit 
try:
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = ssl.create_default_context()


def download_day(loc_id, day):
    """Download one station-day file. Returns (path, "") if it worked, (None, "missing") if OpenAQ
    has no file for that day, or (None, reason) for any other problem."""
    path = os.path.join(ARCHIVE_FOLDER, f"location-{loc_id}-{day:%Y%m%d}.csv.gz")
    try:
        with urllib.request.urlopen(ARCHIVE_URL.format(id=loc_id, d=day), timeout=30,
                                    context=SSL_CONTEXT) as response, open(path + ".part", "wb") as f:
            f.write(response.read())
        os.replace(path + ".part", path)       # only a complete download gets the real name
        return path, ""
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None, "missing"             # no file for that day: not written yet, or station offline
        return None, f"OpenAQ answered with error {e.code}"
    except (urllib.error.URLError, OSError) as e:
        return None, str(getattr(e, "reason", e))   # e.g. no internet, or a certificate problem


def fetch_archive(days=30, db_path=DB_PATH, progress=None):
    """Download the daily files for the last `days` days and import them into the database.
    Files already downloaded are skipped, so later updates are quick. No API key needed.
    Returns a report dictionary like import_csv()."""
    report = {"file": "OpenAQ archive", "rows_read": 0, "inserted": 0, "duplicates_ignored": 0,
              "error": "", "files": 0, "missing": 0}
    os.makedirs(ARCHIVE_FOLDER, exist_ok=True)
    today = datetime.now(HANOI).date()
    jobs = []
    for loc_id, first_day in START_DATES.items():
        day = max(today - timedelta(days=days), first_day)
        while day <= today:
            path = os.path.join(ARCHIVE_FOLDER, f"location-{loc_id}-{day:%Y%m%d}.csv.gz")
            if not os.path.exists(path) or (today - day).days < RECHECK_DAYS:
                jobs.append((loc_id, day))
            day += timedelta(days=1)

    if progress:
        progress(f"Downloading up to {len(jobs)} daily files from OpenAQ...")
    with ThreadPoolExecutor(max_workers=8) as pool:            # 8 downloads at a time
        results = list(pool.map(lambda job: download_day(*job), jobs))

    problems = []
    for path, problem in results:
        if path:
            rep = import_csv(path, db_path)                     # same import as uploaded files
            for k in ("rows_read", "inserted", "duplicates_ignored"):
                report[k] += rep[k]
            report["files"] += 1
        elif problem == "missing":
            report["missing"] += 1
        else:
            problems.append(problem)

    have_data = report["files"] > 0 or any(
        n.endswith(".csv.gz") for n in os.listdir(ARCHIVE_FOLDER))   # earlier downloads count too
    if problems and not report["files"]:
        report["error"] = f"could not reach the OpenAQ archive ({problems[0]})"
        if "CERTIFICATE" in problems[0].upper():
            report["error"] += (". This is a certificate problem on this computer. On a Mac, open the "
                                "Python folder in Applications and run 'Install Certificates.command'.")
    elif not have_data and jobs:
        example = ARCHIVE_URL.format(id=jobs[0][0], d=jobs[0][1])
        report["error"] = f"OpenAQ had no files for these days (checked {len(jobs)}, e.g. {example})"
    return report

# ---------------------------------------------------------------------------

API_URL = os.environ.get("OPENAQ_API_URL", "https://api.openaq.org/v3")
API_FOLDER = os.path.join("data", "api")
SECRETS_FILE = os.path.join(".streamlit", "secrets.toml")
RECENT_DAYS = 4           # the archive's 3-day gap, plus one day to be safe
API_PAGE_SIZE = 1000      # measurements per call; a 5-minute station needs 2 calls for 4 days
API_MAX_PAGES = 10        # safety stop


def get_api_key():
    """The key from the OPENAQ_API_KEY environment variable, or from the line
    OPENAQ_API_KEY = "..." in .streamlit/secrets.toml. "" if there is none."""
    key = os.environ.get("OPENAQ_API_KEY", "").strip()
    if key:
        return key
    try:
        with open(SECRETS_FILE, encoding="utf-8") as f:
            for line in f:
                name, sep, value = line.partition("=")
                if sep and name.strip() == "OPENAQ_API_KEY":
                    return value.strip().strip('"').strip("'")
    except OSError:
        pass
    return ""


def api_get(path, key, params=None):
    """One call to the OpenAQ API. Returns (answer as a dictionary, "") or (None, reason)."""
    url = API_URL + path + ("?" + urllib.parse.urlencode(params) if params else "")
    request = urllib.request.Request(url, headers={"X-API-Key": key, "Accept": "application/json"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(request, timeout=30, context=SSL_CONTEXT) as response:
                return json.load(response), ""
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt == 0:     # too many calls this minute: wait, then try once more
                wait = e.headers.get("x-ratelimit-reset", "60")
                time.sleep(min(int(wait) if wait.isdigit() else 60, 60))
                continue
            if e.code in (401, 403):
                return None, "OpenAQ did not accept the API key - check OPENAQ_API_KEY in .streamlit/secrets.toml"
            if e.code == 429:
                return None, "OpenAQ says there were too many requests - try again in a minute"
            return None, f"OpenAQ API answered with error {e.code}"
        except (urllib.error.URLError, OSError, ValueError) as e:
            return None, str(getattr(e, "reason", e))     # e.g. no internet


def fetch_recent(db_path=DB_PATH, progress=None, key=None, days=RECENT_DAYS):
    """Get the last `days` days of measurements from the OpenAQ API and import them.
    Returns a report like import_csv(), plus "skipped" (no key) and "newest" (Hanoi time)."""
    report = {"file": "OpenAQ API", "rows_read": 0, "inserted": 0, "duplicates_ignored": 0,
              "error": "", "skipped": False, "newest": None}
    key = get_api_key() if key is None else key
    if not key:
        report["skipped"] = True               # no key: the archive alone is used, as before
        return report

    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    os.makedirs(API_FOLDER, exist_ok=True)
    problems = []
    for loc_id, name in STATIONS.items():
        if progress:
            progress(f"Getting the newest hours for {name}...")
        answer, problem = api_get(f"/locations/{loc_id}/sensors", key)   # which sensors this station has
        if problem:
            problems.append(problem)
            if "API key" in problem:
                break                          # a wrong key fails everywhere: stop asking
            continue
        rows = []
        for sensor in answer.get("results", []):
            param = sensor["parameter"]["name"].lower()
            if param not in MAX_VALUE:
                continue
            for page in range(1, API_MAX_PAGES + 1):
                answer, problem = api_get(f"/sensors/{sensor['id']}/measurements", key,
                                          {"datetime_from": since, "limit": API_PAGE_SIZE, "page": page})
                if problem:
                    problems.append(problem)
                    break
                results = answer.get("results", [])
                for m in results:
                    # The archive stamps each measurement with the END of its period, in local time
                    when = ((m.get("period") or {}).get("datetimeTo") or {}).get("local", "")
                    rows.append([loc_id, sensor["id"], name, when, param,
                                 sensor["parameter"]["units"], m.get("value")])
                if len(results) < API_PAGE_SIZE:
                    break                      # last page
        if rows:
            path = os.path.join(API_FOLDER, f"api-{loc_id}.csv")
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["location_id", "sensors_id", "location", "datetime", "parameter", "units", "value"])
                w.writerows(rows)
            rep = import_csv(path, db_path)    # same import as every file: duplicates are ignored
            for k in ("rows_read", "inserted", "duplicates_ignored"):
                report[k] += rep[k]
            times = [t for t in (parse_iso_datetime(r[3]) for r in rows) if t]
            if times:
                newest = max(times).astimezone(HANOI)
                report["newest"] = max(report["newest"] or newest, newest)

    if problems and not report["rows_read"]:
        report["error"] = problems[0]
    return report

def parse_iso_datetime(text):
    """A time-zone-aware datetime, or None if the text is not ISO with an offset."""
    try:
        t = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


class DataLoader:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self.last_id = 0       # bookmark: highest database row already loaded
        self.hours = {}        # (station, hour) -> Reading, kept between loads
        self.sums = {}         # (station, hour, pollutant) -> (total, count), for hourly averages
        self.seen = set()      # (station, exact time, pollutant) already counted

    # Step 1 - Connect
    def connect(self, report):
        if not os.path.exists(self.db_path):
            report["error"] = "no database yet - import a CSV first"
            return None
        return sqlite3.connect(self.db_path)

    # Step 2 - Query: only rows not loaded before, in the order they were stored
    def query(self, conn):
        return conn.execute(
            "SELECT id, location_id, location, datetime, parameter, units, value "
            "FROM measurements WHERE id > ? ORDER BY id", (self.last_id,))

    # Step 3 - Validate one row: (reason, None) if bad, (None, clean values) if good
    def validate(self, row):
        _, loc, _, dt, param, units, value = row
        loc, param = (loc or "").strip(), (param or "").strip().lower()
        if loc not in STATIONS:
            return ("unknown_location", None)
        if param not in MAX_VALUE:
            return ("unknown_parameter", None)
        if (units or "").strip() not in ACCEPTED_UNITS:
            return ("wrong_units", None)
        try:
            v = float(value)
        except (TypeError, ValueError):
            return ("non_numeric_value", None)
        if math.isnan(v) or v < 0:
            return ("negative_or_missing", None)       # OpenAQ uses -999 for missing
        if v > MAX_VALUE[param]:
            return ("out_of_range", None)
        t = parse_iso_datetime(dt or "")
        if t is None:
            return ("bad_datetime", None)
        return (None, (loc, t.astimezone(HANOI), param, v))   # 17:00 UTC = 00:00 next day in Hanoi

    # Step 4 - Build: merge each station-hour's rows into one Reading.
    # Some stations report every 5 minutes, so all values within the same hour
    # are averaged: a Reading is always ONE hour, whatever the station's rhythm.
    def build(self, clean_rows):
        new_readings = []
        for loc, t_local, param, value in clean_rows:
            hour = t_local.replace(minute=0, second=0, microsecond=0)   # 08:05 -> 08:00
            key = (loc, hour)
            if key not in self.hours:
                self.hours[key] = Reading(loc, STATIONS[loc], hour)
                new_readings.append(self.hours[key])
            total, n = self.sums.get((loc, hour, param), (0.0, 0))
            total, n = total + value, n + 1
            self.sums[(loc, hour, param)] = (total, n)
            setattr(self.hours[key], param, total / n)  # e.g. reading.pm25 = hourly average
        return new_readings

    def load_new(self):
        """All four steps. Returns (new readings, report dictionary)."""
        report = {"rows_read": 0, "accepted": 0, "readings_built": 0, "rejected": {}, "error": ""}
        clean = []
        conn = self.connect(report)
        if conn is None:
            return [], report
        try:
            for row in self.query(conn):
                report["rows_read"] += 1
                self.last_id = row[0]                  # bad rows are not read again
                reason, item = self.validate(row)
                if reason is None:
                    loc, t, param, _ = item
                    if (loc, t, param) in self.seen:   # same measurement from the archive AND the API,
                        reason = "same_measurement_twice"  # written differently: count it only once
                    else:
                        self.seen.add((loc, t, param))
                if reason:
                    report["rejected"][reason] = report["rejected"].get(reason, 0) + 1
                else:
                    clean.append(item)
        except sqlite3.Error as e:
            report["error"] = f"database error: {e}"
        finally:
            conn.close()
        readings = self.build(clean)
        report["accepted"], report["readings_built"] = len(clean), len(readings)
        return readings, report

    def save_csv(self, readings, path):
        """Export readings to CSV, one row per station-hour."""
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["location_id", "location", "datetime", "pm25", "pm10", "no2", "o3", "co", "so2"])
                for r in readings:
                    w.writerow([r.location_id, r.location, r.time_local.isoformat(),
                                r.pm25, r.pm10, r.no2, r.o3, r.co, r.so2])
            return True
        except OSError:
            return False
