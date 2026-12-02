# CS2 Tracker Security Review

**Date:** 2026-12-03  
**Reviewer:** Manual Security Review  
**Scope:** Full codebase (main.py, desktop_app.py, index.html)  
**Status:** Complete

---

## Executive Summary

The CS2 Tracker is a local-first desktop application for tracking Counter-Strike 2 account bans. The application uses a Python/FastAPI backend with SQLite database and a PyWebView frontend. Overall, the codebase demonstrates **good security practices** for a local application, with several notable strengths and a few areas for improvement.

**Risk Level:** Low-Medium (appropriate for a local-only tool)

---

## Key Strengths

| Area | Implementation | Assessment |
|------|----------------|------------|
| **PIN Security** | PBKDF2-SHA256 with 200,000 iterations, per-user salt, constant-time comparison | ✅ Excellent |
| **Brute Force Protection** | Thread-safe lockout after 5 failed attempts (30-second timeout) | ✅ Excellent |
| **Session Management** | URL-safe tokens with 7-day TTL, stored in DB with expiration, max 100 tokens | ✅ Good |
| **SQL Injection Prevention** | Parameterized queries used consistently throughout | ✅ Excellent |
| **Input Validation** | Pydantic models with length limits, regex validation, field constraints | ✅ Good |
| **Network Exposure** | Binds to 127.0.0.1 only, CORS restricted to localhost | ✅ Excellent |
| **CSV Import Limits** | 10MB file size, 5000 rows max, 500 char field limit | ✅ Good |
| **Single Instance Lock** | Windows mutex prevents duplicate runs | ✅ Good |
| **Auto-backup** | Hourly CSV backups + before bulk delete | ✅ Good |

---

## Findings

### 🔴 HIGH: Default PIN is Hardcoded and Well-Known

**Location:** `main.py:111`
```python
c.execute("INSERT INTO settings (key, value) VALUES ('pin', ?)", (hash_pin('1234'),))
```

**Impact:** Any user who gains access to the application on first run can unlock it with the default PIN `1234`.

**Recommendation:** Force PIN setup on first run. Don't insert a default PIN; instead, require the user to set one during initial configuration.

---

### 🟠 MEDIUM: Passwords Stored in Plaintext

**Location:** `main.py:82` (schema), `index.html:170` (input), `index.html:868-870` (display/copy)

**Impact:** Account passwords (for CS2 accounts) are stored unencrypted in the SQLite database and displayed in the UI (with toggle). The CSV export also includes plaintext passwords.

**Context:** This is a local tracking tool for game account credentials, so some plaintext storage may be by design for usability. However, consider:
- Encrypting the password column at rest (using a key derived from the PIN)
- Not including passwords in CSV exports by default
- Adding a "show password" toggle that requires re-authentication

---

### 🟠 MEDIUM: No CSRF Protection on State-Changing Endpoints

**Location:** All POST/PUT/DELETE endpoints in `main.py`

**Impact:** Since the app uses token-based auth (not cookies), CSRF risk is lower but not zero. A malicious local page could potentially make requests if the user has an active session.

**Recommendation:** Add CSRF tokens for state-changing operations, or verify the `Origin` header matches `http://127.0.0.1:8000`.

---

### 🟡 LOW: Debug Information Leaked to Console

**Location:** `main.py:46-49`
```python
print(f"DEBUG: _app_dir() returns: {_app_dir()}")
print(f"DEBUG: DB_FILE path: {DB_FILE}")
print(f"DEBUG: BACKUP_DIR path: {BACKUP_DIR}")
print(f"DEBUG: File exists at DB_FILE: {os.path.exists(DB_FILE)}")
```

**Impact:** File system paths exposed in logs/console. Low risk for local app but should be removed or gated behind a debug flag.

**Recommendation:** Remove or guard with `if __debug__:` or environment variable.

---

### 🟡 LOW: Duplicate `pin_attempts` Variable

**Location:** `main.py:200` and `main.py:257`
```python
pin_attempts = {"count": 0, "locked_until": 0.0}  # Line 200
# ...
pin_attempts = {"count": 0, "locked_until": 0.0}  # Line 257 (re-declared)
```

**Impact:** The second declaration shadows the first. The lockout logic uses the one at line 257 (inside middleware scope), but the one at line 200 is used by the `verify_pin` endpoint. This creates inconsistent state tracking.

**Recommendation:** Remove the duplicate at line 257 and use the module-level variable consistently.

---

### 🟡 LOW: CSV Import Allows Arbitrary Column Mapping

**Location:** `main.py:430-455`

**Impact:** The flexible column matching could lead to data being imported into wrong fields if CSV headers are ambiguous.

**Recommendation:** Add stricter validation or require explicit column mapping UI.

---

### 🟡 LOW: No Rate Limiting on API Endpoints

