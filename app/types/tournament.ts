export interface TeamInfo {
  name: string;
  flag: string;
  seed: string;
  played?: number;
  points?: number;
  goal_difference?: number;
  goals_for?: number;
  goals_against?: number;
  eliminated: boolean;
}

export interface GroupStandingsResponse {
  groups: {
    group: string;
    teams: TeamInfo[];
  }[];
  data_age_seconds: number;
  data_age_display: string;
  data_source: string;
  snapshot_id: number;
}

export interface StalenessResponse {
  snapshot_id: number;
  source: string;
  fetched_at: string;
  age_seconds: number;
  age_display: string;
  is_live: boolean;
  results_count: number;
  wildcard_combos_remaining: number | null;
  refresh_ttl_seconds: number;
  refresh_cadence: string;
}

export interface OpponentOptions {
  options: string[];
  default: string;
}

export interface RoundInfo {
  stage: string;
  match_id?: number;
  city?: string;
  date?: string;
  opponent: OpponentOptions;
  result?: {
    played: boolean;
    home_team: string;
    away_team: string;
    home_score: number;
    away_score: number;
    winner: string | null;
    score_line: string;
  };
}

export interface PathResponse {
  team: string;
  seed: string;
  group: string;
  eliminated: boolean;
  view: string;
  wildcards_collapsed: boolean;
  wildcard_combos_remaining: number | null;
  rounds: RoundInfo[];
  stale: boolean;
  snapshot_id: number;
}
