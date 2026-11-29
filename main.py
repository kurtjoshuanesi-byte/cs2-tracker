from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator
import sys
import sqlite3
import uvicorn
import csv
import io
import os
import datetime
import threading
import time
import requests
import subprocess
import hashlib
import hmac
import secrets
import tempfile
import shutil
import ctypes
from pathlib import Path

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- APP PATHS ----------------
def _app_dir() -> str:
    """Return the directory of the exe (frozen) or the script (dev)."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


DB_FILE = os.path.join(_app_dir(), "accounts.db")
BACKUP_DIR = os.path.join(_app_dir(), "backups")

# ---------------- PIN HASHING ----------------
def hash_pin(pin: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()
    return f"pbkdf2${salt}${digest}"

def verify_pin_hash(pin: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
    except ValueError:
        return False
    candidate = hash_pin(pin, salt).split("$")[2]
    return hmac.compare_digest(candidate, digest)

def get_stored_pin() -> str:
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key='pin'")
    row = c.fetchone()
    conn.close()
    return row[0] if row else ""

def init_db():
    print("Checking database...")
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # Accounts table
    c.execute('''CREATE TABLE IF NOT EXISTS accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT,
        password TEXT,
        email TEXT,
        ban_start TEXT,
        duration_days INTEGER,
        notes TEXT
    )''')
    try:
        c.execute("ALTER TABLE accounts ADD COLUMN notes TEXT")
    except sqlite3.OperationalError:
        pass

    # Ban history: mga daan nga ban sa matag account
    c.execute('''CREATE TABLE IF NOT EXISTS ban_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_pk INTEGER,
        ban_start TEXT,
        duration_days INTEGER,
        archived_at TEXT
    )''')

    # Settings table para sa PIN ug uban pa
    c.execute('''CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')
    # PIN: i-hash na. Kung plaintext pa ang daan nga PIN, i-convert nato (parehas gihapon ang PIN).
    c.execute("SELECT value FROM settings WHERE key='pin'")
    row = c.fetchone()
    if row is None:
        c.execute("INSERT INTO settings (key, value) VALUES ('pin', ?)", (hash_pin('1234'),))
    elif not row[0].startswith("pbkdf2$"):
        c.execute("UPDATE settings SET value=? WHERE key='pin'", (hash_pin(row[0]),))

    # Table para sa auth tokens (persistence across restarts)
    c.execute('''CREATE TABLE IF NOT EXISTS auth_tokens (
        token TEXT PRIMARY KEY,
        created_at REAL,
        expires_at REAL
    )''')

    # Cleanup expired tokens on startup
    c.execute("DELETE FROM auth_tokens WHERE expires_at < ?", (time.time(),))

    conn.commit()
    conn.close()
    print("Database ready.")

# ---------------- TOKEN MANAGEMENT ----------------
TOKEN_TTL = 7 * 24 * 60 * 60  # 7 days in seconds
MAX_TOKENS = 100  # Prevent unbounded growth

def store_token(token: str) -> None:
    """Store auth token in database with expiration."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    now = time.time()
    c.execute("INSERT OR REPLACE INTO auth_tokens (token, created_at, expires_at) VALUES (?, ?, ?)",
              (token, now, now + TOKEN_TTL))
    # Cleanup old tokens if we exceed max
    c.execute("SELECT COUNT(*) FROM auth_tokens")
    count = c.fetchone()[0]
    if count > MAX_TOKENS:
        c.execute("DELETE FROM auth_tokens WHERE token IN (SELECT token FROM auth_tokens ORDER BY created_at ASC LIMIT ?)",
                  (count - MAX_TOKENS,))
    conn.commit()
    conn.close()

def is_valid_token(token: str) -> bool:
    """Check if token exists and hasn't expired."""
    if not token:
        return False
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT 1 FROM auth_tokens WHERE token = ? AND expires_at > ?", (token, time.time()))
    result = c.fetchone() is not None
    conn.close()
    return result

