"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, deleteJob, getJob } from "@/lib/api/client";
import type { Job } from "@/types";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs font-medium opacity-60">{label}</dt>
      <dd className="mt-1 text-sm">{value || "—"}</dd>
    </div>
  );
}

function SkillList({ label, skills }: { label: string; skills: string[] }) {
  return (
    <div>
      <dt className="text-xs font-medium opacity-60">{label}</dt>
      <dd className="mt-1 flex flex-wrap gap-1.5">
        {skills.length === 0 ? (
          <span className="text-sm opacity-60">—</span>
        ) : (
          skills.map((skill) => (
            <span
              key={skill}
              className="rounded-full bg-black/5 px-2 py-0.5 text-xs dark:bg-white/10"
            >
              {skill}
            </span>
          ))
        )}
      </dd>
    </div>
  );
}

export default function JobDetailPage() {
  const params = useParams<{ jobId: string }>();
  const router = useRouter();
  const [job, setJob] = useState<Job | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    getJob(params.jobId)
      .then((data) => {
        if (active) setJob(data);
      })
      .catch((err) => {
        if (active) setError(errorMessage(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [params.jobId]);

  async function handleDelete() {
    setDeleting(true);
    setError(null);
    try {
      await deleteJob(params.jobId);
      router.push("/jobs");
    } catch (err) {
      setError(errorMessage(err));
      setDeleting(false);
    }
  }

  if (loading) {
    return <div className="p-4 text-sm opacity-60">Loading job...</div>;
  }

  if (error && !job) {
    return (
      <div className="flex flex-col gap-4">
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
        <Link href="/jobs" className="text-sm underline">
          Back to Jobs
        </Link>
      </div>
    );
  }

  if (!job) return null;

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <Link href="/jobs" className="text-xs opacity-60 hover:opacity-100">
            ← Back to Jobs
          </Link>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">{job.title}</h1>
          <p className="mt-1 text-sm opacity-70">
            {[job.department, job.location, job.employment_type].filter(Boolean).join(" · ") ||
              "No additional details"}
          </p>
        </div>
        <div className="flex shrink-0 gap-2">
          <Link
            href={`/jobs/${job.id}/edit`}
            className="rounded-md border border-black/15 px-3 py-2 text-sm dark:border-white/20"
          >
            Edit
          </Link>
          {confirmingDelete ? (
            <>
              <button
                type="button"
                disabled={deleting}
                onClick={() => void handleDelete()}
                className="rounded-md border border-red-500/40 px-3 py-2 text-sm text-red-700 disabled:opacity-50 dark:text-red-300"
              >
                {deleting ? "Deleting..." : "Confirm Delete"}
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={() => setConfirmingDelete(false)}
                className="rounded-md border border-black/15 px-3 py-2 text-sm disabled:opacity-50 dark:border-white/20"
              >
                Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmingDelete(true)}
              className="rounded-md border border-red-500/40 px-3 py-2 text-sm text-red-700 dark:text-red-300"
            >
              Delete
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      <section className="rounded-lg border border-black/10 p-5 dark:border-white/15">
        <h2 className="text-sm font-medium">Description</h2>
        <p className="mt-2 whitespace-pre-wrap text-sm opacity-90">
          {job.description || "No description provided."}
        </p>
      </section>

      <section className="rounded-lg border border-black/10 dark:border-white/15">
        <div className="border-b border-black/10 px-5 py-3 dark:border-white/15">
          <h2 className="text-sm font-medium">Details</h2>
        </div>
        <dl className="grid gap-5 p-5 sm:grid-cols-2">
          <DetailRow label="Department" value={job.department} />
          <DetailRow label="Location" value={job.location} />
          <DetailRow label="Employment type" value={job.employment_type} />
          <DetailRow
            label="Minimum experience"
            value={job.minimum_experience != null ? `${job.minimum_experience} years` : ""}
          />
          <DetailRow label="Education" value={job.education} />
          <DetailRow label="Salary range" value={job.salary_range} />
          <SkillList label="Required skills" skills={job.required_skills} />
          <SkillList label="Preferred skills" skills={job.preferred_skills} />
        </dl>
      </section>
    </div>
  );
}
