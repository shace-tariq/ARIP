"use client";

/**
 * Protected dashboard shell (§14).
 *
 * Guards its subtree: while the session is being restored it shows a loading
 * state; if the user is anonymous it redirects to /login; otherwise it renders
 * the app chrome (top bar with the current user + logout) around the page.
 */

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import { useAuth } from "@/lib/auth/context";

export default function DashboardLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const { user, status, logout } = useAuth();

  useEffect(() => {
    if (status === "anonymous") router.replace("/login");
  }, [status, router]);

  if (status !== "authenticated" || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm opacity-60">
        Loading…
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <header className="flex items-center justify-between border-b border-black/10 px-6 py-3 dark:border-white/15">
        <div className="flex items-center gap-5">
          <Link href="/dashboard" className="text-sm font-semibold tracking-tight">
            Talent Intelligence Platform
          </Link>
          <nav className="flex items-center gap-3 text-sm">
            <Link href="/resumes" className="opacity-70 hover:opacity-100">
              Resumes
            </Link>
            <Link href="/jobs" className="opacity-70 hover:opacity-100">
              Jobs
            </Link>
            <Link href="/matches" className="opacity-70 hover:opacity-100">
              Match Results
            </Link>
          </nav>
        </div>
        <div className="flex items-center gap-4 text-sm">
          <span className="opacity-70">{user.email}</span>
          <button
            onClick={() => logout()}
            className="rounded-md border border-black/15 px-3 py-1 dark:border-white/20"
          >
            Sign out
          </button>
        </div>
      </header>
      <main className="p-6">{children}</main>
    </div>
  );
}
