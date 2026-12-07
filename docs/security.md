# Security

Document upload, listing, preview, processing status, extracted content, history, and retry require an authenticated owner. Health and system routes stay public.

## Authentication

- Passwords are hashed with Argon2id. The database stores the hash, not the password.
- Login sets an HttpOnly cookie, `caredocs_session`. The database stores the SHA-256 of the token. Logout revokes the session row.
- Session lifetime is `SESSION_TTL_HOURS` (default 12).
- Mutating requests send `X-CSRF-Token`, compared with `hmac.compare_digest` to the token stored on the session.
- The cookie is `SameSite=Lax`. `Secure` follows `SESSION_COOKIE_SECURE`. Local HTTP keeps it false. `APP_ENV=production` refuses to start unless `SESSION_COOKIE_SECURE` is true.
- CORS allows credentials and the `X-CSRF-Token` header. Origins are an explicit list. `*` is rejected.
- A document owned by someone else returns 404, so the response does not reveal that the id exists.
- The first account is created with `python -m app.cli.create_user`. No production password is shipped in the image.

There is no SSO and no role hierarchy. The session is not a general authorization system for future admin actions.

## File handling

- Uploads are streamed and must stay under the storage root. Keys are generated. The original filename is metadata.
- Extensions are checked against file signatures. XLSX must be a workbook ZIP inside the configured compression limits. CSV must decode as text.
- Spreadsheet formulas, macros, external links, and CSV formula-like cells are not executed.
- Inline preview is PDF, JPEG, and PNG only. Responses set `X-Content-Type-Options: nosniff` and `Cache-Control: no-store`. The UI renders extracted text as text, not HTML.
- Content-Disposition filenames are sanitized.
- User-facing errors omit stack traces, secrets, and filesystem paths.
- API containers do not install Tesseract. The worker image does.

## Other controls

- Readiness and system endpoints return fixed fields. Database URLs, passwords, and exception text are not copied into responses.
- Each response carries `X-Request-ID`.
- Containers run as non-root users. The worker image switches to root only for the Tesseract package install, then back to `caredocs`.
- PostgreSQL and Redis are not published except on loopback in the development override.
- The frontend build receives no backend secret. `LLM_API_KEY` stays empty unless extraction is explicitly enabled. Deterministic extraction does not call a hosted model.
- Login is limited per client address and upload is limited per user. Both counters live in Redis. If Redis cannot answer, those routes return 503 rather than skipping the limit.
- Documents with no owner are marked quarantined by migration `0003_invoices` and are omitted from lists and detail routes. They are not assigned to an account.
- There is no HTTP route that enqueues an arbitrary task.
- `.gitignore` excludes `.env`, storage, datasets, and model weights.

## Remaining limitations

- Rate limits are per address or per user. They are not a full abuse-control system.
- File volumes and database volumes are not encrypted by this Compose file.
- The development database password in `.env.example` is a local default.
- A stolen session cookie works until expiry or logout. `Secure` is off on local HTTP.
- OCR and parsers still accept untrusted bytes. They do not execute macros, and they are not a malware scanner.
- Identical-file detection is a hash inside one account. It is not duplicate-invoice detection.
- Keyword, semantic, and hybrid search filter by owner and by the FastEmbed model revision. A query does not fall back to another user's vectors or to a different embedding space.
- After extraction, the worker indexes the owner's segments. `POST /api/v1/documents/{id}/index` repeats that work for the same owner. Another user's document returns 404.
