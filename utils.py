import math
from datetime import datetime, time, timedelta


# TIA-598 stjandard 12 kalar
FIBER_COLORS = ["Blue", "Orange", "Green", "Brown", "Slate", "White",
                "Red", "Black", "Yellow", "Violet", "Rose", "Aqua"]

COLOR_HEX = {
    "Blue": "#1e63ff", "Orange": "#ff8c1a", "Green": "#1fa84f",
    "Brown": "#8b5a2b", "Slate": "#708090", "White": "#f5f5f5",
    "Red": "#e53935", "Black": "#222222", "Yellow": "#f4d21f",
    "Violet": "#8e44ad", "Rose": "#ff7eb6", "Aqua": "#18c7c7",
}

TJ_TYPES = ["2", "4", "6", "8", "bamboo"]
SPLITTERS = ["none", "1:2", "1:4", "1:8", "1:16", "1:32", "1:64"]
CORE_COUNTS = [1, 2, 4, 6, 12, 24]
PATCH_CORD_OPTIONS = ["0.5", "1", "2", "3", "4"]
ROLES = ["technician", "admin", "root"]


def color_of(core_no):
    return FIBER_COLORS[(core_no - 1) % 12]


def tube_of(core_no):
    return (core_no - 1) // 12 + 1

def splitter_ports(splitter):
    """'1:8' -> 8, 'none' -> 0"""
    try:
        return int(str(splitter).split(":")[1])
    except (IndexError, ValueError):
        return 0


def local_today(offset_hours):
    return (datetime.utcnow() + timedelta(hours=offset_hours)).date()


def today_start_utc(offset_hours):
    d = local_today(offset_hours)
    return datetime.combine(d, time.min) - timedelta(hours=offset_hours)


def utc_bounds(start, end, offset_hours):
    """sthanij tarikh-simake UTC Timee rupantr (end sh)"""
    s = datetime.combine(start, time.min) - timedelta(hours=offset_hours)
    e = datetime.combine(end + timedelta(days=1), time.min) - timedelta(hours=offset_hours)
    return s, e

def meters(lat1, lng1, lat2, lng2):
    """Calculate distance between two points in meters."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(a))


