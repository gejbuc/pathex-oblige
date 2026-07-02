"""
models.py — First-class tournament state for the 2026 World Cup.

`TournamentState` is the single carrier of all mutable tournament data.
The engine, API, and CLI all receive it as an argument — nothing reads
disk or DB at resolution time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple


@dataclass
class TeamStanding:
    """Current group-stage standing for one team."""

    name: str
    group: str
    position: int          # 1–4, current position in the group
    played: int = 0
    wins: int = 0
    draws: int = 0
    losses: int = 0
    goals_for: int = 0
    goals_against: int = 0
    points: int = 0

    @property
    def goal_difference(self) -> int:
        return self.goals_for - self.goals_against

    def is_eliminated(self) -> bool:
        """Mathematically eliminated: 4th place with ≤3 matches to play
        and too few points to reach 3rd even with all wins.

        Conservative check — the engine's is_team_alive() does the full
        analysis; this is a quick flag set during DB load.
        """
        return self.position == 4 and self.played == 3


@dataclass
class MatchResult:
    """Result of a single played match."""

    match_id: int
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    played_at: Optional[datetime] = None  # UTC
    winner_override: Optional[str] = None  # set for extra-time / penalty winners

    @property
    def winner(self) -> Optional[str]:
        if self.winner_override is not None:
            return self.winner_override
        if self.home_score > self.away_score:
            return self.home_team
        if self.away_score > self.home_score:
            return self.away_team
        return None  # draw

    @property
    def loser(self) -> Optional[str]:
        w = self.winner
        if w is None:
            return None
        return self.away_team if w == self.home_team else self.home_team

    def score_line(self) -> str:
        line = f"{self.home_team} {self.home_score}–{self.away_score} {self.away_team}"
        if self.winner_override is not None and self.home_score == self.away_score:
            line += " (pens)"
        return line


@dataclass
class TournamentState:
    """
    Complete, point-in-time snapshot of the 2026 World Cup group stage.

    Passed as input to all engine methods — the engine never reads disk.
    Created by db.load_latest_state() or db.bootstrap_state().

    Fields
    ------
    snapshot_id     : DB row id of this snapshot (0 = bootstrap / not persisted)
    fetched_at      : UTC timestamp of the data pull that produced this state
    source          : human-readable data source label, e.g. "espn" or "bootstrap"
    standings       : seed → TeamStanding, e.g. {"1A": TeamStanding(...), ...}
    results         : match_id → MatchResult for every played group match
    groups          : group letter → ordered list of team names (by current position)
    team_aliases    : canonical name → list of aliases (from bootstrap JSON)
    wildcard_combos : number of viable 3rd-place combinations remaining
                      (None = not yet computed / pre-group-stage)
    is_live         : True when at least one group match has been played
    """

    snapshot_id: int = 0
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    source: str = "bootstrap"

    # group letter → [team names in current standing order, 1st at index 0]
    groups: Dict[str, List[str]] = field(default_factory=dict)

    # team aliases: canonical name → list of alternate names
    team_aliases: Dict[str, List[str]] = field(default_factory=dict)

    # seed (e.g. "1A") → TeamStanding
    standings: Dict[str, TeamStanding] = field(default_factory=dict)

    # group-stage match_id → MatchResult (only played matches present)
    results: Dict[int, MatchResult] = field(default_factory=dict)

    # precomputed: number of valid 8-of-12 wildcard combos still possible
    wildcard_combos_remaining: Optional[int] = None

    @property
    def is_live(self) -> bool:
        """True when at least one group match result is available."""
        return len(self.results) > 0

    def age_seconds(self) -> float:
        """Seconds since this snapshot was fetched."""
        return (datetime.now(timezone.utc) - self.fetched_at).total_seconds()

    def age_display(self) -> str:
        """Human-friendly staleness string, e.g. '3 minutes ago'."""
        secs = self.age_seconds()
        if secs < 90:
            return f"{int(secs)} seconds ago"
        mins = secs / 60
        if mins < 90:
            return f"{int(mins)} minutes ago"
        hours = mins / 60
        if hours < 36:
            return f"{hours:.1f} hours ago"
        return f"{hours / 24:.1f} days ago"

    # ── Convenience lookups ──────────────────────────────────────────────────

    def seed_to_team(self, seed: str) -> Optional[str]:
        """Return canonical team name for a seed like '2K'."""
        try:
            pos = int(seed[0])
            group = seed[1].upper()
        except (IndexError, ValueError):
            return None
        teams = self.groups.get(group, [])
        if 1 <= pos <= len(teams):
            return teams[pos - 1]
        return None

    def team_to_seed(self, name_or_alias: str) -> Optional[str]:
        """Return seed for a team name or alias, case-insensitive."""
        normalized = name_or_alias.strip().lower()
        # Build reverse alias map on the fly (small dataset, fast enough)
        for canonical, aliases in self.team_aliases.items():
            if normalized in (a.lower() for a in [canonical] + aliases):
                name_or_alias = canonical
                break
        for group, teams in self.groups.items():
            for pos, team in enumerate(teams):
                if team.lower() == name_or_alias.strip().lower():
                    return f"{pos + 1}{group}"
        return None

    def standing_for(self, team: str) -> Optional[TeamStanding]:
        """Return the TeamStanding for a canonical team name."""
        for s in self.standings.values():
            if s.name == team:
                return s
        return None

    def result_for_teams(
        self, team_a: str, team_b: str
    ) -> Optional[MatchResult]:
        """Find a played result involving both teams (either order)."""
        for r in self.results.values():
            pair = {r.home_team, r.away_team}
            if pair == {team_a, team_b}:
                return r
        return None