def revoke_token(token: str) -> None:
    """Revoke a specific token."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM auth_tokens WHERE token = ?", (token,))
    conn.commit()
    conn.close()

def cleanup_expired_tokens() -> None:
    """Remove expired tokens from database."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM auth_tokens WHERE expires_at < ?", (time.time(),))
    conn.commit()
    conn.close()


def create_backup():
    if not os.path.exists(BACKUP_DIR):
        os.makedirs(BACKUP_DIR)
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = os.path.join(BACKUP_DIR, f"backup_{timestamp}.csv")
    try:
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT account_id, email, password, ban_start, duration_days, notes FROM accounts")
        rows = c.fetchall()
        if not rows:
            conn.close()
            return
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(["account_id", "email", "password", "ban_start", "duration_days", "notes"])
            writer.writerows(rows)
        conn.close()
        print("Backup created: " + filename)
    except Exception as e:
        print("Backup failed: " + str(e))

# ---------------- PIN LOCKOUT (Thread-Safe) ----------------
pin_lockout_lock = threading.Lock()
pin_attempts = {"count": 0, "locked_until": 0.0}


def backup_worker():
    while True:
        try:
            time.sleep(3600)
            create_backup()
        except Exception as e:
            print(f"Backup worker error: {e}")
            # Continue running even if backup fails


def cleanup_worker():
    """Periodic cleanup of expired tokens."""
    while True:
        try:
            time.sleep(3600)  # Run every hour
            cleanup_expired_tokens()
        except Exception as e:
            print(f"Cleanup worker error: {e}")


init_db()
create_backup()
threading.Thread(target=backup_worker, daemon=True).start()
threading.Thread(target=cleanup_worker, daemon=True).start()

class Account(BaseModel):
    account_id: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=1, max_length=200)
    ban_start: str | None = None
    duration_days: int = Field(default=0, ge=0, le=3650)  # Max 10 years
    notes: str | None = Field(default=None, max_length=500)

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        if '@' not in v or '.' not in v.split('@')[-1]:
            raise ValueError('Invalid email format')
        return v

    @field_validator('account_id')
    @classmethod
    def validate_account_id(cls, v: str) -> str:
        # Allow alphanumeric, dots, underscores, hyphens, @
        import re
        if not re.match(r'^[\w.@-]+$', v):
            raise ValueError('Account ID contains invalid characters')
        return v

class SettingData(BaseModel):
    key: str
    value: str

# Updater security settings
EXPECTED_REPO = "kurtjoshuanesi-byte/cs2-tracker"
# Expected SHA256 checksum should be set per release - can be fetched from GitHub release notes or a separate file
# For now, we'll verify the file is a valid signed Windows executable

class UpdateData(BaseModel):
    url: str = Field(min_length=1, max_length=500)
    expected_sha256: str | None = Field(default=None, pattern=r'^[a-fA-F0-9]{64}$')

# ---------------- LOCK / SECURITY ----------------
PROTECTED_KEYS = {"pin"}              # dili pwede basahon o usbon pinaagi sa settings API
PUBLIC_API_PATHS = {"/api/verify-pin"}  # ang uban tanan kinahanglan naka-unlock
pin_attempts = {"count": 0, "locked_until": 0.0}

class PinData(BaseModel):
    pin: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')

class ChangePinData(BaseModel):
    current: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')
    new: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')

