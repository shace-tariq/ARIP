"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import JobForm from "@/components/features/JobForm";
import { ApiError, createJob } from "@/lib/api/client";
import type { JobWriteInput } from "@/types";

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export default function NewJobPage() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(values: JobWriteInput) {
    setBusy(true);
    setError(null);
    try {
      const job = await createJob(values);
      router.push(`/jobs/${job.id}`);
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">New Job</h1>
        <p className="mt-1 text-sm opacity-70">
          Create a job description to search and match candidates against.
        </p>
      </div>
      <JobForm
        submitLabel="Create Job"
        busy={busy}
        error={error}
        onSubmit={handleSubmit}
        onCancel={() => router.push("/jobs")}
      />
    </div>
  );
}
