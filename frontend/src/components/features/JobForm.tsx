"use client";

import { useState, type FormEvent } from "react";

import type { JobWriteInput } from "@/types";

const EMPLOYMENT_TYPES = ["", "full-time", "part-time", "contract", "internship"];

const EMPTY_VALUES: JobWriteInput = {
  title: "",
  department: "",
  description: "",
  required_skills: [],
  preferred_skills: [],
  minimum_experience: null,
  education: "",
  employment_type: "",
  location: "",
  salary_range: "",
};

function toCommaList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function fieldClass(): string {
  return "w-full rounded-md border border-black/15 bg-transparent px-3 py-2 text-sm outline-none focus:border-black/40 dark:border-white/20 dark:focus:border-white/40";
}

function labelClass(): string {
  return "mb-1 block text-xs font-medium opacity-70";
}

export interface JobFormProps {
  initialValues?: JobWriteInput;
  submitLabel: string;
  busy: boolean;
  error: string | null;
  onSubmit: (values: JobWriteInput) => void | Promise<void>;
  onCancel: () => void;
}

export default function JobForm({
  initialValues,
  submitLabel,
  busy,
  error,
  onSubmit,
  onCancel,
}: JobFormProps) {
  const [title, setTitle] = useState(initialValues?.title ?? EMPTY_VALUES.title);
  const [department, setDepartment] = useState(
    initialValues?.department ?? EMPTY_VALUES.department,
  );
  const [description, setDescription] = useState(
    initialValues?.description ?? EMPTY_VALUES.description,
  );
  const [requiredSkills, setRequiredSkills] = useState(
    (initialValues?.required_skills ?? []).join(", "),
  );
  const [preferredSkills, setPreferredSkills] = useState(
    (initialValues?.preferred_skills ?? []).join(", "),
  );
  const [minimumExperience, setMinimumExperience] = useState(
    initialValues?.minimum_experience != null ? String(initialValues.minimum_experience) : "",
  );
  const [education, setEducation] = useState(initialValues?.education ?? EMPTY_VALUES.education);
  const [employmentType, setEmploymentType] = useState(
    initialValues?.employment_type ?? EMPTY_VALUES.employment_type,
  );
  const [location, setLocation] = useState(initialValues?.location ?? EMPTY_VALUES.location);
  const [salaryRange, setSalaryRange] = useState(
    initialValues?.salary_range ?? EMPTY_VALUES.salary_range,
  );

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void onSubmit({
      title: title.trim(),
      department: department.trim(),
      description: description.trim(),
      required_skills: toCommaList(requiredSkills),
      preferred_skills: toCommaList(preferredSkills),
      minimum_experience: minimumExperience.trim() === "" ? null : Number(minimumExperience),
      education: education.trim(),
      employment_type: employmentType,
      location: location.trim(),
      salary_range: salaryRange.trim(),
    });
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-5">
      {error && (
        <div className="rounded-md border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      <div>
        <label className={labelClass()} htmlFor="job-title">
          Title *
        </label>
        <input
          id="job-title"
          required
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className={fieldClass()}
          placeholder="Senior Backend Engineer"
        />
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label className={labelClass()} htmlFor="job-department">
            Department
          </label>
          <input
            id="job-department"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            className={fieldClass()}
            placeholder="Engineering"
          />
        </div>
        <div>
          <label className={labelClass()} htmlFor="job-location">
            Location
          </label>
          <input
            id="job-location"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
            className={fieldClass()}
            placeholder="Remote, or a city"
          />
        </div>
      </div>

      <div>
        <label className={labelClass()} htmlFor="job-description">
          Description
        </label>
        <textarea
          id="job-description"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          rows={6}
          className={fieldClass()}
          placeholder="Role responsibilities, team context, what success looks like..."
        />
      </div>

      <div className="grid gap-5 sm:grid-cols-2">
        <div>
          <label className={labelClass()} htmlFor="job-required-skills">
            Required skills
          </label>
          <input
            id="job-required-skills"
            value={requiredSkills}
            onChange={(e) => setRequiredSkills(e.target.value)}
            className={fieldClass()}
            placeholder="Python, SQL, AWS"
          />
          <p className="mt-1 text-xs opacity-60">Comma-separated.</p>
        </div>
        <div>
          <label className={labelClass()} htmlFor="job-preferred-skills">
            Preferred skills
          </label>
          <input
            id="job-preferred-skills"
            value={preferredSkills}
            onChange={(e) => setPreferredSkills(e.target.value)}
            className={fieldClass()}
            placeholder="Docker, Kubernetes"
          />
          <p className="mt-1 text-xs opacity-60">Comma-separated.</p>
        </div>
      </div>

      <div className="grid gap-5 sm:grid-cols-3">
        <div>
          <label className={labelClass()} htmlFor="job-min-experience">
            Minimum experience (years)
          </label>
          <input
            id="job-min-experience"
            type="number"
            min={0}
            value={minimumExperience}
            onChange={(e) => setMinimumExperience(e.target.value)}
            className={fieldClass()}
          />
        </div>
        <div>
          <label className={labelClass()} htmlFor="job-employment-type">
            Employment type
          </label>
          <select
            id="job-employment-type"
            value={employmentType}
            onChange={(e) => setEmploymentType(e.target.value)}
            className={fieldClass()}
          >
            {EMPLOYMENT_TYPES.map((type) => (
              <option key={type} value={type}>
                {type === "" ? "Not specified" : type}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelClass()} htmlFor="job-salary-range">
            Salary range
          </label>
          <input
            id="job-salary-range"
            value={salaryRange}
            onChange={(e) => setSalaryRange(e.target.value)}
            className={fieldClass()}
            placeholder="$140k-$170k"
          />
        </div>
      </div>

      <div>
        <label className={labelClass()} htmlFor="job-education">
          Education
        </label>
        <input
          id="job-education"
          value={education}
          onChange={(e) => setEducation(e.target.value)}
          className={fieldClass()}
          placeholder="Bachelor's in Computer Science"
        />
      </div>

      <div className="flex items-center gap-3 pt-2">
        <button
          type="submit"
          disabled={busy || !title.trim()}
          className="rounded-md bg-black px-4 py-2 text-sm font-medium text-white disabled:opacity-50 dark:bg-white dark:text-black"
        >
          {busy ? "Saving..." : submitLabel}
        </button>
        <button
          type="button"
          onClick={onCancel}
          disabled={busy}
          className="rounded-md border border-black/15 px-4 py-2 text-sm disabled:opacity-50 dark:border-white/20"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
