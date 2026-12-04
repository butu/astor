"""SQLite schema of Astor and its migrations.

The database is the single source of truth (concept sections 2/4). Each migration is a step from
schema version n-1 to n; the current version is stored in ``PRAGMA user_version``. A migration that has been
shipped is never changed again – changes always come as a new migration at the end of ``MIGRATIONS``.

Terms:
- Files (``files``) are global, unique by their canonical path. The same file (e.g. a
  flat folder) can belong to several projects → assignment via ``project_files``.
- Each automatic pipeline step stores its version number (``header_version``,
  ``frame_metrics.version``). If a step changes, it is recomputed only for the affected files.
- Times are ISO 8601 text in UTC (``2026-11-04T19:30:00Z``).
"""
from __future__ import annotations

MIGRATIONS: list[str] = [
    # ---------------------------------------------------------------- 1: base schema (Astor 1.0)
    """
    CREATE TABLE projects (
        id            INTEGER PRIMARY KEY,
        name          TEXT NOT NULL UNIQUE COLLATE NOCASE,
        folder        TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- folder name under <workdir>/projects/
        description   TEXT NOT NULL DEFAULT '',
        object        TEXT,                                   -- sky object (from headers or from the user)
        cover_asset_id INTEGER REFERENCES assets(id) ON DELETE SET NULL,
        created_at    TEXT NOT NULL,
        opened_at     TEXT,
        stacked_at    TEXT
    );

    -- fields (mosaic panels). For now exactly one per project in the UI.
    CREATE TABLE fields (
        id          INTEGER PRIMARY KEY,
        project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        name        TEXT NOT NULL,
        created_at  TEXT NOT NULL,
        UNIQUE (project_id, name)
    );

    -- telescope + camera: for calibration matching and the warning about foreign frames.
    CREATE TABLE setups (
        id            INTEGER PRIMARY KEY,
        telescope     TEXT NOT NULL DEFAULT '',
        camera        TEXT NOT NULL DEFAULT '',
        focal_length  REAL,
        pixel_size    REAL,
        name          TEXT,
        UNIQUE (telescope, camera)
    );

    CREATE TABLE source_folders (
        id          INTEGER PRIMARY KEY,
        project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        path        TEXT NOT NULL,
        added_at    TEXT NOT NULL,
        checked_at  TEXT,                                     -- last complete pass of step 1
        online      INTEGER NOT NULL DEFAULT 1,               -- 0 = source offline (NAS off, disk unplugged)
        UNIQUE (project_id, path)
    );

    -- step 1 (discover) fills path/size/mtime_ns, step 2 (headers) the header columns,
    -- step 3 (measure) checksum and frame_metrics.
    CREATE TABLE files (
        id              INTEGER PRIMARY KEY,
        path            TEXT NOT NULL UNIQUE,                 -- canonical path (normcase + realpath)
        size            INTEGER NOT NULL,
        mtime_ns        INTEGER NOT NULL,
        checksum        TEXT,                                 -- SHA-256 of the content, computed in step 3
        discovered_at   TEXT NOT NULL,
        missing_since   TEXT,                                 -- set while the file is missing
        excluded_dir    INTEGER NOT NULL DEFAULT 0,           -- lies in a folder like _rejected, _alt …
        header_version  INTEGER,                              -- NULL = header not read yet
        header_error    TEXT,
        type            TEXT,                                 -- light | flat | bias | dark | darkflat | unknown
        is_master       INTEGER NOT NULL DEFAULT 0,
        source          TEXT,                                 -- nina | asiair | ekos | …
        object          TEXT,
        filter          TEXT,
        filter_kind     TEXT,
        exposure        REAL,
        gain            REAL,
        "offset"        REAL,
        readout         TEXT,
        binning         INTEGER,
        width           INTEGER,
        height          INTEGER,
        bayer           TEXT,
        ccd_temp        REAL,
        date_obs        TEXT,
        night           TEXT,                                 -- evening date of the observing night (local)
        setup_id        INTEGER REFERENCES setups(id) ON DELETE SET NULL,
        meta_json       TEXT                                  -- complete FrameMeta
    );
    CREATE INDEX files_checksum ON files(checksum);
    CREATE INDEX files_size ON files(size, mtime_ns);

    -- which file belongs to which project (and field), found via which source folder.
    CREATE TABLE project_files (
        project_id        INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        file_id           INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
        source_folder_id  INTEGER REFERENCES source_folders(id) ON DELETE SET NULL,
        field_id          INTEGER REFERENCES fields(id) ON DELETE SET NULL,
        PRIMARY KEY (project_id, file_id)
    );
    CREATE INDEX project_files_file ON project_files(file_id);

    CREATE TABLE frame_metrics (
        file_id      INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
        version      INTEGER NOT NULL,                        -- analysis version
        measured_at  TEXT NOT NULL,
        nstars       INTEGER,
        fwhm         REAL,
        ecc          REAL,
        bg           REAL,
        noise        REAL,
        snr          REAL,
        hotpixels    INTEGER,
        thumb        TEXT,                                    -- file name in the preview cache (system/)
        data_json    TEXT                                     -- complete measurement row
    );

    -- nights or capture blocks of a project.
    CREATE TABLE sessions (
        id          INTEGER PRIMARY KEY,
        project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        night       TEXT NOT NULL,
        filter      TEXT NOT NULL DEFAULT '',
        setup_id    INTEGER REFERENCES setups(id) ON DELETE SET NULL,
        started_at  TEXT,
        ended_at    TEXT,
        UNIQUE (project_id, night, filter, setup_id)
    );

    -- use / don't use / marked for deletion – always with a plain-text reason.
    CREATE TABLE file_status (
        project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        file_id     INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
        status      TEXT NOT NULL CHECK (status IN ('use', 'skip', 'delete')),
        origin      TEXT NOT NULL CHECK (origin IN ('auto', 'manual')),
        reason      TEXT NOT NULL DEFAULT '',
        decided_at  TEXT NOT NULL,
        PRIMARY KEY (project_id, file_id)
    );

    CREATE TABLE stacks (
        id                 INTEGER PRIMARY KEY,
        project_id         INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        field_id           INTEGER REFERENCES fields(id) ON DELETE SET NULL,
        name               TEXT NOT NULL,                     -- e.g. "2026-11-04 Ha 12h30"
        folder             TEXT NOT NULL,                     -- folder under the project folder
        status             TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
        created_at         TEXT NOT NULL,
        finished_at        TEXT,
        run_label          TEXT,                              -- filter or run (RGB, Ha, OIII …)
        frames             INTEGER,
        exposure_s         REAL,
        nights             INTEGER,
        settings_json      TEXT,                              -- all WBPP settings with their reasons
        pixinsight_version TEXT,
        wbpp_version       TEXT,
        reference_file_id  INTEGER REFERENCES files(id) ON DELETE SET NULL,
        quality_json       TEXT,                              -- FWHM, noise, stars, eccentricity, gradient
        size_bytes         INTEGER,
        note               TEXT NOT NULL DEFAULT '',
        error              TEXT
    );
    CREATE INDEX stacks_project ON stacks(project_id, created_at);

    CREATE TABLE stack_files (
        stack_id  INTEGER NOT NULL REFERENCES stacks(id) ON DELETE CASCADE,
        file_id   INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
        weight    REAL,
        PRIMARY KEY (stack_id, file_id)
    );

    -- master calibration files created by WBPP, reusable as long as the key is the same.
    CREATE TABLE masters (
        id          INTEGER PRIMARY KEY,
        project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        type        TEXT NOT NULL CHECK (type IN ('bias', 'dark', 'flat', 'darkflat')),
        path        TEXT NOT NULL,
        key         TEXT NOT NULL,                            -- hash of source checksums + relevant settings
        key_json    TEXT NOT NULL,                            -- the same components, readable
        created_at  TEXT NOT NULL,
        UNIQUE (project_id, key)
    );

    CREATE TABLE stack_masters (
        stack_id   INTEGER NOT NULL REFERENCES stacks(id) ON DELETE CASCADE,
        master_id  INTEGER NOT NULL REFERENCES masters(id) ON DELETE CASCADE,
        PRIMARY KEY (stack_id, master_id)
    );

    -- processed and foreign images (JPEG, TIFF, PSD, XISF …); stack_id NULL = belongs to the whole project.
    CREATE TABLE assets (
        id             INTEGER PRIMARY KEY,
        project_id     INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        stack_id       INTEGER REFERENCES stacks(id) ON DELETE SET NULL,
        path           TEXT NOT NULL,
        checksum       TEXT,
        size           INTEGER,
        added_at       TEXT NOT NULL,
        missing_since  TEXT,
        owned          INTEGER NOT NULL DEFAULT 0,            -- 1 = created by Astor (may delete it)
        UNIQUE (project_id, path)
    );

    -- stacking plan per project (step 5): generated automatically, user changes kept separately in edits_json,
    -- so that a recomputation never overwrites them.
    CREATE TABLE plans (
        project_id  INTEGER PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
        version     INTEGER NOT NULL,
        created_at  TEXT NOT NULL,
        plan_json   TEXT NOT NULL,
        edits_json  TEXT NOT NULL DEFAULT '{}'
    );

    -- basis of the history (global and per project).
    CREATE TABLE events (
        id          INTEGER PRIMARY KEY,
        at          TEXT NOT NULL,
        project_id  INTEGER REFERENCES projects(id) ON DELETE CASCADE,
        kind        TEXT NOT NULL,
        data_json   TEXT NOT NULL DEFAULT '{}'
    );
    CREATE INDEX events_at ON events(at);
    CREATE INDEX events_project ON events(project_id, at);
    """,
    # ---------------------------------------------------------------- 2: gallery (new UI, part 2)
    """
    -- 1 = removed from the gallery (the file stays; the watcher does not pick it up again)
    ALTER TABLE assets ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0;
    -- size + modification time at the last look: new thumbnail when the file changes
    ALTER TABLE assets ADD COLUMN mtime_ns INTEGER;
    CREATE INDEX assets_stack ON assets(stack_id);
    """,
    # ---------------------------------------------------------------- 3: image type per source folder
    """
    -- NULL = detect from the header (light, dark, flat …); otherwise every image in the folder counts as this
    -- type (e.g. DSLR captures or FITS without IMAGETYP in a folder with only flats)
    ALTER TABLE source_folders ADD COLUMN frame_type TEXT;
    """,
]

SCHEMA_VERSION = len(MIGRATIONS)
