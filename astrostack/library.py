"""Projects and source folders in the database.

A project has a name, an optional description, any number of source folders and exactly one field (mosaic
panels come later). The project folder under ``projects/`` is created with the project and renamed with it.
"""
from __future__ import annotations

import json
import os

from . import db as dbm
from .workspace import Workspace
from .i18n import tr


class LibraryError(ValueError):
    pass


def _norm_folder(path: str) -> str:
    p = (path or "").strip().strip('"')
    if not p:
        raise LibraryError(tr("No folder given."))
    p = os.path.abspath(os.path.expanduser(p))
    return p.rstrip("\\/") or p


def create_project(db: dbm.Database, ws: Workspace, name: str, description: str = "",
                   folders: list[str] | None = None, folder_types: dict | None = None) -> int:
    name = (name or "").strip()
    if not name:
        raise LibraryError(tr("Please enter a project name."))
    if db.one("SELECT 1 FROM projects WHERE name = ?", (name,)):
        raise LibraryError(tr("A project with this name already exists: ") + name)
    taken = {r[0] for r in db.query("SELECT folder FROM projects")}
    folder = ws.unique_folder(name, taken)
    now = dbm.now()
    with db.transaction():
        cur = db.execute("INSERT INTO projects (name, folder, description, created_at, opened_at) "
                         "VALUES (?, ?, ?, ?, ?)", (name, folder, description or "", now, now))
        pid = int(cur.lastrowid)
        db.execute("INSERT INTO fields (project_id, name, created_at) VALUES (?, 'Hauptfeld', ?)", (pid, now))
        for f in folders or []:
            _add_folder(db, pid, f, (folder_types or {}).get(f))
        db.event("project_created", pid, json.dumps({"name": name}))
    os.makedirs(ws.project_dir(folder), exist_ok=True)
    return pid


FRAME_TYPES = ("light", "flat", "dark", "bias")       # fixed image type of a source folder (None = automatic)


def check_frame_type(frame_type) -> str | None:
    if frame_type in (None, "", "auto"):
        return None
    if frame_type not in FRAME_TYPES:
        raise LibraryError(tr("Unknown image type: %s (allowed: auto, %s)") % (frame_type, ", ".join(FRAME_TYPES)))
    return frame_type


def _add_folder(db: dbm.Database, pid: int, path: str, frame_type: str | None = None) -> int:
    path = _norm_folder(path)
    frame_type = check_frame_type(frame_type)
    row = db.one("SELECT id, frame_type FROM source_folders WHERE project_id = ? AND path = ?", (pid, path))
    if row:
        if frame_type and frame_type != row["frame_type"]:      # added again with a type: take it over
            _set_type(db, pid, int(row["id"]), frame_type)
        return int(row[0])
    cur = db.execute("INSERT INTO source_folders (project_id, path, added_at, frame_type) VALUES (?, ?, ?, ?)",
                     (pid, path, dbm.now(), frame_type))
    db.event("folder_added", pid, json.dumps({"path": path, "frame_type": frame_type}))
    return int(cur.lastrowid)


def add_folders(db: dbm.Database, pid: int, paths: list[str], frame_type: str | None = None) -> list[int]:
    get_project(db, pid)
    with db.transaction():
        return [_add_folder(db, pid, p, frame_type) for p in paths]


def _set_type(db: dbm.Database, pid: int, folder_id: int, frame_type: str | None) -> None:
    db.execute("UPDATE source_folders SET frame_type = ? WHERE id = ?", (frame_type, folder_id))
    # read the headers of its images again: a fixed type is applied there, “automatic” detects anew
    db.execute("UPDATE files SET header_version = NULL WHERE id IN (SELECT file_id FROM project_files "
               "WHERE project_id = ? AND source_folder_id = ?)", (pid, folder_id))
    path = db.value("SELECT path FROM source_folders WHERE id = ?", (folder_id,))
    db.event("folder_type", pid, json.dumps({"path": path, "frame_type": frame_type}))


def set_folder_type(db: dbm.Database, pid: int, folder_id: int, frame_type: str | None) -> None:
    """Image type of a source folder: None = detect from the header, otherwise all images count as this type."""
    frame_type = check_frame_type(frame_type)
    row = db.one("SELECT frame_type FROM source_folders WHERE id = ? AND project_id = ?", (folder_id, pid))
    if not row:
        raise LibraryError(tr("Folder does not belong to this project."))
    if row["frame_type"] == frame_type:
        return
    with db.transaction():
        _set_type(db, pid, folder_id, frame_type)


