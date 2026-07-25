"use client";

import { useEffect, useState } from "react";

import {
  ApiError,
  getCandidate,
  getMatchModelInfo,
  listJobs,
  matchCandidatesForJob,
} from "@/lib/api/client";
import type { CandidateProfile, Job, MatchResult, ModelInfo } from "@/types";

const DEFAULT_LIMIT = 10;

function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

function scorePercent(score: number): string {
  return `${Math.round(score * 100)}%`;
}

function recommendationClass(recommendation: string): string {
  if (recommendation === "Strongly Recommend") {
    return "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300";
  }
  if (recommendation === "Recommend") {
    return "bg-black/5 dark:bg-white/10";
  }
  if (recommendation === "Consider with Reservations") {
    return "bg-amber-500/15 text-amber-700 dark:text-amber-300";
  }
  return "bg-red-500/15 text-red-700 dark:text-red-300";
}

function SkillChips({ skills, tone }: { skills: string[]; tone: "matched" | "missing" }) {
  if (skills.length === 0) return <span className="text-xs opacity-60">None</span>;
  return (
    <div className="flex flex-wrap gap-1.5">
      {skills.map((skill) => (
        <span
          key={skill}
          className={`rounded-full px-2 py-0.5 text-xs ${
            tone === "matched"
              ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
              : "bg-red-500/15 text-red-700 dark:text-red-300"
          }`}
        >
          {skill}
        </span>
      ))}
    </div>
  );
}

