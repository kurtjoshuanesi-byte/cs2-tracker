# CS2 Tracker - Project Context & Architecture

## Project Goal
A Windows desktop application for tracking CS2 account cooldowns (G2G = "Good to Go" status). Built with Python/FastAPI backend, SQLite, and a webview-based frontend. Packaged via PyInstaller.

## Tech Stack
- **Backend**: FastAPI + Uvicorn (localhost:8000)
- **Frontend**: Single-page HTML/JS served by FastAPI (Tailwind CSS via CDN)
- **Database**: SQLite (`accounts.db`) - accounts, ban_history, settings, auth_tokens
- **Desktop Wrapper**: `webview` + `pystray` (system tray)
- **Packaging**: PyInstaller (`.spec` files: `cs2-tracker.spec`, `desktop_app.spec`, `CS2Tracker.spec`)
- **Installer**: Inno Setup (`CS2Tracker.iss`) + build script (`build_installer.bat`)
- **Auth**: 4-digit PIN with PBKDF2 hashing, token-based session (7-day TTL)

## Key Features
1. **Account Management**: CRUD for accounts (ID, password, email, ban_start, duration_days, notes)
2. **Cooldown Tracking**: Real-time countdown to "Ready to Play" status
3. **Notifications**: 
   - Desktop notifications via system tray (1 day, 2 hours, 10 min, ready)
   - Audio beep alerts
   - DND/Quiet Hours support
4. **Ban History**: Archives previous bans when ban_start is changed
4. **CSV Import/Export**: Bulk data operations
5. **Bulk Delete**: Multi-select with confirmation
6. **System Tray**: Minimize to tray, native notifications, single-instance mutex

## Project Structure
```
cs2-tracker/
├── desktop_app.py       # Entry point: server + webview + tray + notification worker
├── main.py              # FastAPI app: API routes, DB, auth, workers
├── index.html           # Frontend (served at /)
├── app.ico              # App icon
├── *.spec               # PyInstaller configs
├── CS2Tracker.iss       # Inno Setup installer script
├── build_installer.bat  # Build automation script
├── accounts.db          # SQLite database (created at runtime)
├── backups/             # Auto CSV backups (hourly)
└── CLAUDE.md            # This file
```

## Current State
- **Version**: 1.0.0 (in index.html, CS2Tracker.iss, build_installer.bat)
- **Default PIN**: 1234 (hashed on first run)
- **Database**: Auto-initialized with tables for accounts, ban_history, settings, auth_tokens
- **Workers**: Backup (hourly), token cleanup (hourly), notification checker (30s)

## Rebranding Goals (from user)
- [x] App name: Keep as "CS2 Tracker" (no change)
- [x] Update UI colors/theme → **Dark Green/Amber** (slate base, green accents, amber warnings) - **index.html DONE**
- [x] Update docs/index.html (mirror) - **DONE**
- [x] Update window title, tray tooltip, notification titles - **VERIFIED: No changes needed (name unchanged)**
- [x] Update PyInstaller output names - **VERIFIED: No changes needed (name unchanged)**
- [x] Update all references in code and HTML - **COMPLETE**
- [x] Fix Inno Setup .iss script - **FIXED: Removed invalid `Languages=english` from [Setup], updated version to 1.0.0, copyright to 2026**
- [x] Sync build_installer.bat default version - **UPDATED: 1.6.0 → 1.0.0**
- [x] Clean Inno Setup deprecations - **DONE: x64→x64os, {pf}→{commonpf}, removed legacy Quick Launch, removed unused DataDir**

## Frontend Design Overhaul (v1.1.0)
- [x] **Design Plan Created** — `CS2_TRACKER_DESIGN_PLAN.md` with tactical scoreboard concept
- [x] **Typography**: Single family — JetBrains Mono (variable, 400/500/700/800) for ALL text
- [x] **Color System**: CSS custom properties — `void` `#0a0a0a`, `charcoal` `#141414`, `graphite` `#1e1e1e`, `ct-green` `#00e676`, `t-orange` `#ff6b35`, `danger-red` `#ff3355`, `muted` `#888888`, `bright` `#ffffff`
- [x] **Layout**: Tactical scoreboard — left-aligned, compact density (32px rows), no decorative cards/shadows
- [x] **Semantic Colors**: CT-green = Ready, T-orange = Cooldown/Banned, Danger-red = Expired/Delete
- [x] **Motion**: Only on state change (countdown tick, banned→ready flash, modal slide, toast) — reduced-motion respected
- [x] **Accessibility**: Focus rings, ARIA labels, contrast ratios (AA+), prefers-color-scheme light mode support
- [x] **Modals**: Slide-in side panels (not centered overlays) — 360px/400px/520px max widths
- [x] **Table**: Fixed layout, monospace data, hairline graphite dividers, sticky select+ID cols on mobile
- [x] **Stats**: Inline pills (not cards) — `TOTAL: 12  BANNED: 3  READY: 9`
- [x] **Copy**: Player-facing language — "Ready to Play", "Cooldown", "Quiet Hours"

---

## Workflow Rules (Enforced)
1. **Update CLAUDE.md after EVERY task** - document what was done and what's next
2. **Stage & commit after every task**: `git add . && git commit -m "<clear message>"`
3. **NEVER run git push** - user handles pushes manually
4. **One task per reply** - complete one task, update CLAUDE.md, commit, then stop

---

## Current Step / Next Step
**Current Step**: **FRONTEND DESIGN OVERHAUL COMPLETE** ✅ (v1.1.0)
- Design plan created: `CS2_TRACKER_DESIGN_PLAN.md` (tactical scoreboard concept)
- index.html completely rewritten with:
  - JetBrains Mono typography (single family, all text)
  - CSS custom property color system (void/charcoal/graphite/ct-green/t-orange/danger-red/muted/bright)
  - Tactical scoreboard layout: left-aligned, compact (32px rows), no decorative cards
  - Semantic CT/T/Danger color coding (Ready=green, Banned=orange, Expired=red)
  - Motion only on state change (countdown, modals, toasts) — reduced-motion respected
  - Accessibility: focus rings, ARIA labels, AA+ contrast, light mode support
  - Slide-in side panel modals (not centered overlays)
  - Fixed-layout table with monospace data, hairline dividers
  - Inline stat pills (not cards)
  - Player-facing copy ("Cooldown", "Quiet Hours", "Ready to Play")
- docs/index.html synced with same design system
- build_installer.bat updated: default version 1.1.0, uses CS2Tracker.spec, cleans Output/, removes unused spec files
- CS2Tracker.iss updated to v1.1.0
- Unused spec files (cs2-tracker.spec, desktop_app.spec) to be removed on next build

**Next Step**: Implement priority security fixes (P0/P1):
1. Force PIN setup on first run (remove hardcoded '1234')
2. Encrypt password column at rest (PIN-derived key)
3. Fix duplicate `pin_attempts` variable in main.py
4. Remove debug prints or gate behind debug flag

Then build and release next version:
```cmd
cd cs2-tracker
build_installer.bat 1.1.0
# Then upload CS2Tracker_Setup_v1.1.0.exe to GitHub Releases, tag v1.1.0
```