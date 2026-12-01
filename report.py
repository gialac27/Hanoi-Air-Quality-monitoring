"""
report.py - Application logic: daily AQI and reports.

AQI method: US EPA, 40 CFR Part 58 Appendix G (breakpoints revised May 2024).
  1. 24-hour average of PM2.5 and PM10 (a day needs at least 18 hours of data).
  2. Truncate PM2.5 to 1 decimal place and PM10 to a whole number.
  3. AQI = (I_high - I_low) / (C_high - C_low) * (C - C_low) + I_low, rounded.
  4. The day's AQI is the higher of the PM2.5 and PM10 scores.
"""
import math

from sorting import quick_sort

# (concentration low, concentration high, AQI low, AQI high)
PM25_TABLE = [(0.0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
              (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)]
PM10_TABLE = [(0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150),
              (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)]
MIN_HOURS_PER_DAY = 18
CATEGORIES = ["Good", "Moderate", "Unhealthy for Sensitive Groups", "Unhealthy",
              "Very Unhealthy", "Hazardous", "Incomplete"]


def truncate(x, places):
    """Cut off (not round). The tiny 1e-9 stops 30.399999... becoming 30.3."""
    f = 10 ** places
    return math.floor(x * f + 1e-9) / f


def round_half_up(x):
    """Python's round(2.5) gives 2; the AQI rules need 3."""
    return math.floor(x + 0.5)


def sub_index(concentration, table, places):
    if concentration is None:
        return None
    c = truncate(concentration, places)
    for c_lo, c_hi, i_lo, i_hi in table:
        if c_lo <= c <= c_hi:
            return round_half_up((i_hi - i_lo) / (c_hi - c_lo) * (c - c_lo) + i_lo)
    c_lo, c_hi, i_lo, i_hi = table[-1]          # above the table: extend the last band
    return round_half_up((i_hi - i_lo) / (c_hi - c_lo) * (c - c_lo) + i_lo)


def category(aqi):
    if aqi is None: return "Incomplete"
    if aqi <= 50:   return "Good"
    if aqi <= 100:  return "Moderate"
    if aqi <= 150:  return "Unhealthy for Sensitive Groups"
    if aqi <= 200:  return "Unhealthy"
    if aqi <= 300:  return "Very Unhealthy"
    return "Hazardous"


class Report:
    @staticmethod
    def daily_summaries(readings, min_hours=MIN_HOURS_PER_DAY):
        """One summary per station per day, in one pass over the readings. O(H).
        min_hours=1 gives a "so far" score for a day that is still going on."""
        days = {}
        for r in readings:
            k = (r.location_id, r.date)
            if k not in days:
                days[k] = {"name": r.location, "pm25_sum": 0.0, "pm25_n": 0, "pm10_sum": 0.0, "pm10_n": 0}
            d = days[k]
            if r.pm25 is not None:
                d["pm25_sum"] += r.pm25; d["pm25_n"] += 1
            if r.pm10 is not None:
                d["pm10_sum"] += r.pm10; d["pm10_n"] += 1

        result = []
        for (loc, day), d in days.items():
            pm25 = d["pm25_sum"] / d["pm25_n"] if d["pm25_n"] >= min_hours else None
            pm10 = d["pm10_sum"] / d["pm10_n"] if d["pm10_n"] >= min_hours else None
            a25, a10 = sub_index(pm25, PM25_TABLE, 1), sub_index(pm10, PM10_TABLE, 0)
            scores = [a for a in (a25, a10) if a is not None]
            aqi = max(scores) if scores else None
            main = "-" if aqi is None else ("PM2.5" if aqi == a25 else "PM10")
            result.append({"location_id": loc, "location": d["name"], "date": day,
                           "hours": max(d["pm25_n"], d["pm10_n"]),
                           "pm25_mean": pm25, "pm10_mean": pm10,
                           "aqi": aqi, "main_pollutant": main, "category": category(aqi)})
        return result
    
    @staticmethod
    def hour_score(r):
        """The AQI formula applied to ONE hour: a rough guide only (the official AQI is a day average)."""
        scores = [a for a in (sub_index(r.pm25, PM25_TABLE, 1), sub_index(r.pm10, PM10_TABLE, 0))
                  if a is not None]
        return max(scores) if scores else None

    @staticmethod
    def top_5(daily):
        """The five worst station-days."""
        return quick_sort(daily, "aqi", descending=True)[:5]     # incomplete days sort last

    @staticmethod
    def worst_day(daily):
        """Day with the highest average AQI across stations. Ties: earliest date."""
        by_date = {}
        for d in daily:
            if d["aqi"] is not None:
                total, n = by_date.get(d["date"], (0, 0))
                by_date[d["date"]] = (total + d["aqi"], n + 1)
        best = None
        for day, (total, n) in by_date.items():
            mean = total / n
            if best is None or mean > best["mean"] or (mean == best["mean"] and day < best["date"]):
                best = {"date": day, "mean": mean, "stations": n}
        return best

    @staticmethod
    def rank_stations(daily):
        """All stations ranked by average daily AQI (complete days only)."""
        totals = {}
        for d in daily:
            if d["aqi"] is not None:
                name, total, n = totals.get(d["location_id"], (d["location"], 0, 0))
                totals[d["location_id"]] = (name, total + d["aqi"], n + 1)
        rows = [{"location": name, "mean_aqi": total / n, "days": n} for name, total, n in totals.values()]
        return quick_sort(rows, "mean_aqi", descending=True)

    @staticmethod
    def category_counts(daily):
        """Days in each AQI category, per station."""
        counts = {}
        for d in daily:
            station = counts.setdefault(d["location"], {})
            station[d["category"]] = station.get(d["category"], 0) + 1
        return counts
