"use client";

import { useEffect, useRef, useState, type DragEvent } from "react";

import {
  ApiError,
  deleteResume,
  getResumePreview,
  listResumes,
  replaceResume,
  uploadResume,
} from "@/lib/api/client";
import type { Resume, ResumePreview } from "@/types";

const ACCEPTED_TYPES = ".pdf,.docx,.txt";

function formatBytes(value: number): string {
  if (!value) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

export default function ResumesPage() {
  const uploadInputRef = useRef<HTMLInputElement | null>(null);
  const replaceInputRef = useRef<HTMLInputElement | null>(null);

  const [resumes, setResumes] = useState<Resume[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [preview, setPreview] = useState<ResumePreview | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [progress, setProgress] = useState(0);
  const [replaceTargetId, setReplaceTargetId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refreshList(nextSelectedId?: string | null) {
    setLoadingList(true);
    try {
      const items = await listResumes();
      const hasSelectionOverride = arguments.length > 0;
      setResumes(items);
      setSelectedId(
        hasSelectionOverride ? nextSelectedId ?? null : selectedId ?? items[0]?.id ?? null,
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoadingList(false);
    }
  }

  useEffect(() => {
    void refreshList(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setPreview(null);
      return;
    }

    let active = true;
    setLoadingPreview(true);
    getResumePreview(selectedId)
      .then((data) => {
        if (active) setPreview(data);
      })
      .catch((err) => {
        if (active) setError(errorMessage(err));
      })
      .finally(() => {
        if (active) setLoadingPreview(false);
      });

    return () => {
      active = false;
    };
  }, [selectedId]);

  async function handleUpload(file: File) {
    setError(null);
    setBusy("Uploading resume");
    setProgress(0);
    try {
      const resume = await uploadResume(file, setProgress);
      await refreshList(resume.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
      setProgress(0);
      if (uploadInputRef.current) uploadInputRef.current.value = "";
    }
  }

  async function handleReplace(file: File) {
    if (!replaceTargetId) return;
    setError(null);
    setBusy("Replacing resume");
    setProgress(0);
    try {
      const resume = await replaceResume(replaceTargetId, file, setProgress);
      await refreshList(resume.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
      setProgress(0);
      setReplaceTargetId(null);
      if (replaceInputRef.current) replaceInputRef.current.value = "";
    }
  }

  async function handleDelete(resumeId: string) {
    setError(null);
    setBusy("Deleting resume");
    try {
      await deleteResume(resumeId);
      const next = resumes.find((resume) => resume.id !== resumeId)?.id ?? null;
      await refreshList(next);
      if (selectedId === resumeId) setSelectedId(next);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files[0];
    if (file) void handleUpload(file);
  }

  const selectedResume = resumes.find((resume) => resume.id === selectedId) ?? null;
  const actionDisabled = Boolean(busy);

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Resumes</h1>
          <p className="mt-1 text-sm opacity-70">
            Upload, preview, replace, and remove candidate resumes.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refreshList()}
          disabled={actionDisabled || loadingList}
          className="rounded-md border border-black/15 px-3 py-2 text-sm disabled:opacity-50 dark:border-white/20"
        >
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      <section
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`flex min-h-40 flex-col items-center justify-center gap-4 rounded-lg border border-dashed p-6 text-center ${
          dragging
            ? "border-black bg-black/5 dark:border-white dark:bg-white/10"
            : "border-black/20 dark:border-white/20"
        }`}
      >
        <input
          ref={uploadInputRef}
          type="file"
          accept={ACCEPTED_TYPES}
          className="hidden"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void handleUpload(file);
          }}
        />
        <div>
          <h2 className="text-base font-medium">Drop a resume here</h2>
          <p className="mt-1 text-sm opacity-70">PDF, DOCX, or TXT up to the API limit.</p>
        </div>
        <button
          type="button"
          onClick={() => uploadInputRef.current?.click()}
          disabled={actionDisabled}
          className="rounded-md bg-black px-4 py-2 text-sm font-medium text-white disabled:opacity-50 dark:bg-white dark:text-black"
        >
          Choose File
        </button>
        {busy && (
          <div className="w-full max-w-md">
            <div className="mb-2 flex justify-between text-xs opacity-70">
              <span>{busy}</span>
              <span>{progress}%</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-black/10 dark:bg-white/10">
              <div
                className="h-full bg-black transition-all dark:bg-white"
                style={{ width: `${progress}%` }}
              />
            </div>
            {progress === 100 && <p className="mt-2 text-xs opacity-60">Processing text and embeddings...</p>}
          </div>
        )}
      </section>

      <input
        ref={replaceInputRef}
        type="file"
        accept={ACCEPTED_TYPES}
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) void handleReplace(file);
        }}
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(320px,0.9fr)_minmax(0,1.1fr)]">
        <section className="rounded-lg border border-black/10 dark:border-white/15">
          <div className="border-b border-black/10 px-4 py-3 dark:border-white/15">
            <h2 className="text-sm font-medium">Resume List</h2>
          </div>
          {loadingList ? (
            <div className="p-4 text-sm opacity-60">Loading resumes...</div>
          ) : resumes.length === 0 ? (
            <div className="p-4 text-sm opacity-60">No resumes uploaded yet.</div>
          ) : (
            <ul className="divide-y divide-black/10 dark:divide-white/10">
              {resumes.map((resume) => (
                <li key={resume.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(resume.id)}
                    className={`w-full px-4 py-3 text-left ${
                      selectedId === resume.id ? "bg-black/5 dark:bg-white/10" : ""
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium">{resume.original_filename}</p>
                        <p className="mt-1 text-xs opacity-60">
                          {formatBytes(resume.file_size_bytes)} - {resume.text_char_count} chars
                        </p>
                      </div>
                      <span className="rounded-full bg-black/5 px-2 py-0.5 text-xs dark:bg-white/10">
                        {resume.status}
                      </span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="rounded-lg border border-black/10 dark:border-white/15">
          <div className="flex items-center justify-between gap-3 border-b border-black/10 px-4 py-3 dark:border-white/15">
            <h2 className="text-sm font-medium">Resume Preview</h2>
            {selectedResume && (
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={actionDisabled}
                  onClick={() => {
                    setReplaceTargetId(selectedResume.id);
                    replaceInputRef.current?.click();
                  }}
                  className="rounded-md border border-black/15 px-3 py-1 text-xs disabled:opacity-50 dark:border-white/20"
                >
                  Replace
                </button>
                <button
                  type="button"
                  disabled={actionDisabled}
                  onClick={() => void handleDelete(selectedResume.id)}
                  className="rounded-md border border-red-500/40 px-3 py-1 text-xs text-red-700 disabled:opacity-50 dark:text-red-300"
                >
                  Delete
                </button>
              </div>
            )}
          </div>
          {!selectedResume ? (
            <div className="p-4 text-sm opacity-60">Select a resume to preview it.</div>
          ) : loadingPreview ? (
            <div className="p-4 text-sm opacity-60">Loading preview...</div>
          ) : (
            <div className="flex max-h-[620px] flex-col">
              <div className="border-b border-black/10 px-4 py-3 text-xs opacity-70 dark:border-white/15">
                {selectedResume.mime_type} - OCR {selectedResume.used_ocr ? "used" : "not used"}
              </div>
              {selectedResume.error_message && (
                <div className="border-b border-red-500/20 px-4 py-3 text-sm text-red-700 dark:text-red-300">
                  {selectedResume.error_message}
                </div>
              )}
              <pre className="min-h-80 flex-1 overflow-auto whitespace-pre-wrap p-4 text-sm leading-6">
                {preview?.raw_text || "No extracted text available."}
              </pre>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
