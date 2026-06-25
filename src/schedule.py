"""
schedule.py — Official FIFA 2026 knockout stage match schedule.

Match numbers 73–104 are strictly fixed by FIFA.
Each entry carries: slot pair, host city, date, region, and stage name.
"""

from typing import Dict


def load_fixed_matches() -> Dict[int, Dict]:
    return {
        # ── Round of 32 ────────────────────────────────────────────────────
        73:  {"slots": ("2A", "2B"),       "city": "Los Angeles",         "date": "June 28", "region": "West",    "stage": "Round of 32"},
        74:  {"slots": ("1E", "3_ABCDF"),  "city": "Boston",              "date": "June 29", "region": "East",    "stage": "Round of 32"},
        75:  {"slots": ("1F", "2C"),       "city": "Monterrey",           "date": "June 29", "region": "Central", "stage": "Round of 32"},
        76:  {"slots": ("1C", "2F"),       "city": "Houston",             "date": "June 29", "region": "Central", "stage": "Round of 32"},
        77:  {"slots": ("1I", "3_CDFGH"),  "city": "New York/New Jersey", "date": "June 30", "region": "East",    "stage": "Round of 32"},
        78:  {"slots": ("2E", "2I"),       "city": "Dallas",              "date": "June 30", "region": "Central", "stage": "Round of 32"},
        79:  {"slots": ("1A", "3_CEFHI"),  "city": "Mexico City",         "date": "June 30", "region": "Central", "stage": "Round of 32"},
        80:  {"slots": ("1L", "3_EHIJK"),  "city": "Atlanta",             "date": "July 1",  "region": "East",    "stage": "Round of 32"},
        81:  {"slots": ("1D", "3_BEFIJ"),  "city": "San Francisco",       "date": "July 1",  "region": "West",    "stage": "Round of 32"},
        82:  {"slots": ("1G", "3_AEHIJ"),  "city": "Seattle",             "date": "July 1",  "region": "West",    "stage": "Round of 32"},
        83:  {"slots": ("2K", "2L"),       "city": "Toronto",             "date": "July 2",  "region": "East",    "stage": "Round of 32"},
        84:  {"slots": ("1H", "2J"),       "city": "Los Angeles",         "date": "July 2",  "region": "West",    "stage": "Round of 32"},
        85:  {"slots": ("1B", "3_EFGIJ"),  "city": "Vancouver",           "date": "July 2",  "region": "West",    "stage": "Round of 32"},
        86:  {"slots": ("1J", "2H"),       "city": "Miami",               "date": "July 3",  "region": "East",    "stage": "Round of 32"},
        87:  {"slots": ("1K", "3_DEIJL"),  "city": "Kansas City",         "date": "July 3",  "region": "Central", "stage": "Round of 32"},
        88:  {"slots": ("2D", "2G"),       "city": "Dallas",              "date": "July 3",  "region": "Central", "stage": "Round of 32"},
        # ── Round of 16 ────────────────────────────────────────────────────
        89:  {"slots": ("W74", "W77"),     "city": "Philadelphia",        "date": "July 4",  "region": "East",    "stage": "Round of 16"},
        90:  {"slots": ("W73", "W75"),     "city": "Houston",             "date": "July 4",  "region": "Central", "stage": "Round of 16"},
        91:  {"slots": ("W76", "W78"),     "city": "New York/New Jersey", "date": "July 5",  "region": "East",    "stage": "Round of 16"},
        92:  {"slots": ("W79", "W80"),     "city": "Mexico City",         "date": "July 5",  "region": "Central", "stage": "Round of 16"},
        93:  {"slots": ("W83", "W84"),     "city": "Dallas",              "date": "July 6",  "region": "Central", "stage": "Round of 16"},
        94:  {"slots": ("W81", "W82"),     "city": "Seattle",             "date": "July 6",  "region": "West",    "stage": "Round of 16"},
        95:  {"slots": ("W86", "W88"),     "city": "Atlanta",             "date": "July 7",  "region": "East",    "stage": "Round of 16"},
        96:  {"slots": ("W85", "W87"),     "city": "Vancouver",           "date": "July 7",  "region": "West",    "stage": "Round of 16"},
        # ── Quarter-finals ─────────────────────────────────────────────────
        97:  {"slots": ("W89", "W90"),     "city": "Boston",              "date": "July 9",  "region": "East",    "stage": "Quarter-final"},
        98:  {"slots": ("W93", "W94"),     "city": "Los Angeles",         "date": "July 10", "region": "West",    "stage": "Quarter-final"},
        99:  {"slots": ("W91", "W92"),     "city": "Miami",               "date": "July 11", "region": "East",    "stage": "Quarter-final"},
        100: {"slots": ("W95", "W96"),     "city": "Kansas City",         "date": "July 11", "region": "Central", "stage": "Quarter-final"},
        # ── Semi-finals ────────────────────────────────────────────────────
        101: {"slots": ("W97", "W98"),     "city": "Dallas",              "date": "July 14", "region": "Central", "stage": "Semi-final"},
        102: {"slots": ("W99", "W100"),    "city": "Atlanta",             "date": "July 15", "region": "East",    "stage": "Semi-final"},
        # ── Third-place play-off & Final ───────────────────────────────────
        103: {"slots": ("L101", "L102"),   "city": "Miami",               "date": "July 18", "region": "East",    "stage": "Third-place play-off"},
        104: {"slots": ("W101", "W102"),   "city": "New York/New Jersey", "date": "July 19", "region": "East",    "stage": "Final"},
    }
