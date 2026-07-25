"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import JobForm from "@/components/features/JobForm";
import { ApiError, getJob, updateJob } from "@/lib/api/client";
import type { Job, JobWriteInput } from "@/types";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function toWriteInput(job: Job): JobWriteInput {
  return {
    title: job.title,
    department: job.department,
    description: job.description,
    required_skills: job.required_skills,
    preferred_skills: job.preferred_skills,
    minimum_experience: job.minimum_experience,
    education: job.education,
    employment_type: job.employment_type,
    location: job.location,
    salary_range: job.salary_range,
  };
}

export default function EditJobPage() {
  const params = useParams<{ jobId: string }>();
  const router = useRouter();
  const [job, setJob] = useState<Job | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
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

  async function handleSubmit(values: JobWriteInput) {
    setBusy(true);
    setError(null);
    try {
      await updateJob(params.jobId, values);
      router.push(`/jobs/${params.jobId}`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  if (loading) {
    return <div className="p-4 text-sm opacity-60">Loading job...</div>;
  }

  if (!job) {
    return (
      <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
        {error ?? "Job not found."}
      </div>
    );
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Edit Job</h1>
        <p className="mt-1 text-sm opacity-70">{job.title}</p>
      </div>
      <JobForm
        initialValues={toWriteInput(job)}
        submitLabel="Save Changes"
        busy={busy}
        error={error}
        onSubmit={handleSubmit}
        onCancel={() => router.push(`/jobs/${params.jobId}`)}
      />
    </div>
  );
}
