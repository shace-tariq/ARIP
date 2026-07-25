"use client";

import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ApiError, deleteJob, listJobs } from "@/lib/api/client";
import type { Job } from "@/types";

const PAGE_SIZE = 10;

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export default function JobsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmingDeleteId, setConfirmingDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listJobs({ limit: PAGE_SIZE, offset, search: search || undefined });
      setJobs(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [offset, search]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  function handleSearchSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setOffset(0);
    setSearch(searchInput.trim());
  }

  async function handleDelete(jobId: string) {
    setDeletingId(jobId);
    setError(null);
    try {
      await deleteJob(jobId);
      setConfirmingDeleteId(null);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDeletingId(null);
    }
  }

  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Jobs</h1>
          <p className="mt-1 text-sm opacity-70">
            Create and manage job descriptions for candidate search and matching.
          </p>
        </div>
        <Link
          href="/jobs/new"
          className="rounded-md bg-black px-4 py-2 text-center text-sm font-medium text-white dark:bg-white dark:text-black"
        >
          New Job
        </Link>
      </div>

      <form onSubmit={handleSearchSubmit} className="flex gap-2">
        <input
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
          placeholder="Search by title, department, or location"
          className="w-full max-w-md rounded-md border border-black/15 bg-transparent px-3 py-2 text-sm outline-none focus:border-black/40 dark:border-white/20 dark:focus:border-white/40"
        />
        <button
          type="submit"
          className="rounded-md border border-black/15 px-4 py-2 text-sm dark:border-white/20"
        >
          Search
        </button>
        {search && (
          <button
            type="button"
            onClick={() => {
              setSearchInput("");
              setSearch("");
              setOffset(0);
            }}
            className="rounded-md border border-black/15 px-4 py-2 text-sm dark:border-white/20"
          >
            Clear
          </button>
        )}
      </form>

      {error && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      <section className="rounded-lg border border-black/10 dark:border-white/15">
        {loading ? (
          <div className="p-4 text-sm opacity-60">Loading jobs...</div>
        ) : jobs.length === 0 ? (
          <div className="p-4 text-sm opacity-60">
            {search ? "No jobs match your search." : "No jobs created yet."}
          </div>
        ) : (
          <ul className="divide-y divide-black/10 dark:divide-white/10">
            {jobs.map((job) => (
              <li key={job.id} className="flex items-start justify-between gap-3 px-4 py-3">
                <Link href={`/jobs/${job.id}`} className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{job.title}</p>
                  <p className="mt-1 truncate text-xs opacity-60">
                    {[job.department, job.location, job.employment_type]
                      .filter(Boolean)
                      .join(" · ") || "No additional details"}
                  </p>
                </Link>
                <div className="flex shrink-0 items-center gap-2">
                  <Link
                    href={`/jobs/${job.id}/edit`}
                    className="rounded-md border border-black/15 px-3 py-1 text-xs dark:border-white/20"
                  >
                    Edit
                  </Link>
                  {confirmingDeleteId === job.id ? (
                    <>
                      <button
                        type="button"
                        disabled={deletingId === job.id}
                        onClick={() => void handleDelete(job.id)}
                        className="rounded-md border border-red-500/40 px-3 py-1 text-xs text-red-700 disabled:opacity-50 dark:text-red-300"
                      >
                        {deletingId === job.id ? "Deleting..." : "Confirm"}
                      </button>
                      <button
                        type="button"
                        disabled={deletingId === job.id}
                        onClick={() => setConfirmingDeleteId(null)}
                        className="rounded-md border border-black/15 px-3 py-1 text-xs disabled:opacity-50 dark:border-white/20"
                      >
                        Cancel
                      </button>
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmingDeleteId(job.id)}
                      className="rounded-md border border-red-500/40 px-3 py-1 text-xs text-red-700 dark:text-red-300"
                    >
                      Delete
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {total > 0 && (
        <div className="flex items-center justify-between text-sm">
          <span className="opacity-60">
            Page {page} of {pageCount} · {total} job{total === 1 ? "" : "s"}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={offset === 0 || loading}
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              className="rounded-md border border-black/15 px-3 py-1 disabled:opacity-40 dark:border-white/20"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={offset + PAGE_SIZE >= total || loading}
              onClick={() => setOffset(offset + PAGE_SIZE)}
              className="rounded-md border border-black/15 px-3 py-1 disabled:opacity-40 dark:border-white/20"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
