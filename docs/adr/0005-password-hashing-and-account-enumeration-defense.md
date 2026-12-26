# ADR 0005: Password Hashing and Account Enumeration Defense

## Status
Accepted

## Context
In GovMatch v0.1:
1. **Password Reset Token Storage (A3):** Reset tokens were stored in plain text in the database, risking exposure in database backups or dumps.
2. **OTP Brute-Force Vulnerability (A7):** OTP verification lacked attempt tracking across code resends; an attacker could repeatedly request new OTPs or brute-force the 6-digit space within valid windows.
3. **Account Enumeration (A10):** Registration and forgot-password endpoints returned distinct status codes or error messages (e.g., "Email already registered" vs "User created", or "Email not found" vs "Reset link sent"), allowing malicious actors to harvest registered email addresses.
4. **Password Length / DoS (A10):** Passwords lacked an upper-bound length restriction, leaving PBKDF2/bcrypt hashing vulnerable to CPU-exhaustion denial-of-service attacks.
5. **Direct Hardcoded Email Sending (A12):** Email sending was tightly coupled with synchronous external services, risking operational failures in development/testing environments.

## Decision
1. **Hashed Token Storage:**
   - Password reset tokens are generated via `secrets.token_urlsafe(32)`.
   - The database stores only the SHA-256 hash `hashlib.sha256(token.encode()).hexdigest()` with a mandatory 15-minute expiry.
   - Reset tokens are marked used (`used = True`) immediately upon successful password update, preventing replay attacks.
2. **OTP Attempt Caps Across Resends:**
   - OTP records maintain an `attempts` counter capped at a maximum of 5 failed attempts across all resends within a 10-minute window.
   - Comparisons are performed using constant-time `secrets.compare_digest`.
   - Once 5 invalid attempts are recorded, the OTP is permanently locked (`status = "max_attempts"`).
3. **Uniform Responses Against Account Enumeration:**
   - Registration and forgot-password endpoints respond with uniform HTTP 303 redirects and identical generic user-facing flash messages regardless of whether the email already exists or is unregistered.
4. **Standardized Password Hashing & Bounds:**
   - Hashing uses standard PBKDF2 with HMAC-SHA256 and 600,000 iterations (OWASP recommendation).
   - Input password length is bounded to 128 characters to protect against CPU exhaustion attacks.
5. **Abstracted Email Service Architecture:**
   - An email interface `EmailService` is introduced with configurable implementations:
     - `ConsoleEmailService` / `MockEmailService` for local development and test automation.
     - `SMTPEmailService` with TLS for staging and production environments.

## Consequences
- **Positive:** Zero account enumeration leakage, robust brute-force defense on reset and OTP flows, and modular email delivery.
- **Traceability:** Fully tested in `tests/test_phase0_security_regression.py` and `tests/test_phase1_auth_isolation.py`.

