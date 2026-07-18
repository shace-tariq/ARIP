/**
 * Shared API types.
 *
 * M0 hand-writes the health DTO. From M1 these types are generated from the
 * backend OpenAPI schema so the client contract never drifts (§5, §15).
 */

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  environment: string;
  trace_id: string;
}
