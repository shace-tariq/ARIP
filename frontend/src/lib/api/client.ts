/**
 * Auth-aware API client (§5, §14).
 *
 * Token strategy mirrors the backend:
 *   - the access token is held in memory (never localStorage — XSS-safe),
 *   - the refresh token lives only in an httpOnly cookie sent via
 *     `credentials: "include"`,
 *   - a 401 triggers one transparent refresh-and-retry.
 *
 * Responses are unwrapped from the `{ data, meta }` envelope.
 */

import type {
  AuthResponse,
  AuthUser,
  CandidateProfile,
  Envelope,
  HealthResponse,
  Job,
  JobListResponse,
  JobMatchResponse,
  JobWriteInput,
  ModelInfo,
  Resume,
  ResumeListResponse,
  ResumePreview,
} from "@/types";

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");
const AUTH_REFRESH_PATH = "/api/v1/auth/refresh";

function apiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

let accessToken: string | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}
export function getAccessToken(): string | null {
  return accessToken;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  allowRetry = true,
): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body) headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);

  const res = await fetch(apiUrl(path), {
    ...options,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  if (res.status === 401 && allowRetry && path !== AUTH_REFRESH_PATH) {
    const refreshed = await tryRefresh();
    if (refreshed) return request<T>(path, options, false);
  }

  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const code = body?.code ?? "error";
    const message = body?.detail ?? res.statusText;
    throw new ApiError(res.status, code, message);
  }
  return (body as Envelope<T>).data;
}

function uploadRequest<T>(
  path: string,
  file: File,
  onProgress?: (progress: number) => void,
  allowRetry = true,
  method = "POST",
): Promise<T> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    form.append("file", file);

    const xhr = new XMLHttpRequest();
    xhr.open(method, apiUrl(path));
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");
    if (accessToken) xhr.setRequestHeader("Authorization", `Bearer ${accessToken}`);

    xhr.upload.onprogress = (event) => {
      if (!event.lengthComputable || !onProgress) return;
      onProgress(Math.round((event.loaded / event.total) * 100));
    };

    xhr.onload = async () => {
      const body = xhr.responseText ? JSON.parse(xhr.responseText) : null;

      if (xhr.status === 401 && allowRetry) {
        const refreshed = await tryRefresh();
        if (refreshed) {
          try {
            resolve(await uploadRequest<T>(path, file, onProgress, false, method));
          } catch (error) {
            reject(error);
          }
          return;
        }
      }

      if (xhr.status < 200 || xhr.status >= 300) {
        reject(
          new ApiError(
            xhr.status,
            body?.code ?? "error",
            body?.detail ?? xhr.statusText,
          ),
        );
        return;
      }

      onProgress?.(100);
      resolve((body as Envelope<T>).data);
    };

    xhr.onerror = () => reject(new ApiError(0, "network_error", "Network error."));
    xhr.send(form);
  });
}

// ------------------------------ auth ---------------------------------- //
export async function register(payload: {
  email: string;
  password: string;
  full_name: string;
  organization_name: string;
}): Promise<AuthUser> {
  const res = await request<AuthResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setAccessToken(res.token.access_token);
  return res.user;
}

export async function login(email: string, password: string): Promise<AuthUser> {
  const res = await request<AuthResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setAccessToken(res.token.access_token);
  return res.user;
}

async function tryRefresh(): Promise<boolean> {
  try {
    const res = await request<AuthResponse>(
      AUTH_REFRESH_PATH,
      { method: "POST" },
      false,
    );
    setAccessToken(res.token.access_token);
    return true;
  } catch {
    setAccessToken(null);
    return false;
  }
}

/** Restore a session on page load using the refresh cookie. */
export async function restoreSession(): Promise<AuthUser | null> {
  const ok = await tryRefresh();
  if (!ok) return null;
  return getCurrentUser();
}

export function getCurrentUser(): Promise<AuthUser> {
  return request<AuthUser>("/api/v1/auth/me");
}

export async function logout(): Promise<void> {
  try {
    await request<{ detail: string }>("/api/v1/auth/logout", { method: "POST" });
  } finally {
    setAccessToken(null);
  }
}

/** Liveness probe. `/health` is unenveloped, so fetch it directly. */
export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(apiUrl("/health"), {
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError(res.status, "error", res.statusText);
  return (await res.json()) as HealthResponse;
}

// ----------------------------- resumes -------------------------------- //
export async function listResumes(): Promise<Resume[]> {
  const res = await request<ResumeListResponse>("/api/v1/resumes");
  return res.items;
}

export function uploadResume(
  file: File,
  onProgress?: (progress: number) => void,
): Promise<Resume> {
  return uploadRequest<Resume>("/api/v1/resumes", file, onProgress);
}

export function replaceResume(
  resumeId: string,
  file: File,
  onProgress?: (progress: number) => void,
): Promise<Resume> {
  return uploadRequest<Resume>(`/api/v1/resumes/${resumeId}`, file, onProgress, true, "PUT");
}

export function getResumePreview(resumeId: string): Promise<ResumePreview> {
  return request<ResumePreview>(`/api/v1/resumes/${resumeId}/preview`);
}

export function deleteResume(resumeId: string): Promise<{ detail: string }> {
  return request<{ detail: string }>(`/api/v1/resumes/${resumeId}`, {
    method: "DELETE",
  });
}

// ------------------------------- jobs ---------------------------------- //
export function listJobs(params: {
  limit: number;
  offset: number;
  search?: string;
}): Promise<JobListResponse> {
  const query = new URLSearchParams({
    limit: String(params.limit),
    offset: String(params.offset),
  });
  if (params.search) query.set("search", params.search);
  return request<JobListResponse>(`/api/v1/jobs?${query.toString()}`);
}

export function getJob(jobId: string): Promise<Job> {
  return request<Job>(`/api/v1/jobs/${jobId}`);
}

export function createJob(payload: JobWriteInput): Promise<Job> {
  return request<Job>("/api/v1/jobs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateJob(jobId: string, payload: JobWriteInput): Promise<Job> {
  return request<Job>(`/api/v1/jobs/${jobId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function deleteJob(jobId: string): Promise<{ detail: string }> {
  return request<{ detail: string }>(`/api/v1/jobs/${jobId}`, {
    method: "DELETE",
  });
}

// ---------------------------- candidates -------------------------------- //
export function getCandidate(candidateId: string): Promise<CandidateProfile> {
  return request<CandidateProfile>(`/api/v1/candidates/${candidateId}`);
}

// ------------------------------- match ----------------------------------- //
export function matchCandidatesForJob(jobId: string, limit: number): Promise<JobMatchResponse> {
  return request<JobMatchResponse>("/api/v1/match/by-job", {
    method: "POST",
    body: JSON.stringify({ job_id: jobId, limit }),
  });
}

/** Milestone 4 — the trained suitability model's algorithm, metrics, and feature importances. */
export function getMatchModelInfo(): Promise<ModelInfo> {
  return request<ModelInfo>("/api/v1/match/model-info");
}
