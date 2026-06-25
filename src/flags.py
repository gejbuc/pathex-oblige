"""
flags.py — Country flag emoji lookup and round display metadata.
"""

from typing import Dict, Tuple


def get_flag(country: str) -> str:
    """Return the flag emoji for a given country name."""
    FLAGS: Dict[str, str] = {
        "Mexico": "🇲🇽", "Korea Republic": "🇰🇷", "Czech Republic": "🇨🇿",
        "South Africa": "🇿🇦", "Canada": "🇨🇦", "Switzerland": "🇨🇭",
        "Bosnia and Herzegovina": "🇧🇦", "Qatar": "🇶🇦", "Brazil": "🇧🇷",
        "Morocco": "🇲🇦", "Scotland": "🏴󠁧󠁢󠁳󠁣󠁴󠁿", "Haiti": "🇭🇹",
        "USA": "🇺🇸", "Australia": "🇦🇺", "Paraguay": "🇵🇾", "Türkiye": "🇹🇷",
        "Germany": "🇩🇪", "Côte d'Ivoire": "🇨🇮", "Ecuador": "🇪🇨",
        "Curaçao": "🇨🇼", "Netherlands": "🇳🇱", "Japan": "🇯🇵",
        "Sweden": "🇸🇪", "Tunisia": "🇹🇳", "Egypt": "🇪🇬", "IR Iran": "🇮🇷",
        "Belgium": "🇧🇪", "New Zealand": "🇳🇿", "Spain": "🇪🇸",
        "Uruguay": "🇺🇾", "Cape Verde": "🇨🇻", "Saudi Arabia": "🇸🇦",
        "France": "🇫🇷", "Norway": "🇳🇴", "Senegal": "🇸🇳", "Iraq": "🇮🇶",
        "Argentina": "🇦🇷", "Austria": "🇦🇹", "Algeria": "🇩🇿",
        "Jordan": "🇯🇴", "Colombia": "🇨🇴", "Portugal": "🇵🇹",
        "DR Congo": "🇨🇩", "Uzbekistan": "🇺🇿", "England": "🏴󠁧󠁢󠁥󠁮󠁧󠁿",
        "Ghana": "🇬🇭", "Croatia": "🇭🇷", "Panama": "🇵🇦",
    }
    return FLAGS.get(country, "🏳")


# Round display names and emojis — (short label, emoji)
ROUND_STYLE: Dict[str, Tuple[str, str]] = {
    "Round of 32":          ("R32 ", "⚔️ "),
    "Round of 16":          ("R16 ", "🔥 "),
    "Quarter-final":        ("QF  ", "💥 "),
    "Semi-final":           ("SF  ", "⚡ "),
    "Final":                ("FINAL", "🏆 "),
    "Third-place play-off": ("3RD ", "🥉 "),
}
