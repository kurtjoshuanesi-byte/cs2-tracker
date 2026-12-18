from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.routing import APIRouter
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
import hashlib
import hmac
import secrets

# Create API router for modular endpoints
router = APIRouter(prefix="/api", tags=["general"])

# Steam Integration

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("📁 .env file loaded successfully")
except ImportError:
    print("⚠️ python-dotenv not installed - using os.environ directly")

# Steam Configuration
STEAM_API_KEY = os.getenv("STEAM_API_KEY", "")
STEAM_REDIRECT_URI = os.getenv("STEAM_REDIRECT_URI", "http://127.0.0.1:8000/steam/callback")
APP_PORT = int(os.getenv("APP_PORT", "8000"))
DEBUG_MODE = os.getenv("DEBUG_MODE", "False").lower() == "true"

if DEBUG_MODE:
    print(f"🔑 STEAM_API_KEY: {STEAM_API_KEY[:20]}..." if STEAM_API_KEY else "⚠️ No STEAM_API_KEY set")
    print(f"🔗 STEAM_REDIRECT_URI: {STEAM_REDIRECT_URI}")
    print(f"🌐 APP_PORT: {APP_PORT}")
    print(f"🐛 DEBUG_MODE: {DEBUG_MODE}")

# Steam Integration
from steam_auth import SteamAuth, get_player_summary, get_user_owned_games

# Global Steam auth instance (initialized with API key from .env)
steam_auth = SteamAuth(api_key=STEAM_API_KEY) if STEAM_API_KEY else None

if DEBUG_MODE and steam_auth:
    conn_test = steam_auth.test_connection()
    print(f"🔗 Steam Connection: {conn_test['success']} - {conn_test['message']}")

# Steam API Models
class SteamLinkData(BaseModel):
    steam_id: str = Field(min_length=1, max_length=50, description="Steam64ID or custom URL")
    name: str = Field(min_length=1, max_length=100, description="Display name for linked account")


class SteamStatusData(BaseModel):
    steam_id: str
    linked: bool
    player_name: str = ""
    owned_games_count: int = 0
    profile_url: str = ""
    last_sync: float = 0.0


# Steam API Endpoints
@router.post("/steam/link", tags=["steam"])
def steam_link(data: SteamLinkData):
    """Link a Steam account to a CS2 tracker account.

    Note: Full authentication flow requires PIN unlock first.
    This endpoint verifies Steam ID validity and marks account as linked.
    """
    global steam_auth

    if not steam_auth:
        raise HTTPException(status_code=503, detail="Steam API key not configured")

    # Verify Steam ID exists and is valid
    try:
        player_info = steam_auth.verify_steam_id(data.steam_id)
    except SteamAPIError as e:
        raise HTTPException(status_code=400, detail=f"Invalid Steam ID: {e.message}")
    except SteamRateLimitError:
        raise HTTPException(status_code=429, detail="Steam API rate limit exceeded")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Steam API error: {str(e)}")

    # Get the current account - need PIN unlock first
    # In a full implementation, this would require the user to be unlocked
    # For now, we'll just validate and return Steam info

    # Encrypt and store Steam credentials for this account
    # This would typically be done after PIN unlock in a real workflow

    return {
        "status": "success",
        "steam_id": data.steam_id,
        "player_name": player_info.get("personaname", ""),
        "profile_url": player_info.get("profileurl", ""),
        "message": f"Steam account {player_info.get('personaname', 'Unknown')} validated"
    }


@router.get("/steam/status/{steam_id}", tags=["steam"])
def steam_status(steam_id: str):
    """Check Steam status for a given Steam64ID."""
    global steam_auth

    if not steam_auth:
        raise HTTPException(status_code=503, detail="Steam API key not configured")

    try:
        player_info = steam_auth.verify_steam_id(steam_id)
        owned_games = steam_auth.get_owned_games(steam_id)

        return {
            "status": "success",
            "steam_id": steam_id,
            "linked": True,
            "player_name": player_info.get("personaname", ""),
            "profile_url": player_info.get("profileurl", ""),
            "owned_games_count": len(owned_games.get("games", [])),
            "profile_url": player_info.get("profileurl", ""),
        }
    except SteamAPIError as e:
        raise HTTPException(status_code=400, detail=f"Invalid Steam ID: {e.message}")
    except SteamRateLimitError:
        raise HTTPException(status_code=429, detail="Steam API rate limit exceeded")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Steam API error: {str(e)}")


