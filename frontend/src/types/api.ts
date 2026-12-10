export interface SeasonMeta {
  season: number;
  era: string;
  is_in_progress: boolean;
  races_count: number;
  sprint_weekends_count: number;
  drivers_count: number;
  constructors_count: number;
}

export interface QualiGridRaceRow {
  driver_id: string;
  code: string;
  driver_name: string;
  constructor_id?: string;
  team_color: string;
  quali_pos: number | null;
  grid_pos: number | null;
  race_pos: number | null;
  dnf_category: string;
  status?: string;
  delta_grid_to_race?: number | null;
  delta?: number | null;
}

export interface DriverStandingRow {
  rank: number;
  driver_id: string;
  code: string;
  driver_name: string;
  nationality?: string;
  constructor_id: string;
  constructor_name: string;
  team_color: string;
  starts: number;
  wins: number;
  podiums: number;
  poles: number;
  gp_points: number;
  normalised_points: number;
  sprint_points_excluded: number;
  official_points: number | null;
  gap_to_leader: number;
  progression: { round: number; points: number }[];
}

export interface ConstructorStandingRow {
  rank: number;
  constructor_id: string;
  constructor_name: string;
  team_color: string;
  supplier_name: string;
  starts: number;
  wins: number;
  podiums: number;
  gp_points: number;
  normalised_points: number;
  gap_to_leader: number;
  drivers: { driver_id: string; code: string; driver_name: string; gp_points: number }[];
  progression: { round: number; points: number }[];
}

export interface QualifyingGapStats {
  n_races: number;
  mean_gap_sec: number;
  std_sec: number;
  margin_95_sec: number;
  range_low_sec: number;
  range_high_sec: number;
  session_mismatch_count: number;
  session_mismatch_races: string[];
  stability_checked: boolean;
  stability_warning: boolean;
  first_half_mean_sec: number | null;
  second_half_mean_sec: number | null;
}

export interface TeammatePair {
  season: number;
  era: string;
  is_in_progress: boolean;
  constructor_id: string;
  constructor_name: string;
  team_color: string;
  driver_a_id: string;
  driver_a_name: string;
  driver_b_id: string;
  driver_b_name: string;
  shared_starts: number;
  wins_a: number;
  wins_b: number;
  poles_a: number;
  poles_b: number;
  podiums_a: number;
  podiums_b: number;
  quali_h2h_a: number;
  quali_h2h_b: number;
  race_h2h_a: number;
  race_h2h_b: number;
  mechanical_dnfs_excluded: number;
  incident_retirements_included: number;
  detailed_available: boolean;
  status_message: string;
  qualifying_gap: QualifyingGapStats | null;
  mean_race_pos_diff: number | null;
  race_pos_races_used: number;
  limits: string[];
  rounds: {
    race_id: string;
    round: number;
    race_name: string;
    quali_pos_a: number | null;
    quali_pos_b: number | null;
    quali_gap_sec: number | null;
    session_a: string | null;
    session_b: string | null;
    session_mismatch: boolean;
    race_pos_a: number | null;
    race_pos_b: number | null;
    dnf_a: string;
    dnf_b: string;
    excluded_mechanical: boolean;
  }[];
}

export interface ComponentMetric {
  name: string;
  value: number | null;
  unit: string;
  range_low: number | null;
  range_high: number | null;
  sample_size: number;
  status: string;
}

export interface DriverComponentProfile {
  season: number;
  era: string;
  driver_id: string;
  driver_name: string;
  starts: number;
  qualifying: ComponentMetric;
  race: ComponentMetric;
  consistency: ComponentMetric;
  racecraft: ComponentMetric;
  wet_weather: ComponentMetric;
  teammate_relative: ComponentMetric;
  limits: string[];
}

export interface CarPaceSummary {
  season: number;
  era: string;
  constructor_id: string;
  constructor_name: string;
  team_color: string;
  races_entered: number;
  car_starts: number;
  quali_pace_score: number | null;
  race_pace_score: number | null;
  wet_quali_pace_score: number | null;
  wet_race_pace_score: number | null;
  wet_races_count: number;
  mechanical_dnfs: number;
  reliability_rate: number | null;
  limits: string[];
}

export interface PowerUnitRow {
  season: number;
  era: string;
  supplier_name: string;
  teams_count: number;
  total_gp_points: number;
  points_share: number;
  avg_points_per_team: number;
  car_starts: number;
  mechanical_retirements: number;
  mechanical_retirements_per_start: number;
  limit_note: string;
}

export interface RaceSummary {
  race_id: string;
  season: number;
  round: number;
  race_name: string;
  circuit_id: string;
  circuit_name: string;
  race_date: string;
  weather_condition: string;
  is_sprint_weekend: boolean;
  winner_name: string | null;
  pole_sitter_name: string | null;
}
