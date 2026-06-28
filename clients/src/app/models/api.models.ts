export interface GameSituation {
  down: number;
  distance: number;
  yardline: number;
  quarter: number;
  seconds_remaining: number;
  score_differential: number;
  timeouts_remaining: number;
  opponent_timeouts: number;
  opponent_team: string | null;
  is_home: boolean;
  max_iterations: number;
}

export interface ConfidenceInterval {
  yards_p10: number;
  yards_p90: number;
  wpa_p10: number;
  wpa_p90: number;
}

export interface PlayOption {
  play_type: string;
  success_rate: number;
  mean_yards: number;
  win_probability_delta: number;
  turnover_rate: number;
  turnover_impact: number;
  confidence_interval: ConfidenceInterval;
  risk_score: number;
}

export interface QuickEvalResponse {
  situation: Record<string, unknown>;
  options: PlayOption[];
}

export interface RunState {
  run_id: string;
  game_situation: Record<string, unknown>;
  iteration: number;
  max_iterations: number;
  proposals: Record<string, unknown>[];
  simulation_results: Record<string, unknown>[];
  critiques: Record<string, unknown>[];
  converged: boolean;
  final_report: string | null;
  failed: boolean;
  failed_node: string | null;
  error_message: string | null;
}

export interface RunEvent {
  run_id: string;
  sequence: number;
  node: string;
  status: string;
  iteration: number;
  summary: string;
  created_at: string;
}

export type RunStatus = 'idle' | 'running' | 'completed' | 'failed';
