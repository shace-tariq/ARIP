# Job Management API

All job endpoints require an access token from the existing auth flow:

```http
Authorization: Bearer <access_token>
```

Successful API responses use the standard envelope:

```json
{
  "data": {},
  "meta": { "trace_id": "..." }
}
```

Job data belongs to the caller's organization — every endpoint below is
scoped to it, and a job that exists in another organization returns `404`,
never `403` (so its existence isn't leaked).

## Create Job

```http
POST /api/v1/jobs
Content-Type: application/json
```

Request body — only `title` is required, everything else defaults to an
empty/absent value:

```json
{
  "title": "Senior Backend Engineer",
  "department": "Engineering",
  "description": "Own our core API services end to end.",
  "required_skills": ["Python", "SQL"],
  "preferred_skills": ["AWS", "Docker"],
  "minimum_experience": 5,
  "education": "Bachelor's in Computer Science",
  "employment_type": "full-time",
  "location": "Remote",
  "salary_range": "$140k-$170k"
}
```

Response data:

```json
{
  "id": "uuid",
  "title": "Senior Backend Engineer",
  "department": "Engineering",
  "description": "Own our core API services end to end.",
  "required_skills": ["Python", "SQL"],
  "preferred_skills": ["AWS", "Docker"],
  "minimum_experience": 5,
  "education": "Bachelor's in Computer Science",
  "employment_type": "full-time",
  "location": "Remote",
  "salary_range": "$140k-$170k",
  "created_at": "2026-07-25T00:00:00Z",
  "updated_at": "2026-07-25T00:00:00Z"
}
```

Behavior:

- Composes an internal text blob from the structured fields above and embeds
  it immediately (the same embedding pipeline semantic search/matching
  already use — see `docs/RESUME_MANAGEMENT_API.md` and the main README for
  how embeddings work). This is transparent to API callers; `raw_text`
  itself is never accepted as input and never returned.
- Requires the `jobs:write` permission.

## List Jobs

```http
GET /api/v1/jobs?limit=20&offset=0&search=engineer
```

Query parameters:

| Param | Default | Notes |
|---|---|---|
| `limit` | `20` | 1-100 |
| `offset` | `0` | for pagination |
| `search` | none | case-insensitive substring match against `title`, `department`, and `location` |

Response data:

```json
{
  "items": [ { "...": "JobResponse" } ],
  "total": 1,
  "limit": 20,
  "offset": 0
}
```

Requires the `jobs:read` permission.

## Get Job Details

```http
GET /api/v1/jobs/{job_id}
```

Returns the same job object as create. `404` if the job doesn't exist in the
caller's organization.

## Update Job

```http
PUT /api/v1/jobs/{job_id}
Content-Type: application/json
```

Full replace — same request body shape as create. Re-composes the internal
text blob and re-embeds it, so semantic search/matching reflect the edit
immediately. `404` if the job doesn't exist in the caller's organization.
Requires `jobs:write`.

## Delete Job

```http
DELETE /api/v1/jobs/{job_id}
```

Response data:

```json
{ "detail": "Job deleted." }
```

Cascades to the job's embeddings and any match results through database
relationships. Requires `jobs:write`.

## Errors

| Status | Code | Meaning |
|---|---|---|
| `401` | `unauthorized` | Missing/invalid access token |
| `403` | `forbidden` | Missing `jobs:read`/`jobs:write` permission |
| `404` | `not_found` | Job not found in the caller's organization |
| `422` | — | Validation error (e.g. missing `title`) |
