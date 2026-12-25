-- Email + password accounts. Phone becomes optional (old OTP accounts keep theirs).
-- The email is looked up by an HMAC hash and stored encrypted, like phone numbers.
-- password_hash is scrypt (salted); the plain password is never stored or logged.
ALTER TABLE app.users ALTER COLUMN phone_hash DROP NOT NULL;
ALTER TABLE app.users ALTER COLUMN phone_enc  DROP NOT NULL;
ALTER TABLE app.users ADD COLUMN email_hash CHAR(64) UNIQUE;
ALTER TABLE app.users ADD COLUMN email_enc  BYTEA;
ALTER TABLE app.users ADD COLUMN password_hash TEXT;
ALTER TABLE app.users ADD COLUMN password_changed_at TIMESTAMPTZ;
ALTER TABLE app.users ADD CONSTRAINT users_has_login CHECK (phone_hash IS NOT NULL OR email_hash IS NOT NULL);