def remove_folder(db: dbm.Database, pid: int, folder_id: int) -> None:
    """Remove a source folder. Its files then no longer belong to the project; the files themselves stay."""
    row = db.one("SELECT path FROM source_folders WHERE id = ? AND project_id = ?", (folder_id, pid))
    if not row:
        raise LibraryError(tr("Folder does not belong to this project."))
    with db.transaction():
        db.execute("DELETE FROM project_files WHERE project_id = ? AND source_folder_id = ?", (pid, folder_id))
        db.execute("DELETE FROM source_folders WHERE id = ?", (folder_id,))
        db.event("folder_removed", pid, json.dumps({"path": row[0]}))


def get_project(db: dbm.Database, pid: int):
    row = db.one("SELECT * FROM projects WHERE id = ?", (pid,))
    if not row:
        raise LibraryError(tr("Project not found: %s") % pid)
    return row


def find_project(db: dbm.Database, key) -> int:
    """Find a project by id, name (case-insensitive) or object."""
    if isinstance(key, int) or (isinstance(key, str) and key.isdigit()):
        return int(get_project(db, int(key))["id"])
    k = (key or "").strip()
    for sql in ("SELECT id FROM projects WHERE name = ? COLLATE NOCASE",
                "SELECT id FROM projects WHERE object = ? COLLATE NOCASE"):
        rows = db.query(sql, (k,))
        if len(rows) == 1:
            return int(rows[0][0])
    raise LibraryError(tr("Project not found: ") + k)


def rename_project(db: dbm.Database, ws: Workspace, pid: int, new_name: str) -> str:
    """Rename a project, its folder too. → new folder name"""
    p = get_project(db, pid)
    new_name = (new_name or "").strip()
    if not new_name:
        raise LibraryError(tr("Please enter a project name."))
    if new_name == p["name"]:
        return p["folder"]
    other = db.one("SELECT id FROM projects WHERE name = ? AND id != ?", (new_name, pid))
    if other:
        raise LibraryError(tr("A project with this name already exists: ") + new_name)
    taken = {r[0] for r in db.query("SELECT folder FROM projects WHERE id != ?", (pid,))}
    from .workspace import folder_name
    wanted = folder_name(new_name)
    folder = wanted if wanted.lower() == p["folder"].lower() else ws.unique_folder(new_name, taken)
    ws.rename_folder(p["folder"], folder)                     # the folder first: if it fails, everything stays
    with db.transaction():
        db.execute("UPDATE projects SET name = ?, folder = ? WHERE id = ?", (new_name, folder, pid))
        db.event("project_renamed", pid, json.dumps({"old": p["name"], "new": new_name}))
    return folder


def set_description(db: dbm.Database, pid: int, text: str) -> None:
    get_project(db, pid)
    with db.transaction():
        db.execute("UPDATE projects SET description = ? WHERE id = ?", (text or "", pid))


def touch_opened(db: dbm.Database, pid: int) -> None:
    with db.transaction():
        db.execute("UPDATE projects SET opened_at = ? WHERE id = ?", (dbm.now(), pid))


def list_projects(db: dbm.Database) -> list[dict]:
    rows = db.query("""
        SELECT p.id, p.name, p.folder, p.description, p.object, p.created_at, p.opened_at, p.stacked_at,
               (SELECT COUNT(*) FROM source_folders s WHERE s.project_id = p.id) AS folders,
               (SELECT COUNT(*) FROM source_folders s WHERE s.project_id = p.id AND s.online = 0) AS offline
        FROM projects p ORDER BY COALESCE(p.opened_at, p.created_at) DESC, p.id DESC""")
    return [dict(r) for r in rows]


# ---------------------------------------------------------------- projects taken off the list
# deliberately a small file instead of a column: no new schema, an older version still opens the database
# (and then simply shows all projects).

def _hidden_file(ws: Workspace) -> str:
    return os.path.join(ws.system, "ausgeblendet.json")


def _hidden(ws: Workspace) -> dict:
    try:
        with open(_hidden_file(ws), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def hidden_ids(db: dbm.Database, ws: Workspace) -> set[int]:
    """Hidden projects. The creation time must match – after restoring a backup the same number can be another
    project."""
    h = _hidden(ws)
    if not h:
        return set()
    return {int(r["id"]) for r in db.query("SELECT id, created_at FROM projects") if h.get(str(r["id"])) == r["created_at"]}


def set_hidden(db: dbm.Database, ws: Workspace, pid: int, hidden: bool) -> None:
    h = _hidden(ws)
    if hidden:
        h[str(pid)] = db.value("SELECT created_at FROM projects WHERE id = ?", (pid,))
    else:
        h.pop(str(pid), None)
    tmp = _hidden_file(ws) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(h, fh)
    os.replace(tmp, _hidden_file(ws))
