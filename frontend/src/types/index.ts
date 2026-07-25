/**
 * Shared API types.
 *
 * M1 hand-writes these DTOs. In a later milestone they are generated from the
 * backend OpenAPI schema so the client contract never drifts.
 */

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  trace_id: string;
}

export interface AuthUser {
  id: string;
  email: string;
  org_id: string;
  full_name: string;
  roles: string[];
  permissions: string[];
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface AuthResponse {
  user: AuthUser;
  token: TokenResponse;
}

export interface Resume {
  id: string;
  status: string;
  original_filename: string;
  mime_type: string;
  file_size_bytes: number;
  text_char_count: number;
  used_ocr: boolean;
  error_message: string;
  candidate_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResumeListResponse {
  items: Resume[];
  limit: number;
  offset: number;
}

export interface ResumePreview {
  id: string;
  original_filename: string;
  status: string;
  raw_text: string;
  text_char_count: number;
}

export interface Job {
  id: string;
  title: string;
  department: string;
  description: string;
  required_skills: string[];
  preferred_skills: string[];
  minimum_experience: number | null;
  education: string;
  employment_type: string;
  location: string;
  salary_range: string;
  created_at: string;
  updated_at: string;
}

/** Shape of the create/edit job form; sent as-is to POST/PUT /api/v1/jobs. */
export interface JobWriteInput {
  title: string;
  department: string;
  description: string;
  required_skills: string[];
  preferred_skills: string[];
  minimum_experience: number | null;
  education: string;
  employment_type: string;
  location: string;
  salary_range: string;
}

export interface JobListResponse {
  items: Job[];
  total: number;
  limit: number;
  offset: number;
}

export interface CandidateSkill {
  canonical_name: string;
  evidence: string;
  source: string;
}

export interface CandidateProfile {
  id: string;
  resume_id: string;
  full_name: string;
  email: string;
  phone: string;
  location: string;
  years_experience: number | null;
  current_title: string;
  summary: string;
  parse_confidence: number;
  skills: CandidateSkill[];
  created_at: string;
}

/** AI match analysis for one candidate against one job (Milestone 3). */
export interface MatchResult {
  job_id: string;
  candidate_id: string;
  full_name: string;
  current_title: string;
  overall_score: number;
  semantic_score: number;
  skill_score: number;
  experience_score: number;
  education_score: number;
  matched_skills: string[];
  missing_skills: string[];
  candidate_years: number | null;
  required_years: number | null;
  strengths: string[];
  weaknesses: string[];
  hiring_recommendation: string;
  confidence_score: number;
  explanation: string;
  explanation_model: string;
  /** Milestone 4 — trained candidate-suitability model. */
  ml_probability: number;
  ml_suitability_score: number;
  ml_model_version: string;
}

export interface JobMatchResponse {
  job_id: string;
  results: MatchResult[];
}

export interface ModelMetrics {
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number;
}

/** The trained suitability model's own card (Milestone 4). */
export interface ModelInfo {
  algorithm: string;
  feature_names: string[];
  feature_importance: Record<string, number>;
  candidate_metrics: Record<string, ModelMetrics>;
  dataset_size: number;
  train_size: number;
  test_size: number;
  positive_rate: number;
  trained_at: string;
}

/** Standard success envelope returned by the API. */
export interface Envelope<T> {
  data: T;
  meta: { trace_id?: string | null };
}