export default function MatchResultsPage() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [jobsLoading, setJobsLoading] = useState(true);
  const [jobsError, setJobsError] = useState<string | null>(null);

  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [limit, setLimit] = useState(DEFAULT_LIMIT);

  const [results, setResults] = useState<MatchResult[] | null>(null);
  const [matching, setMatching] = useState(false);
  const [matchError, setMatchError] = useState<string | null>(null);

  const [selectedCandidateId, setSelectedCandidateId] = useState<string | null>(null);
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);

  const [modelInfo, setModelInfo] = useState<ModelInfo | null>(null);
  const [modelInfoLoading, setModelInfoLoading] = useState(true);
  const [modelInfoError, setModelInfoError] = useState<string | null>(null);
  const [showModelInfo, setShowModelInfo] = useState(false);

  useEffect(() => {
    setJobsLoading(true);
    listJobs({ limit: 100, offset: 0 })
      .then((res) => {
        setJobs(res.items);
        if (res.items.length > 0) setSelectedJobId(res.items[0].id);
      })
      .catch((err) => setJobsError(errorMessage(err)))
      .finally(() => setJobsLoading(false));

    setModelInfoLoading(true);
    getMatchModelInfo()
      .then((info) => setModelInfo(info))
      .catch((err) => setModelInfoError(errorMessage(err)))
      .finally(() => setModelInfoLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedCandidateId) {
      setProfile(null);
      return;
    }
    let active = true;
    setProfileLoading(true);
    setProfileError(null);
    getCandidate(selectedCandidateId)
      .then((data) => {
        if (active) setProfile(data);
      })
      .catch((err) => {
        if (active) setProfileError(errorMessage(err));
      })
      .finally(() => {
        if (active) setProfileLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedCandidateId]);

  async function handleRunMatch() {
    if (!selectedJobId) return;
    setMatching(true);
    setMatchError(null);
    setResults(null);
    setSelectedCandidateId(null);
    try {
      const res = await matchCandidatesForJob(selectedJobId, limit);
      setResults(res.results);
    } catch (err) {
      setMatchError(errorMessage(err));
    } finally {
      setMatching(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Match Results</h1>
          <p className="mt-1 text-sm opacity-70">
            Select a job to rank candidates by AI match score, with a full breakdown per
            candidate.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowModelInfo((v) => !v)}
          className="rounded-md border border-black/15 px-3 py-2 text-sm dark:border-white/20"
        >
          {showModelInfo ? "Hide Model Info" : "Show Model Info"}
        </button>
      </div>

      {showModelInfo && (
        <ModelInfoPanel info={modelInfo} loading={modelInfoLoading} error={modelInfoError} />
      )}

      <section className="flex flex-col gap-3 rounded-lg border border-black/10 p-4 sm:flex-row sm:items-end sm:justify-between dark:border-white/15">
        <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label className="mb-1 block text-xs font-medium opacity-70" htmlFor="match-job">
              Job
            </label>
            {jobsLoading ? (
              <p className="text-sm opacity-60">Loading jobs...</p>
            ) : jobs.length === 0 ? (
              <p className="text-sm opacity-60">No jobs yet — create one first.</p>
            ) : (
              <select
                id="match-job"
                value={selectedJobId}
                onChange={(e) => setSelectedJobId(e.target.value)}
                className="w-full rounded-md border border-black/15 bg-transparent px-3 py-2 text-sm outline-none focus:border-black/40 dark:border-white/20 dark:focus:border-white/40"
              >
                {jobs.map((job) => (
                  <option key={job.id} value={job.id}>
                    {job.title}
                    {job.department ? ` · ${job.department}` : ""}
                  </option>
                ))}
              </select>
            )}
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium opacity-70" htmlFor="match-limit">
              Top N
            </label>
            <input
              id="match-limit"
              type="number"
              min={1}
              max={50}
              value={limit}
              onChange={(e) => setLimit(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
              className="w-24 rounded-md border border-black/15 bg-transparent px-3 py-2 text-sm outline-none focus:border-black/40 dark:border-white/20 dark:focus:border-white/40"
            />
          </div>
        </div>
        <button
          type="button"
          onClick={() => void handleRunMatch()}
          disabled={!selectedJobId || matching}
          className="rounded-md bg-black px-4 py-2 text-sm font-medium text-white disabled:opacity-50 dark:bg-white dark:text-black"
        >
          {matching ? "Matching..." : "Run Match"}
        </button>
      </section>

      {jobsError && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {jobsError}
        </div>
      )}
      {matchError && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {matchError}
        </div>
      )}

      {matching && (
        <div className="rounded-lg border border-black/10 p-6 text-center text-sm opacity-60 dark:border-white/15">
          Retrieving candidates and computing match analysis — this calls the embedding and LLM
          providers for each candidate, so it can take a few seconds...
        </div>
      )}

      {!matching && results && (
        <div className="grid gap-6 lg:grid-cols-[minmax(360px,1.1fr)_minmax(0,0.9fr)]">
          <section className="rounded-lg border border-black/10 dark:border-white/15">
            <div className="border-b border-black/10 px-4 py-3 dark:border-white/15">
              <h2 className="text-sm font-medium">
                Ranked Candidates {results.length > 0 ? `(${results.length})` : ""}
              </h2>
            </div>
            {results.length === 0 ? (
              <div className="p-4 text-sm opacity-60">
                No candidates with embeddings found for this job yet.
              </div>
            ) : (
              <ul className="divide-y divide-black/10 dark:divide-white/10">
                {results.map((result, index) => (
                  <li key={result.candidate_id}>
                    <button
                      type="button"
                      onClick={() => setSelectedCandidateId(result.candidate_id)}
                      className={`w-full px-4 py-3 text-left ${
                        selectedCandidateId === result.candidate_id
                          ? "bg-black/5 dark:bg-white/10"
                          : ""
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium">
                            #{index + 1} {result.full_name || "Unnamed candidate"}
                          </p>
                          <p className="mt-0.5 truncate text-xs opacity-60">
                            {result.current_title || "No title on file"}
                          </p>
                        </div>
                        <div className="flex shrink-0 flex-col items-end gap-1">
                          <span className="text-sm font-semibold">
                            {scorePercent(result.overall_score)}
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-xs ${recommendationClass(
                              result.hiring_recommendation,
                            )}`}
                          >
                            {result.hiring_recommendation}
                          </span>
                        </div>
                      </div>
                      <div className="mt-2 flex items-center gap-2 rounded-md bg-black/5 px-2 py-1 text-xs dark:bg-white/10">
                        <span className="font-medium opacity-80">ML suitability</span>
                        <span className="font-semibold">
                          {scorePercent(result.ml_probability)}
                        </span>
                        <span className="opacity-60">
                          (probability {result.ml_probability.toFixed(2)})
                        </span>
                      </div>
                      <dl className="mt-2 grid grid-cols-4 gap-2 text-xs opacity-70">
                        <div>
                          <dt>Semantic</dt>
                          <dd className="font-medium">{scorePercent(result.semantic_score)}</dd>
                        </div>
                        <div>
                          <dt>Skills</dt>
                          <dd className="font-medium">{scorePercent(result.skill_score)}</dd>
                        </div>
                        <div>
                          <dt>Experience</dt>
                          <dd className="font-medium">{scorePercent(result.experience_score)}</dd>
                        </div>
                        <div>
                          <dt>Education</dt>
                          <dd className="font-medium">{scorePercent(result.education_score)}</dd>
                        </div>
                      </dl>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-lg border border-black/10 dark:border-white/15">
            <div className="border-b border-black/10 px-4 py-3 dark:border-white/15">
              <h2 className="text-sm font-medium">Candidate Detail</h2>
            </div>
            {!selectedCandidateId ? (
              <div className="p-4 text-sm opacity-60">
                Select a candidate from the ranked list to view the full analysis.
              </div>
            ) : (
              <MatchDetail
                result={results.find((r) => r.candidate_id === selectedCandidateId) ?? null}
                profile={profile}
                profileLoading={profileLoading}
                profileError={profileError}
              />
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function MatchDetail({
  result,
  profile,
  profileLoading,
  profileError,
}: {
  result: MatchResult | null;
  profile: CandidateProfile | null;
  profileLoading: boolean;
  profileError: string | null;
}) {
  if (!result) return null;

  return (
    <div className="flex flex-col gap-4 p-4">
      <div>
        <h3 className="text-base font-semibold">{result.full_name || "Unnamed candidate"}</h3>
        <p className="text-sm opacity-70">{result.current_title || "No title on file"}</p>
      </div>

      <div className="rounded-md border border-black/10 p-3 text-sm dark:border-white/15">
        <p className="font-medium">AI Explanation</p>
        <p className="mt-1 opacity-90">{result.explanation}</p>
        <p className="mt-2 text-xs opacity-50">Model: {result.explanation_model}</p>
      </div>

      <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3">
        <div>
          <p className="text-xs opacity-60">Overall</p>
          <p className="font-medium">{scorePercent(result.overall_score)}</p>
        </div>
        <div>
          <p className="text-xs opacity-60">Confidence</p>
          <p className="font-medium">{scorePercent(result.confidence_score)}</p>
        </div>
        <div>
          <p className="text-xs opacity-60">Experience</p>
          <p className="font-medium">
            {result.candidate_years ?? "?"} / {result.required_years ?? "n/a"} yrs
          </p>
        </div>
      </div>

      <div className="rounded-md border border-black/10 p-3 text-sm dark:border-white/15">
        <p className="font-medium">ML Suitability Model</p>
        <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <div>
            <p className="text-xs opacity-60">Suitability score</p>
            <p className="font-medium">{result.ml_suitability_score.toFixed(1)} / 100</p>
          </div>
          <div>
            <p className="text-xs opacity-60">Probability</p>
            <p className="font-medium">{result.ml_probability.toFixed(4)}</p>
          </div>
          <div>
            <p className="text-xs opacity-60">Model</p>
            <p className="font-medium">{result.ml_model_version}</p>
          </div>
        </div>
      </div>

      <div>
        <p className="mb-1 text-xs font-medium opacity-60">Matched skills</p>
        <SkillChips skills={result.matched_skills} tone="matched" />
      </div>
      <div>
        <p className="mb-1 text-xs font-medium opacity-60">Missing skills</p>
        <SkillChips skills={result.missing_skills} tone="missing" />
      </div>

      <div>
        <p className="mb-1 text-xs font-medium opacity-60">Strengths</p>
        <ul className="list-inside list-disc text-sm opacity-90">
          {result.strengths.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
      </div>
      <div>
        <p className="mb-1 text-xs font-medium opacity-60">Weaknesses</p>
        <ul className="list-inside list-disc text-sm opacity-90">
          {result.weaknesses.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      </div>

      <div className="border-t border-black/10 pt-4 dark:border-white/15">
        <p className="mb-2 text-xs font-medium opacity-60">Candidate Profile</p>
        {profileError ? (
          <p className="text-sm text-red-700 dark:text-red-300">{profileError}</p>
        ) : profileLoading ? (
          <p className="text-sm opacity-60">Loading profile...</p>
        ) : !profile ? (
          <p className="text-sm opacity-60">No profile data.</p>
        ) : (
          <dl className="grid grid-cols-2 gap-2 text-sm">
            <div>
              <dt className="text-xs opacity-60">Email</dt>
              <dd>{profile.email || "—"}</dd>
            </div>
            <div>
              <dt className="text-xs opacity-60">Phone</dt>
              <dd>{profile.phone || "—"}</dd>
            </div>
            <div>
              <dt className="text-xs opacity-60">Location</dt>
              <dd>{profile.location || "—"}</dd>
            </div>
            <div>
              <dt className="text-xs opacity-60">Years experience</dt>
              <dd>{profile.years_experience ?? "—"}</dd>
            </div>
            <div className="col-span-2">
              <dt className="text-xs opacity-60">Summary</dt>
              <dd className="mt-0.5 whitespace-pre-wrap">{profile.summary || "—"}</dd>
            </div>
          </dl>
        )}
      </div>
    </div>
  );
}

const ALGORITHM_LABELS: Record<string, string> = {
  logistic_regression: "Logistic Regression",
  random_forest: "Random Forest",
  xgboost: "XGBoost",
};

function ModelInfoPanel({
  info,
  loading,
  error,
}: {
  info: ModelInfo | null;
  loading: boolean;
  error: string | null;
}) {
  if (loading) {
    return (
      <div className="rounded-lg border border-black/10 p-4 text-sm opacity-60 dark:border-white/15">
        Loading model info...
      </div>
    );
  }
  if (error) {
    return (
      <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
        {error}
      </div>
    );
  }
  if (!info) return null;

  const maxImportance = Math.max(...Object.values(info.feature_importance), 0.0001);
  const sortedFeatures = [...info.feature_names].sort(
    (a, b) => (info.feature_importance[b] ?? 0) - (info.feature_importance[a] ?? 0),
  );

  return (
    <section className="flex flex-col gap-4 rounded-lg border border-black/10 p-4 dark:border-white/15">
      <div>
        <h2 className="text-sm font-medium">Candidate Suitability Model</h2>
        <p className="mt-1 text-xs opacity-60">
          Trained on {info.dataset_size} synthetic examples ({info.train_size} train /{" "}
          {info.test_size} test, {(info.positive_rate * 100).toFixed(1)}% positive rate). Selected
          by ROC-AUC. See docs/ML_PIPELINE.md for the full methodology.
        </p>
      </div>

      <div>
        <p className="mb-2 text-xs font-medium opacity-70">
          Winner: {ALGORITHM_LABELS[info.algorithm] ?? info.algorithm}
        </p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[420px] text-left text-xs">
            <thead>
              <tr className="opacity-60">
                <th className="py-1 pr-3 font-medium">Algorithm</th>
                <th className="py-1 pr-3 font-medium">Accuracy</th>
                <th className="py-1 pr-3 font-medium">Precision</th>
                <th className="py-1 pr-3 font-medium">Recall</th>
                <th className="py-1 pr-3 font-medium">F1</th>
                <th className="py-1 pr-3 font-medium">ROC-AUC</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(info.candidate_metrics).map(([name, metrics]) => (
                <tr
                  key={name}
                  className={name === info.algorithm ? "font-semibold" : "opacity-80"}
                >
                  <td className="py-1 pr-3">
                    {ALGORITHM_LABELS[name] ?? name}
                    {name === info.algorithm ? " ✓" : ""}
                  </td>
                  <td className="py-1 pr-3">{metrics.accuracy.toFixed(3)}</td>
                  <td className="py-1 pr-3">{metrics.precision.toFixed(3)}</td>
                  <td className="py-1 pr-3">{metrics.recall.toFixed(3)}</td>
                  <td className="py-1 pr-3">{metrics.f1.toFixed(3)}</td>
                  <td className="py-1 pr-3">{metrics.roc_auc.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <p className="mb-2 text-xs font-medium opacity-70">
          Feature importance ({ALGORITHM_LABELS[info.algorithm] ?? info.algorithm})
        </p>
        <div className="flex flex-col gap-1.5">
          {sortedFeatures.map((feature) => {
            const importance = info.feature_importance[feature] ?? 0;
            return (
              <div key={feature} className="flex items-center gap-2 text-xs">
                <span className="w-40 shrink-0 truncate opacity-70">{feature}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-black/10 dark:bg-white/10">
                  <div
                    className="h-full rounded-full bg-black dark:bg-white"
                    style={{ width: `${(importance / maxImportance) * 100}%` }}
                  />
                </div>
                <span className="w-12 shrink-0 text-right font-medium">
                  {(importance * 100).toFixed(1)}%
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