@app.middleware("http")
async def require_unlock(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api/") and path not in PUBLIC_API_PATHS and request.method != "OPTIONS":
        token = request.headers.get("X-Auth-Token", "")
        if not is_valid_token(token):
            return JSONResponse(status_code=401, content={"detail": "App is locked or session expired"})
    return await call_next(request)

@app.post("/api/verify-pin")
def verify_pin(data: PinData):
    with pin_lockout_lock:
        now = time.time()
        if now < pin_attempts["locked_until"]:
            wait = int(pin_attempts["locked_until"] - now) + 1
            raise HTTPException(status_code=429, detail=f"Too many attempts. Try again in {wait}s.")

        if verify_pin_hash(data.pin, get_stored_pin()):
            pin_attempts["count"] = 0
            token = secrets.token_urlsafe(32)
            store_token(token)
            return {"status": "success", "token": token}

        pin_attempts["count"] += 1
        if pin_attempts["count"] >= 5:
            pin_attempts["count"] = 0
            pin_attempts["locked_until"] = now + 30
        raise HTTPException(status_code=401, detail="Incorrect PIN")

@app.post("/api/lock")
def lock_app(request: Request):
    token = request.headers.get("X-Auth-Token", "")
    revoke_token(token)
    return {"status": "locked"}

@app.post("/api/change-pin")
def change_pin(data: ChangePinData):
    if not verify_pin_hash(data.current, get_stored_pin()):
        raise HTTPException(status_code=401, detail="Incorrect current PIN")
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pin', ?)", (hash_pin(data.new),))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.get("/api/accounts")
def get_accounts():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("""SELECT accounts.*,
                 (SELECT COUNT(*) FROM ban_history h WHERE h.account_pk = accounts.id) AS history_count
                 FROM accounts ORDER BY id DESC""")
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return rows

@app.post("/api/accounts")
def add_account(acc: Account):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO accounts (account_id, password, email, ban_start, duration_days, notes) VALUES (?, ?, ?, ?, ?, ?)",
              (acc.account_id, acc.password, acc.email, acc.ban_start, acc.duration_days, acc.notes))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.put("/api/accounts/{acc_id}")
def update_account(acc_id: int, acc: Account):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # Kung nakabutang na'y ban ug gi-ilisan sa bag-ong Ban Start, i-save ang daan sa history
    c.execute("SELECT ban_start, duration_days FROM accounts WHERE id=?", (acc_id,))
    old = c.fetchone()
    archived = False
    if old and old[0] and (old[1] or 0) > 0 and acc.ban_start and acc.ban_start != old[0]:
        c.execute("INSERT INTO ban_history (account_pk, ban_start, duration_days, archived_at) VALUES (?, ?, ?, ?)",
                  (acc_id, old[0], old[1], datetime.datetime.now().isoformat(timespec="seconds")))
        archived = True
    c.execute('''UPDATE accounts SET account_id=?, password=?, email=?, ban_start=?, duration_days=?, notes=? WHERE id=?''',
              (acc.account_id, acc.password, acc.email, acc.ban_start, acc.duration_days, acc.notes, acc_id))
    conn.commit()
    conn.close()
    return {"status": "success", "archived": archived}

@app.delete("/api/accounts/{acc_id}")
def delete_account(acc_id: int):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM accounts WHERE id = ?", (acc_id,))
    c.execute("DELETE FROM ban_history WHERE account_pk = ?", (acc_id,))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.get("/api/accounts/{acc_id}/history")
def get_history(acc_id: int):
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT id, ban_start, duration_days, archived_at FROM ban_history WHERE account_pk = ? ORDER BY id DESC", (acc_id,))
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return rows

@app.delete("/api/history/{hist_id}")
def delete_history(hist_id: int):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM ban_history WHERE id = ?", (hist_id,))
    conn.commit()
    conn.close()
    return {"status": "success"}

MAX_BULK_DELETE = 100

class BulkDeleteData(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_BULK_DELETE)

    @field_validator('ids')
    @classmethod
    def validate_ids(cls, v: list[int]) -> list[int]:
        for i in v:
            if i <= 0:
                raise ValueError('All IDs must be positive integers')
        return v

