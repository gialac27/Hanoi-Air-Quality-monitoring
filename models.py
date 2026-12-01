"""
models.py - Data structures layer: the program's records.

Reading : one station at one hour. The only record type; all readings are kept
          in one list, list[Reading].
Alert   : one dangerous station-day, stored on the alert Stack.
get_key : reads a field from a Reading OR a dictionary, so the sorting and
          searching code works on both.
"""
from datetime import datetime

POLLUTANTS = ("pm25", "pm10", "no2", "o3", "co", "so2")


class Reading:
    """One station at one hour."""

    def __init__(self, location_id, location, time_local):
        self.location_id = location_id
        self.location = location
        self.time_local = time_local                  # Hanoi time
        self.date = time_local.strftime("%Y-%m-%d")   # text dates sort in date order
        self.hour = time_local.hour
        # Filled in by DataLoader.build(); None = not reported that hour
        self.pm25 = self.pm10 = self.no2 = self.o3 = self.co = self.so2 = None

    def as_row(self):
        """A dictionary for showing in a table."""
        row = {"station": self.location, "date": self.date, "hour": self.hour}
        for p in POLLUTANTS:
            row[p] = getattr(self, p)
        return row

    def __repr__(self):
        return (f"{self.location_id} {self.date} {self.hour:02d}:00 "
                f"PM2.5={self.pm25} PM10={self.pm10}")


class Alert:
    """One dangerous station-day."""

    def __init__(self, location_id, location, date, aqi, main_pollutant, category):
        self.location_id, self.location, self.date = location_id, location, date
        self.aqi, self.main_pollutant, self.category = aqi, main_pollutant, category
        self.raised_at = datetime.now()

    def as_row(self):
        return {"date": self.date, "station": self.location, "AQI": self.aqi,
                "category": self.category, "main pollutant": self.main_pollutant}

    def __repr__(self):
        return f"[{self.category}] {self.location} on {self.date}: AQI {self.aqi} ({self.main_pollutant})"


def get_key(item, key):
    """Read a field from a Reading object or a dictionary."""
    if isinstance(item, dict):
        return item[key]
    return getattr(item, key)
