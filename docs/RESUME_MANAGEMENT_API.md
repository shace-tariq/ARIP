# Resume Management API

All resume endpoints require an access token from the existing auth flow:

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

## Upload Resume

```http
POST /api/v1/resumes
Content-Type: multipart/form-data
```

Form fields:

| Field | Type | Required | Notes |
|---|---|---|---|
| `file` | file | yes | Supports PDF, DOCX, TXT, PNG, JPG/JPEG. PDF/DOCX/TXT are lightweight runtime paths; image/scanned OCR requires local OCR dependencies or a remote parser provider. |

Response data:

```json
{
  "id": "uuid",
  "status": "parsed",
  "original_filename": "resume.pdf",
  "mime_type": "application/pdf",
  "file_size_bytes": 12345,
  "text_char_count": 4321,
  "used_ocr": false,
  "error_message": "",
  "candidate_id": "uuid",
  "created_at": "2026-07-22T00:00:00Z",
  "updated_at": "2026-07-22T00:00:00Z"
}
```

Behavior:

- Stores the original file in Supabase Storage.
- Extracts text from PDF/DOCX/TXT and optional OCR sources.
- Saves resume metadata and raw extracted text.
- Creates or updates the extracted candidate profile.
- Generates resume chunk embeddings and stores vectors in `resume_embeddings` using pgvector.
- Re-uploading an already parsed identical file in the same organization returns the existing resume.

## List Resumes

```http
GET /api/v1/resumes?limit=50&offset=0
```

Response data:

```json
{
  "items": [
    {
      "id": "uuid",
      "status": "parsed",
      "original_filename": "resume.pdf",
      "mime_type": "application/pdf",
      "file_size_bytes": 12345,
      "text_char_count": 4321,
      "used_ocr": false,
      "error_message": "",
      "candidate_id": "uuid",
      "created_at": "2026-07-22T00:00:00Z",
      "updated_at": "2026-07-22T00:00:00Z"
    }
  ],
  "limit": 50,
  "offset": 0
}
```

## Get Resume Metadata

```http
GET /api/v1/resumes/{resume_id}
```

Returns the same resume metadata object as upload.

## Preview Extracted Text

```http
GET /api/v1/resumes/{resume_id}/preview
```

Response data:

```json
{
  "id": "uuid",
  "original_filename": "resume.pdf",
  "status": "parsed",
  "raw_text": "Extracted resume text...",
  "text_char_count": 4321
}
```

## Replace Resume

```http
PUT /api/v1/resumes/{resume_id}
Content-Type: multipart/form-data
```

Form fields:

| Field | Type | Required |
|---|---|---|
| `file` | file | yes |

Behavior:

- Keeps the same `resume_id`.
- Replaces the Supabase Storage object.
- Clears the prior extracted candidate data.
- Re-runs text extraction, metadata save, embeddings, and vector persistence.

## Delete Resume

```http
DELETE /api/v1/resumes/{resume_id}
```

Response data:

```json
{ "detail": "Resume deleted." }
```

Behavior:

- Deletes the resume row.
- Cascades related candidate, candidate skill, and embedding rows through database relationships.
- Removes the stored file from Supabase Storage on a best-effort basis.

## Errors

Common errors:

| Status | Code | Meaning |
|---|---|---|
| `401` | `unauthorized` | Missing/invalid access token |
| `403` | `forbidden` | Missing candidate read/write permission |
| `404` | `not_found` | Resume not found in the caller's organization |
| `413` | `payload_too_large` | File exceeds `MAX_UPLOAD_SIZE_MB` |
| `415` | `unsupported_media_type` | Unsupported file extension |