@app.post("/api/bulk-delete")
def bulk_delete(data: BulkDeleteData):
    ids = list(set(data.ids))
    if not ids:
        raise HTTPException(status_code=400, detail="No accounts selected")
    create_backup()  # safety snapshot bago mag-delete
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.executemany("DELETE FROM ban_history WHERE account_pk = ?", [(i,) for i in ids])
    c.executemany("DELETE FROM accounts WHERE id = ?", [(i,) for i in ids])
    deleted = c.rowcount
    conn.commit()
    conn.close()
    return {"status": "success", "deleted": deleted}

# CSV Import limits
MAX_CSV_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_CSV_ROWS = 5000
MAX_FIELD_LENGTH = 500

@app.post("/api/import")
async def import_csv(file: UploadFile = File(...)):
    # Check file size
    contents = await file.read()
    if len(contents) > MAX_CSV_SIZE:
        raise HTTPException(status_code=413, detail=f"File too large. Max size: {MAX_CSV_SIZE // (1024*1024)} MB")

    decoded = contents.decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(decoded))

    # Count rows first
    rows = list(reader)
    if len(rows) > MAX_CSV_ROWS:
        raise HTTPException(status_code=413, detail=f"Too many rows. Max: {MAX_CSV_ROWS}")

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    count = 0
    for row in rows:
        def get_val(possible_keys, default=''):
            for key in row.keys():
                if not key: continue
                clean_key = key.strip().lower().replace(' ', '_')
                for pk in possible_keys:
                    if clean_key == pk:
                        val = row[key] if row[key] else default
                        return val[:MAX_FIELD_LENGTH] if val else default
            return default

        acc_id = get_val(['account_id', 'accountid', 'id', 'account'])
        email = get_val(['email', 'account_email', 'email_address'])
        password = get_val(['password', 'pass', 'email_password'])
        ban_start = get_val(['ban_start', 'ban_start_date_&_time', 'ban_start_date', 'start_date'], None)
        duration = get_val(['duration_days', 'ban_duration_(days)', 'ban_duration', 'duration', 'days'], '0')
        notes = get_val(['notes', 'note', 'recovery_email'], '')

        if not acc_id and not email: continue
        try:
            duration_int = int(float(duration)) if duration else 0
            duration_int = max(0, min(duration_int, 3650))  # Clamp to reasonable range
        except:
            duration_int = 0

        c.execute("INSERT INTO accounts (account_id, email, password, ban_start, duration_days, notes) VALUES (?, ?, ?, ?, ?, ?)",
                  (acc_id[:100], email[:200], password[:200], ban_start, duration_int, notes[:500] if notes else None))
        count += 1
    conn.commit()
    conn.close()
    create_backup()
    return {"status": "success", "imported": count}

@app.get("/api/settings/{key}")
def get_setting(key: str):
    if key in PROTECTED_KEYS:
        raise HTTPException(status_code=403, detail="This setting is protected")
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = c.fetchone()
    conn.close()
    if row:
        return {"key": key, "value": row[0]}
    raise HTTPException(status_code=404, detail="Setting not found")

@app.post("/api/settings")
def update_setting(data: SettingData):
    if data.key in PROTECTED_KEYS:
        raise HTTPException(status_code=403, detail="This setting is protected")
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (data.key, data.value))
    conn.commit()
    conn.close()
    return {"status": "success"}

def verify_pe_executable(filepath: Path) -> bool:
    """Verify file is a valid Windows PE executable."""
    try:
        with open(filepath, 'rb') as f:
            # Check MZ header
            if f.read(2) != b'MZ':
                return False
            # Check PE signature at offset 0x3C
            f.seek(0x3C)
            pe_offset = int.from_bytes(f.read(4), 'little')
            f.seek(pe_offset)
            if f.read(4) != b'PE\x00\x00':
                return False
        return True
    except Exception:
        return False


