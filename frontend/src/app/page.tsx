import Link from "next/link";

import { getHealth } from "@/lib/api/client";
import type { HealthResponse } from "@/types";

// Server component: fetches backend health at request time to prove the
// end-to-end walking skeleton (frontend -> API) is wired up.
export default async function Home() {
  let health: HealthResponse | null = null;
  let error: string | null = null;

  try {
    health = await getHealth();
  } catch (e) {
    error = e instanceof Error ? e.message : "Unknown error";
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center gap-6 p-8">
      <div>
        <h1 className="text-3xl font-semibold tracking-tight">
          Talent Intelligence Platform
        </h1>
        <p className="mt-2 text-sm opacity-70">
          Frontend ↔ backend connectivity check.
        </p>
        <div className="mt-4 flex gap-3 text-sm">
          <Link
            href="/login"
            className="rounded-md bg-black px-4 py-2 font-medium text-white dark:bg-white dark:text-black"
          >
            Sign in
          </Link>
          <Link
            href="/dashboard"
            className="rounded-md border border-black/15 px-4 py-2 dark:border-white/20"
          >
            Dashboard
          </Link>
        </div>
      </div>

      <div className="rounded-lg border border-black/10 p-5 dark:border-white/15">
        <h2 className="mb-3 text-sm font-medium uppercase tracking-wide opacity-60">
          Backend health
        </h2>
        {health ? (
          <dl className="grid grid-cols-2 gap-y-2 text-sm">
            <dt className="opacity-60">Status</dt>
            <dd className="font-medium text-green-600">{health.status}</dd>
            <dt className="opacity-60">Service</dt>
            <dd>{health.service}</dd>
            <dt className="opacity-60">Version</dt>
            <dd>{health.version}</dd>
            <dt className="opacity-60">Environment</dt>
            <dd>{health.environment}</dd>
          </dl>
        ) : (
          <p className="text-sm text-red-600">
            Could not reach backend: {error}
          </p>
        )}
      </div>
    </main>
  );
}