@router.get("/steam/test", tags=["steam"])
def steam_test():
    """Test Steam API connection and key validity."""
    global steam_auth

    if not steam_auth:
        raise HTTPException(status_code=503, detail="Steam API key not configured")

    result = steam_auth.test_connection()
    if result["success"]:
        return {"status": "success", "message": result["message"]}
    else:
        raise HTTPException(status_code=500, detail=result["message"])


from crypto import (
    derive_encryption_key,
    set_encryption_key,
    clear_encryption_key,
    get_encryption_key,
    is_encryption_ready,
    encrypt_password,
    decrypt_password,
    is_encrypted,
)

app = FastAPI()

# Include API router with all modular endpoints (Steam, general, etc.)
app.include_router(router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- APP PATHS ----------------
def _app_dir() -> str:
    """Return the directory for data files.
    In onefile mode: same as the exe location.
    In onedir/dev mode: same as script/exe directory."""
    if getattr(sys, 'frozen', False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        # Check if accounts.db exists in project root (parent of dist folder)
        root_dir = os.path.dirname(exe_dir)
        if os.path.exists(os.path.join(root_dir, "accounts.db")):
            return root_dir
        return exe_dir
    return os.path.dirname(os.path.abspath(__file__))


DB_FILE = os.path.join(_app_dir(), "accounts.db")
BACKUP_DIR = os.path.join(_app_dir(), "backups")


# Debug flag - set to True for troubleshooting
DEBUG = False

if DEBUG:
    print(f"DEBUG: _app_dir() returns: {_app_dir()}")
    print(f"DEBUG: DB_FILE path: {DB_FILE}")
    print(f"DEBUG: BACKUP_DIR path: {BACKUP_DIR}")
    print(f"DEBUG: File exists at DB_FILE: {os.path.exists(DB_FILE)}")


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

    # Ban history
    c.execute('''CREATE TABLE IF NOT EXISTS ban_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_pk INTEGER,
        ban_start TEXT,
        duration_days INTEGER,
        archived_at TEXT
    )''')

    # Settings table para sa PIN ug tokens
    c.execute('''CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )''')
    # PIN: i-hash na (only set if user creates one - no default PIN)
    c.execute("SELECT value FROM settings WHERE key='pin'")
    row = c.fetchone()
    if row is not None and not row[0].startswith("pbkdf2$"):
        c.execute("UPDATE settings SET value=? WHERE key='pin'", (hash_pin(row[0]),))

    # Table para sa auth tokens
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
MAX_TOKENS = 100

def store_token(token: str) -> None:
    """Store auth token in database with expiration."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    now = time.time()
    c.execute("INSERT OR REPLACE INTO auth_tokens (token, created_at, expires_at) VALUES (?, ?, ?)",
              (token, now, now + TOKEN_TTL))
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

# Encryption key lock (for thread-safe access to in-memory key)
# This is used by crypto module - initialize it here
import crypto
crypto._key_lock = pin_lockout_lock  # Reuse the same lock for simplicity


def backup_worker():
    while True:
        try:
            time.sleep(3600)
            create_backup()
        except Exception as e:
            print(f"Backup worker error: {e}")


def cleanup_worker():
    """Periodic cleanup of expired tokens."""
    while True:
        try:
            time.sleep(3600)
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
    duration_days: int = Field(default=0, ge=0, le=3650)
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
        import re
        if not re.match(r'^[\w.@-]+$', v):
            raise ValueError('Account ID contains invalid characters')
        return v


class SettingData(BaseModel):
    key: str
    value: str


# ---------------- LOCK / SECURITY ----------------
PROTECTED_KEYS = {"pin"}
PUBLIC_API_PATHS = {"/api/verify-pin", "/api/setup-pin", "/api/settings/pin", "/api/steam/test", "/api/steam/link"}


class PinData(BaseModel):
    pin: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')


class ChangePinData(BaseModel):
    current: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')
    new: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')


class SetupPinData(BaseModel):
    pin: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')
    confirm: str = Field(min_length=4, max_length=4, pattern=r'^\d{4}$')


@app.post("/api/setup-pin")
def setup_pin(data: SetupPinData):
    """First-run PIN setup - only works if no PIN exists yet."""
    if data.pin != data.confirm:
        raise HTTPException(status_code=400, detail="PINs do not match")

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key='pin'")
    row = c.fetchone()

    if row is not None and row[0]:
        conn.close()
        raise HTTPException(status_code=400, detail="PIN already set")

    c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('pin', ?)", (hash_pin(data.pin),))
    conn.commit()
    conn.close()

    token = secrets.token_urlsafe(32)
    store_token(token)
    return {"status": "success", "token": token}


@app.get("/api/settings/pin")
def check_pin_exists():
    """Check if PIN is set (public endpoint for first-run detection)."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key='pin'")
    row = c.fetchone()
    conn.close()
    if row and row[0] and row[0].startswith("pbkdf2$"):
        return {"key": "pin", "value": row[0]}
    return {"key": "pin", "value": ""}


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
            # Derive and set encryption key from PIN
            stored_pin = get_stored_pin()
            _, salt, _ = stored_pin.split("$")
            enc_key = derive_encryption_key(data.pin, bytes.fromhex(salt))
            set_encryption_key(enc_key)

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
    clear_encryption_key()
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
    """Get all accounts - passwords are decrypted if encryption key is available."""
    from main import get_encrypted_accounts
    return get_encrypted_accounts()


def _get_accounts_plain():
    """Internal: fetch all accounts from DB (passwords as stored)."""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("""SELECT accounts.id, account_id, password, email, ban_start, duration_days, notes,
                 (SELECT COUNT(*) FROM ban_history h WHERE h.account_pk = accounts.id) AS history_count
                 FROM accounts ORDER BY id DESC""")
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return rows


def get_encrypted_accounts():
    """Fetch all accounts with decrypted passwords (for API responses)."""
    rows = _get_accounts_plain()

    # Decrypt passwords for response
    for row in rows:
        pw = row.get("password")
        if pw and is_encrypted(pw):
            try:
                row["password"] = decrypt_password(pw)
            except (ValueError, RuntimeError):
                row["password"] = "••••••••"
        # If plaintext or masked, keep as-is

    return rows


@app.put("/api/accounts/{acc_id}")
def update_account(acc_id: int, acc: Account):
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT ban_start, duration_days FROM accounts WHERE id=?", (acc_id,))
    old = c.fetchone()
    archived = False
    if old and old[0] and (old[1] or 0) > 0 and acc.ban_start and acc.ban_start != old[0]:
        c.execute("INSERT INTO ban_history (account_pk, ban_start, duration_days, archived_at) VALUES (?, ?, ?, ?)",
                  (acc_id, old[0], old[1], datetime.datetime.now().isoformat(timespec="seconds")))
        archived = True
    # Encrypt password if key available, otherwise store as provided
    password_to_store = acc.password
    if is_encryption_ready():
        try:
            password_to_store = encrypt_password(acc.password)
        except RuntimeError:
            password_to_store = acc.password
    c.execute('''UPDATE accounts SET account_id=?, password=?, email=?, ban_start=?, duration_days=?, notes=? WHERE id=?''',
              (acc.account_id, password_to_store, acc.email, acc.ban_start, acc.duration_days, acc.notes, acc_id))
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
    create_backup()
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.executemany("DELETE FROM ban_history WHERE account_pk = ?", [(i,) for i in ids])
    c.executemany("DELETE FROM accounts WHERE id = ?", [(i,) for i in ids])
    deleted = c.rowcount
    conn.commit()
    conn.close()
    return {"status": "success", "deleted": deleted}


# CSV Import limits
MAX_CSV_SIZE = 10 * 1024 * 1024
MAX_CSV_ROWS = 5000
MAX_FIELD_LENGTH = 500

@app.post("/api/import")
async def import_csv(file: UploadFile = File(...)):
    contents = await file.read()
    if len(contents) > MAX_CSV_SIZE:
        raise HTTPException(status_code=413, detail=f"File too large. Max size: {MAX_CSV_SIZE // (1024*1024)} MB")

    decoded = contents.decode('utf-8-sig')
    reader = csv.DictReader(io.StringIO(decoded))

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
            duration_int = max(0, min(duration_int, 3650))
        except:
            duration_int = 0

        # Encrypt password if key available during import
        password_to_store = password
        if is_encryption_ready():
            try:
                password_to_store = encrypt_password(password)
            except RuntimeError:
                password_to_store = password
        # If key not available, store plaintext as fallback

        c.execute("INSERT INTO accounts (account_id, email, password, ban_start, duration_days, notes) VALUES (?, ?, ?, ?, ?)",
                  (acc_id[:100], email[:200], password_to_store[:200], ban_start, duration_int, notes[:500] if notes else None))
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


def _find_index_html() -> str:
    """Find index.html relative to the executable or script location."""
    if os.path.exists("index.html"):
        return os.path.abspath("index.html")

    exe_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
    index_in_exe_dir = os.path.join(exe_dir, "index.html")
    if os.path.exists(index_in_exe_dir):
        return index_in_exe_dir

    index_internal = os.path.join(exe_dir, "_internal", "index.html")
    if os.path.exists(index_internal):
        return index_internal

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