def verify_code_signature(filepath: Path) -> tuple[bool, str]:
    """Verify Authenticode signature on Windows executable.
    Returns (is_valid, details)."""
    try:
        # Use Windows CryptoAPI via ctypes
        WINTRUST_ACTION_GENERIC_VERIFY_V2 = ctypes.c_char_p(b"{00AAC56B-CD44-11d0-8CC2-00C04FC295EE}")
        class WINTRUST_FILE_INFO(ctypes.Structure):
            _fields_ = [
                ("cbStruct", ctypes.c_ulong),
                ("pcwszFilePath", ctypes.c_wchar_p),
                ("hFile", ctypes.c_void_p),
                ("pgKnownSubject", ctypes.c_void_p),
            ]
        class WINTRUST_DATA(ctypes.Structure):
            _fields_ = [
                ("cbStruct", ctypes.c_ulong),
                ("pPolicyCallbackData", ctypes.c_void_p),
                ("pSIPClientData", ctypes.c_void_p),
                ("dwUIChoice", ctypes.c_ulong),
                ("fdwRevocationChecks", ctypes.c_ulong),
                ("dwUnionChoice", ctypes.c_ulong),
                ("pFile", ctypes.POINTER(WINTRUST_FILE_INFO)),
                ("dwStateAction", ctypes.c_ulong),
                ("hWVTStateData", ctypes.c_void_p),
                ("pwszURLReference", ctypes.c_wchar_p),
                ("dwProvFlags", ctypes.c_ulong),
                ("dwUIContext", ctypes.c_ulong),
            ]

        wintrust = ctypes.windll.Wintrust
        wtfi = WINTRUST_FILE_INFO()
        wtfi.cbStruct = ctypes.sizeof(WINTRUST_FILE_INFO)
        wtfi.pcwszFilePath = str(filepath)
        wtfi.hFile = None
        wtfi.pgKnownSubject = None

        wtd = WINTRUST_DATA()
        wtd.cbStruct = ctypes.sizeof(WINTRUST_DATA)
        wtd.pPolicyCallbackData = None
        wtd.pSIPClientData = None
        wtd.dwUIChoice = 2  # WTD_UI_NONE
        wtd.fdwRevocationChecks = 0x00000020  # WTD_REVOKE_NONE
        wtd.dwUnionChoice = 1  # WTD_CHOICE_FILE
        wtd.pFile = ctypes.pointer(wtfi)
        wtd.dwStateAction = 0  # WTD_STATEACTION_VERIFY
        wtd.hWVTStateData = None
        wtd.pwszURLReference = None
        wtd.dwProvFlags = 0x00000002  # WTD_SAFER_FLAG
        wtd.dwUIContext = 0

        result = wintrust.WinVerifyTrust(
            None,
            ctypes.byref(ctypes.create_string_buffer(b"{00AAC56B-CD44-11d0-8CC2-00C04FC295EE}")),
            ctypes.byref(wtd)
        )

        if result == 0:
            return True, "Valid signature"
        elif result == 0x800B0100:  # TRUST_E_NOSIGNATURE
            return False, "No signature found"
        else:
            return False, f"Verification failed: 0x{result:X}"
    except Exception as e:
        return False, f"Signature check error: {e}"


def compute_sha256(filepath: Path) -> str:
    """Compute SHA256 hash of file."""
    sha256 = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            sha256.update(chunk)
    return sha256.hexdigest()


