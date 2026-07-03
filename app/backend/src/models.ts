export class TeamStanding {
  constructor(
    public name: string,
    public group: string,
    public position: number,
    public played: number = 0,
    public wins: number = 0,
    public draws: number = 0,
    public losses: number = 0,
    public goalsFor: number = 0,
    public goalsAgainst: number = 0,
    public points: number = 0
  ) {}

  get goalDifference(): number {
    return this.goalsFor - this.goalsAgainst;
  }

  isEliminated(): boolean {
    return this.position === 4 && this.played === 3;
  }
}

export class MatchResult {
  constructor(
    public matchId: number,
    public homeTeam: string,
    public awayTeam: string,
    public homeScore: number,
    public awayScore: number,
    public playedAt: Date | null = null,
    public winnerOverride: string | null = null
  ) {}

  get winner(): string | null {
    if (this.winnerOverride !== null) return this.winnerOverride;
    if (this.homeScore > this.awayScore) return this.homeTeam;
    if (this.awayScore > this.homeScore) return this.awayTeam;
    return null; // draw
  }

  get loser(): string | null {
    const w = this.winner;
    if (w === null) return null;
    return w === this.homeTeam ? this.awayTeam : this.homeTeam;
  }

  scoreLine(): string {
    let line = `${this.homeTeam} ${this.homeScore}–${this.awayScore} ${this.awayTeam}`;
    if (this.winnerOverride !== null && this.homeScore === this.awayScore) {
      line += " (pens)";
    }
    return line;
  }
}

export class TournamentState {
  snapshotId: number = 0;
  fetchedAt: Date = new Date();
  source: string = "bootstrap";
  groups: Record<string, string[]> = {};
  teamAliases: Record<string, string[]> = {};
  standings: Record<string, TeamStanding> = {};
  results: Record<number, MatchResult> = {};
  wildcardCombosRemaining: number | null = null;

  get isLive(): boolean {
    return Object.keys(this.results).length > 0;
  }

  ageSeconds(): number {
    return (new Date().getTime() - this.fetchedAt.getTime()) / 1000;
  }

  ageDisplay(): string {
    const secs = this.ageSeconds();
    if (secs < 90) return `${Math.floor(secs)} seconds ago`;
    const mins = secs / 60;
    if (mins < 90) return `${Math.floor(mins)} minutes ago`;
    const hours = mins / 60;
    if (hours < 36) return `${hours.toFixed(1)} hours ago`;
    return `${(hours / 24).toFixed(1)} days ago`;
  }

  seedToTeam(seed: string): string | null {
    try {
      const pos = parseInt(seed[0]);
      if (isNaN(pos)) return null;
      const group = seed.substring(1).toUpperCase();
      const teams = this.groups[group] || [];
      if (pos >= 1 && pos <= teams.length) {
        return teams[pos - 1];
      }
      return null;
    } catch {
      return null;
    }
  }

  teamToSeed(nameOrAlias: string): string | null {
    const normalized = nameOrAlias.trim().toLowerCase();
    
    // Check aliases
    for (const [canonical, aliases] of Object.entries(this.teamAliases)) {
      const allNames = [canonical.toLowerCase(), ...aliases.map(a => a.toLowerCase())];
      if (allNames.includes(normalized)) {
        nameOrAlias = canonical;
        break;
      }
    }

    // Now find in groups
    const target = nameOrAlias.trim().toLowerCase();
    for (const [group, teams] of Object.entries(this.groups)) {
      for (let pos = 0; pos < teams.length; pos++) {
        if (teams[pos].toLowerCase() === target) {
          return `${pos + 1}${group}`;
        }
      }
    }
    return null;
  }

  standingFor(team: string): TeamStanding | null {
    for (const s of Object.values(this.standings)) {
      if (s.name === team) return s;
    }
    return null;
  }

  resultForTeams(teamA: string, teamB: string): MatchResult | null {
    for (const r of Object.values(this.results)) {
      const pair = [r.homeTeam, r.awayTeam];
      if (pair.includes(teamA) && pair.includes(teamB)) {
        return r;
      }
    }
    return null;
  }
}
