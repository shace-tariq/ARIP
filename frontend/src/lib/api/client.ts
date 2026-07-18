/**
 * Minimal typed API client (§5).
 *
 * M0 provides just enough to prove the frontend can reach the backend. From
 * M1 this is replaced/augmented by a client generated from the OpenAPI spec
 * and wrapped with TanStack Query.
 */

import type { HealthResponse } from "@/types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

async function apiGet<T>(path: string): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`API ${path} failed: ${res.status}`);
  }
  return (await res.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return apiGet<HealthResponse>("/health");
}