@app.post("/api/update-app")
def update_app(data: UpdateData):
    download_url = data.url
    expected_sha256 = data.expected_sha256

    if not download_url:
        raise HTTPException(status_code=400, detail="No URL provided")

    # Validate URL is from expected GitHub repo releases
    if EXPECTED_REPO not in download_url or "releases/download" not in download_url:
        raise HTTPException(status_code=400, detail=f"Invalid download URL. Must be from github.com/{EXPECTED_REPO}/releases/download/")

    if not download_url.endswith(".exe"):
        raise HTTPException(status_code=400, detail="Download URL must point to a .exe file")

    try:
        # Download to secure temp location with randomized name
        with tempfile.NamedTemporaryFile(suffix='.exe', delete=False) as tmp:
            temp_path = Path(tmp.name)

        try:
            # Download with timeout and size limit
            response = requests.get(download_url, stream=True, timeout=30)
            response.raise_for_status()

            # Check content-length
            content_length = response.headers.get('content-length')
            if content_length and int(content_length) > 100 * 1024 * 1024:  # 100 MB max
                raise HTTPException(status_code=413, detail="Download too large (max 100MB)")

            # Write to temp file
            total_size = 0
            with open(temp_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        total_size += len(chunk)
                        if total_size > 100 * 1024 * 1024:
                            raise HTTPException(status_code=413, detail="Download too large (max 100MB)")

            # Verify it's a valid PE executable
            if not verify_pe_executable(temp_path):
                raise HTTPException(status_code=400, detail="Downloaded file is not a valid Windows executable")

            # Verify SHA256 if provided
            if expected_sha256:
                actual_sha256 = compute_sha256(temp_path)
                if not hmac.compare_digest(actual_sha256.lower(), expected_sha256.lower()):
                    raise HTTPException(status_code=400, detail=f"Checksum mismatch. Expected: {expected_sha256}, Got: {actual_sha256}")

            # Verify code signature (warn but don't block for self-signed dev builds)
            sig_valid, sig_details = verify_code_signature(temp_path)
            if not sig_valid:
                print(f"Warning: Code signature verification: {sig_details}")
                # In production, you might want to enforce this:
                # raise HTTPException(status_code=400, detail=f"Invalid code signature: {sig_details}")

            # Get current executable path
            current_exe = Path(sys.executable if getattr(sys, 'frozen', False) else "CS2Tracker.exe").resolve()

            # Atomic replace: write to sibling temp name, then rename
            new_exe_path = current_exe.with_name(f"{current_exe.stem}_new{current_exe.suffix}")
            shutil.move(str(temp_path), str(new_exe_path))

            # Create updater script that runs after we exit
            updater_script = current_exe.with_name("updater.bat")
            bat_script = f"""@echo off
timeout /t 2 /nobreak >nul
taskkill /f /im "{current_exe.name}" >nul 2>&1
timeout /t 1 /nobreak >nul
del "{current_exe}" >nul 2>&1
ren "{new_exe_path.name}" "{current_exe.name}"
start "" "{current_exe}"
del "%~f0"
"""
            with open(updater_script, "w") as f:
                f.write(bat_script)

            # Launch updater and exit
            subprocess.Popen([str(updater_script)], shell=True, cwd=str(current_exe.parent))

            return {"status": "success", "message": "Update downloaded and verified. Restarting..."}

        except HTTPException:
            # Clean up temp file on error
            if temp_path.exists():
                temp_path.unlink()
            raise
        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            raise HTTPException(status_code=500, detail=f"Update failed: {str(e)}")

    except HTTPException:
        raise
    except Exception as e:
        print(f"Update Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

def _find_index_html() -> str:
    """Find index.html relative to the executable or script location."""
    # Try current directory first (development mode)
    if os.path.exists("index.html"):
        return os.path.abspath("index.html")

    # Try relative to executable/script directory (PyInstaller onedir mode)
    exe_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
    index_in_exe_dir = os.path.join(exe_dir, "index.html")
    if os.path.exists(index_in_exe_dir):
        return index_in_exe_dir

    # Try _internal subfolder (PyInstaller bundles files there)
    index_internal = os.path.join(exe_dir, "_internal", "index.html")
    if os.path.exists(index_internal):
        return index_internal

    # Fallback: try sys._MEIPASS (PyInstaller onefile mode)
    if getattr(sys, '_MEIPASS', None):
        index_meipass = os.path.join(sys._MEIPASS, "index.html")
        if os.path.exists(index_meipass):
            return index_meipass

    raise FileNotFoundError("index.html not found")


@app.get("/", response_class=HTMLResponse)
def read_root():
    index_path = _find_index_html()
    with open(index_path, "r", encoding="utf-8") as f:
        return f.read()

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)