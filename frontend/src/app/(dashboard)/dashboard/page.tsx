"use client";

import { useAuth } from "@/lib/auth/context";

export default function DashboardPage() {
  const { user } = useAuth();
  if (!user) return null;

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
        <p className="mt-1 text-sm opacity-70">
          Signed in as {user.full_name || user.email}
        </p>
      </div>

      <section className="grid gap-4 sm:grid-cols-2">
        <div className="rounded-lg border border-black/10 p-4 dark:border-white/15">
          <h2 className="mb-2 text-xs font-medium uppercase tracking-wide opacity-60">
            Roles
          </h2>
          <div className="flex flex-wrap gap-2">
            {user.roles.map((r) => (
              <span
                key={r}
                className="rounded-full bg-black/5 px-2 py-0.5 text-xs dark:bg-white/10"
              >
                {r}
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-black/10 p-4 dark:border-white/15">
          <h2 className="mb-2 text-xs font-medium uppercase tracking-wide opacity-60">
            Permissions
          </h2>
          <div className="flex flex-wrap gap-2">
            {user.permissions.map((p) => (
              <span
                key={p}
                className="rounded-full bg-black/5 px-2 py-0.5 text-xs dark:bg-white/10"
              >
                {p}
              </span>
            ))}
          </div>
        </div>
      </section>

      <p className="text-sm opacity-60">
        Candidate ingestion, search, and ranking arrive in the next milestones.
      </p>
    </div>
  );
}
