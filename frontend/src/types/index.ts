/**
 * Shared API types.
 *
 * M1 hand-writes these DTOs. In a later milestone they are generated from the
 * backend OpenAPI schema so the client contract never drifts (§5, §15).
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

/** Standard success envelope returned by the API (§15). */
export interface Envelope<T> {
  data: T;
  meta: { trace_id?: string | null };
}
