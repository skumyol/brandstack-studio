# Secrets Rotation Guide

BrandStack uses three secrets that can be rotated independently:

| Secret | Purpose | Default fallback |
|---|---|---|
| `APP_SECRET` | General purpose (legacy) | — |
| `JWT_SECRET` | Signing JWT auth tokens | `APP_SECRET` if empty |
| `ENCRYPTION_KEY` | Encrypting provider API keys at rest (Fernet) | `APP_SECRET` if empty |

## Rotating JWT_SECRET

1. Generate a new secret: `python -c "import secrets; print(secrets.token_urlsafe(32))"`
2. Set `JWT_SECRET=<new_value>` in your environment / `.env`
3. Restart the server. All existing JWT tokens become invalid — users will need to log in again.
4. No data migration needed.

## Rotating ENCRYPTION_KEY

1. Generate a new secret: `python -c "import secrets; print(secrets.token_urlsafe(32))"`
2. Run the re-encryption script (from `apps/api`):
   ```bash
   uv run python -m app.scripts.reencrypt_keys --old-key <OLD_KEY> --new-key <NEW_KEY>
   ```
   This re-encrypts all `ProviderKey.encrypted_api_key` values.
3. Set `ENCRYPTION_KEY=<new_value>` in your environment / `.env`
4. Restart the server.

## Rotating APP_SECRET (when JWT_SECRET / ENCRYPTION_KEY are set)

If `JWT_SECRET` and `ENCRYPTION_KEY` are already set independently, rotating `APP_SECRET` has no effect on auth or encryption. Simply update the value and restart.

## Rotating APP_SECRET (when JWT_SECRET / ENCRYPTION_KEY are NOT set)

1. First, set `JWT_SECRET` and `ENCRYPTION_KEY` to the current `APP_SECRET` value (preserves existing tokens and encrypted keys).
2. Restart the server to confirm everything still works.
3. Follow the individual rotation procedures above for `JWT_SECRET` and `ENCRYPTION_KEY`.
4. Update `APP_SECRET` to a new value.

## Production Guard

In production (`APP_ENV=production`), if `APP_SECRET` is still the dev default, the server will refuse to start. Warnings are printed if `JWT_SECRET` or `ENCRYPTION_KEY` are not set independently.