**Location:** All API endpoints

**Impact:** While the app is local-only, a compromised local process could DoS the API or brute-force the PIN (though lockout mitigates this).

**Recommendation:** Consider adding general rate limiting middleware.

---

### 🟡 LOW: Token Cleanup Only on Startup + Hourly

**Location:** `main.py:123, 212-219`

**Impact:** Expired tokens accumulate until cleanup runs. Max 100 tokens enforced on insert.

**Recommendation:** Current approach is acceptable for this scale.

---

### 🟢 INFO: WebView Security Considerations

**Location:** `desktop_app.py:201-207`, `index.html:7`

**Observations:**
- Loads TailwindCSS from CDN (`https://cdn.tailwindcss.com`) - requires internet at first load
- Uses `pywebview` which uses system WebView2 (Edge) on Windows - good, receives OS security updates
- No CSP headers on the HTML response
- No `X-Frame-Options` or similar headers

**Recommendation:** 
- Consider bundling Tailwind locally for fully offline operation
- Add security headers in FastAPI middleware

---

### 🟢 INFO: Single-File Executable Build

**Location:** `build_onefile.ps1`

**Observation:** Uses PyInstaller `--onefile` mode. The executable extracts to a temporary directory (`_MEIPASS`) on each run.

**Recommendation:** Verify the extracted temporary files are cleaned up properly. PyInstaller generally handles this but worth testing.

---

## Security Architecture Summary

```
┌─────────────────────────────────────────────────────────────┐
│                    CS2 Tracker Architecture                  │
├─────────────────────────────────────────────────────────────┤
│  User                                                        │
│   │                                                          │
│   ▼                                                          │
│  ┌─────────────────┐     ┌──────────────────────────────┐   │
│  │ PyWebView       │◄───►│ FastAPI (127.0.0.1:8000)     │   │
│  │ (Frontend)      │     │  - PIN Auth (PBKDF2)         │   │
│  │ - index.html    │     │  - Token Sessions (7-day)    │   │
│  │ - JS Logic      │     │  - SQLite DB                 │   │
│  └─────────────────┘     │  - Parameterized Queries     │   │
│                          └──────────────────────────────┘   │
│                                    │                         │
│                                    ▼                         │
│                          ┌──────────────────┐                │
│                          │ accounts.db      │                │
│                          │ (SQLite)         │                │
│                          │ - accounts       │                │
│                          │ - ban_history    │                │
│                          │ - settings (PIN) │                │
│                          │ - auth_tokens    │                │
│                          └──────────────────┘                │
└─────────────────────────────────────────────────────────────┘
```

---

## Recommendations Priority

| Priority | Action | Effort |
|----------|--------|--------|
| **P0** | Remove hardcoded default PIN, force setup on first run | Low |
| **P1** | Encrypt password column at rest (PIN-derived key) | Medium |
| **P1** | Fix duplicate `pin_attempts` variable | Low |
| **P2** | Remove debug prints or gate behind flag | Low |
| **P2** | Add security headers (CSP, X-Frame-Options) | Low |
| **P3** | Add CSRF protection / Origin verification | Medium |
| **P3** | Bundle TailwindCSS locally for offline use | Low |
| **P4** | Add rate limiting middleware | Low |
| **P4** | Consider not exporting passwords in CSV by default | Low |

---

## Compliance Notes

- **No external network calls** except TailwindCSS CDN (can be bundled)
- **No telemetry or analytics**
- **Local-only data storage** (SQLite + CSV backups)
- **No cloud sync or account system**
- **GDPR/Privacy friendly** by design (user controls all data)

---

## Testing Recommendations

1. **PIN Lockout:** Verify 5 failed attempts triggers 30-second lockout
2. **Token Expiry:** Verify tokens expire after 7 days and are cleaned up
3. **SQL Injection:** Test all endpoints with malicious input
4. **CSV Import:** Test with oversized files, malicious content, encoding issues
5. **Concurrent Access:** Test multiple tabs/windows accessing the API
6. **Build Verification:** Verify the PyInstaller executable works correctly and cleans up temp files

---

## Conclusion

The CS2 Tracker codebase demonstrates **solid security fundamentals** for a local desktop application. The authentication system is well-implemented with proper password hashing, brute-force protection, and session management. SQL injection is prevented through consistent use of parameterized queries.

The main concerns are:
1. **Hardcoded default PIN** - should be changed to forced setup
2. **Plaintext password storage** - consider encryption for sensitive credential storage
3. **Minor code quality issues** (duplicate variable, debug prints)

These are all addressable with low-to-medium effort and would bring the application to a very strong security posture for its intended use case.

---

*This review was performed manually. For automated scanning, enable the `Workflow` tool in Claude Code and run the Claude Security plugin scan.*