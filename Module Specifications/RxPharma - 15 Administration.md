# Module 15 · Administration

**Context:** Cross‑cutting establishment & operations · **Workspace:** Settings · **Milestone:** M0 (foundation) → extended per feature · **References:** [Index & Conventions](RxPharma%20-%2000%20Index%20&%20Conventions.md).

### 1. Purpose
The thin operational spine: **users and the accountable pharmacist**, licence master, device setup, backup/restore & integrity, sync settings, and configuration. Deliberately minimal — a pharmacy is not an enterprise — but it carries the **accountability, security, and recoverability** the whole system rests on (DC‑11, ADR‑022/023).

### 2. Responsibilities
- Manage users/roles and bind every command to an **accountable actor** (pharmacist role for safety actions).
- Hold licence/establishment master and device registry setup (with Hardware, Module 14).
- Own **backup/restore**, startup **integrity check**, and encryption‑at‑rest configuration.
- Manage layered configuration and (optional) sync settings; store secrets in the OS keychain.

### 3. Owned entities
User/Pharmacist (identity & roles) · Device registration (with Module 14) · Config · Backup snapshots · (Establishment/Licence master shared read with Compliance E26).

### 4. Screens
**Settings** (`SCREENS.settings`): users & roles, licence/establishment, devices (scanner/printer/sensor), backup/restore & integrity status, sync on/off, printer/scanner setup. Not a daily destination.

### 5. State machines
- **User:** `Invited → Active → (Suspended | Removed)`.
- **Backup:** `Scheduled → Snapshotting → (Verified | Failed)`; **Restore:** `Requested → Restoring → Verified`.
- **Integrity check:** `Idle → Checking → (OK | Mismatch → LoudReadinessFailure)`.

### 6. Events
**Publishes:** `UserUpserted`, `RoleChanged`, `DeviceRegistered`, `BackupTaken`, `RestorePerformed`, `IntegrityCheckFailed`, `ConfigChanged`. **Consumes:** device events (Module 14); referenced by every module for `actor`/role checks.

### 7. Commands
`admin.upsertUser` · `admin.setRole` · `admin.registerDevice` · `admin.backupNow` · `admin.restore` · `admin.runIntegrityCheck` · `admin.setConfig` · `admin.setSync`.

### 8. Queries
`admin.getUsers` · `admin.getLicence` · `admin.getDevices` · `admin.getBackups` · `admin.getIntegrityStatus` · `admin.getConfig`.

### 9. Database tables
`users` (`name`,`role`,`status`) · `device_config` (with Module 14) · `config` (per‑device settings) · `backups` (`taken_at`,`hash`,`status`). Secrets/keys are in the **OS keychain**, never in tables or config files (ADR‑022). Config/backup metadata is operational; the event log remains the truth.

### 10. Dependencies
Kernel; **Hardware** (Module 14) for devices; **Compliance** (shares licence E26); referenced by all modules for accountable identity & roles. Composition‑root wiring lives here/`/app`.

### 11. External interfaces
OS keychain (secrets), OS file system (encrypted backup snapshots), optional cloud relay settings (sync, ADR‑012). Encryption keys managed with a documented, secure recovery procedure.

### 12. Business rules
Every consequential command is bound to an **accountable actor**; **safety‑bearing actions require the pharmacist role** (DC‑11, Standards §10.4). Data and backups are **encrypted at rest**; secrets never leave the keychain (ADR‑022). Migrations run only behind a **verified backup** (ADR‑010/023). Config must have safe local defaults and never require the network (ADR‑001).

### 13. Validation rules
Role changes validated against a permission matrix; a restore requires a verified snapshot; config validated at startup (fail loud); no secret‑shaped values permitted in config (secret scanning). Backups verified by hash before being trusted.

### 14. Edge cases
Lost encryption key → documented secure recovery (never a silent backdoor). Corrupt backup → rejected, next snapshot used; loud alert. Integrity mismatch at startup → **readiness fails closed**, shop does not trade on corrupt data (PB‑4). Single‑user shop → one pharmacist role. Sync disabled → identical single‑PC behaviour (ADR‑012). Device removed → config updated, fallback engaged.

### 15. Performance requirements
Per C‑5. Startup integrity check samples the log tail + latest snapshot hash within the cold‑start budget (< 3 s total); backups are async and off the serving path.

### 16. Offline behaviour
Per C‑6 — **fully offline**; users, roles, licence, devices, config, backup/restore, and integrity all work with no network. Sync settings are optional.

### 17. Recovery behaviour
Per C‑7, and Administration **owns** the recovery substrate: encrypted snapshots (hourly + on close), per‑event checksums, startup verification, and a restore path. A verified backup gates every migration (ADR‑010/023).

### 18. Testing requirements
Unit (role matrix, config validation, backup/restore state, integrity logic). Integration (accountable actor enforced on commands; role guard on settle/disposition/withdraw). Security (keychain secrets, encryption‑at‑rest, no secret in config, capability allow‑list). Recovery (snapshot → restore → verify; integrity mismatch → loud readiness failure). Offline.

### 19. Acceptance criteria
Every command carries an accountable actor and safety actions require the pharmacist role; data and backups are encrypted at rest and secrets live only in the keychain; a corruption/integrity mismatch fails readiness closed rather than trading on bad data; restore from a verified snapshot works; sync‑off behaviour is identical to single‑PC; DoD per C‑8.
