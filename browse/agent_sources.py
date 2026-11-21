"""Read Codex and Antigravity session indexes and allowlisted activity fields."""

import calendar
from contextlib import closing
import json
import os
from pathlib import Path
import posixpath
import re
import sqlite3
import time
from urllib.parse import unquote, urlsplit


def identifier(value):
    return value if isinstance(value, str) and re.fullmatch(r"[\w.<>:/+-]{1,120}", value, re.ASCII) else None


def path_key(path):
    """Compare Windows paths, their WSL spellings and local file URIs."""
    if not isinstance(path, str) or not path:
        return ""
    if path.startswith("file://"):
        uri = urlsplit(path)
        if uri.netloc not in ("", "localhost"):
            return ""
        path = unquote(uri.path)
    path = path.replace("\\", "/")
    if re.match(r"^//\?/[a-z]:/", path, re.IGNORECASE):
        path = path[4:]
    wsl = re.match(r"^/mnt/([a-z])(/.*)$", path, re.IGNORECASE)
    if wsl:
        path = wsl.group(1) + ":" + wsl.group(2)
    if re.match(r"^/[a-z]:/", path, re.IGNORECASE):
        path = path[1:]
    path = posixpath.normpath(path)
    return path.lower() if re.match(r"^[a-z]:/", path, re.IGNORECASE) else path


def in_workspace(path, cwd, base=None):
    candidate, root = path_key(path), path_key(cwd)
    if candidate and base and not posixpath.isabs(candidate) and not re.match(r"^[a-z]:/", candidate):
        candidate = path_key(posixpath.join(path_key(base), candidate))
    return bool(root) and (candidate == root or candidate.startswith(root.rstrip("/") + "/"))


def _json(value):
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return None


def _query(db, sql):
    try:
        with closing(sqlite3.connect(db.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as conn:
            return conn.execute(sql).fetchall()
    except sqlite3.Error:
        return []


def _stat_log(path, under):
    try:
        actual = path.resolve()
        actual.relative_to(under.resolve())
        return actual.stat() if actual.is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None


def sessions(cwd, home, live_within):
    """Sessions with this indexed workspace. Match parent-owned activity separately."""
    here = path_key(cwd)
    codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") if home is None else Path(home) / ".codex"
    antigravity = Path(home or Path.home()) / ".gemini" / "antigravity"
    now = time.time()
    out = []
    databases = sorted(codex.glob("state_*.sqlite"), reverse=True)
    for db in databases:
        rows = _query(db, "SELECT id, rollout_path, cwd, updated_at, model FROM threads WHERE archived=0")
        for sid, path, work, updated, model in rows:
            if path_key(work) != here or not identifier(sid) or not isinstance(path, str):
                continue
            log = Path(path)
            st = _stat_log(log, codex / "sessions")
            stamp = updated if isinstance(updated, (int, float)) else 0
            modified = st.st_mtime if st else 0
            out.append({"id": "codex:" + sid, "path": str(log) if st else None, "provider": "codex",
                        "size": st.st_size if st else 0, "mtime": int(max(modified, stamp)),
                        "title": None, "model": identifier(model), "live": now - modified < live_within})
        if rows:
            break
    for sid, workspaces, changed, running, killed, steps in _query(
            antigravity / "conversation_summaries.db",
            "SELECT conversation_id, workspace_uris, last_modified_time, not_fully_idle, killed, step_count "
            "FROM conversation_summaries"):
        workspaces = _json(workspaces)
        if not isinstance(workspaces, list) or here not in {path_key(w) for w in workspaces}:
            continue
        if not isinstance(sid, str) or not re.fullmatch(r"[a-zA-Z0-9-]+", sid):
            continue
        log = antigravity / "brain" / sid / ".system_generated" / "logs" / "transcript.jsonl"
        st = _stat_log(log, antigravity / "brain")
        try:
            stamp = calendar.timegm(time.strptime(changed[:19], "%Y-%m-%dT%H:%M:%S"))
        except (ValueError, TypeError):
            stamp = 0
        out.append({"id": "antigravity:" + sid, "path": str(log) if st else None,
                    "provider": "antigravity", "size": st.st_size if st else 0,
                    "mtime": int(max(st.st_mtime if st else 0, stamp)), "title": None,
                    "steps": steps, "live": bool(running and not killed)})
    return out


def _event(ts, kind, tool=None, path=None, done=True):
    return {"t": ts, "kind": kind, "tool": tool, "path": path, "summary": None,
            "sidechain": False, "id": None, "error": None, "elapsed_s": None, "done": done}


def _target(args):
    args = _json(args) if isinstance(args, str) else args
    if not isinstance(args, dict):
        return None
    for field in ("file_path", "path", "Path", "workdir", "cwd"):
        path = args.get(field)
        if isinstance(path, str) and 0 < len(path) < 1024 and not any(c in path for c in "\r\n\x00"):
            return path
    return None


def events(lines, provider):
    """Tool names, path arguments, timing and model IDs. No prompts or output."""
    out, pending, model = [], {}, None
    for line in lines:
        rec = _json(line)
        if not isinstance(rec, dict):
            continue
        kind = rec.get("type")
        if provider == "antigravity":
            created = rec.get("created_at")
            ts = created[:19] + "Z" if isinstance(created, str) else None
            model = identifier(rec.get("model")) or model
            if kind == "USER_INPUT":
                out.append(_event(ts, "turn"))
            if kind == "PLANNER_RESPONSE":
                calls = rec.get("tool_calls")
                for call in calls if isinstance(calls, list) else []:
                    if isinstance(call, dict) and identifier(call.get("name")):
                        out.append(_event(ts, "tool", call["name"], _target(call.get("args")),
                                          done=rec.get("status") in ("DONE", "ERROR", "CANCELED")))
                if not calls and rec.get("status") == "DONE":
                    out.append(_event(ts, "say"))
            continue

        payload = rec.get("payload")
        if not isinstance(payload, dict):
            continue
        ts, step = rec.get("timestamp"), payload.get("type")
        if kind == "turn_context":
            model = identifier(payload.get("model")) or model
        if kind == "event_msg" and step == "task_complete":
            out.append(_event(ts, "say"))
        if kind == "event_msg" and step == "item_completed":
            item = payload.get("item")
            if isinstance(item, dict) and item.get("type") == "CommandExecution":
                path = _target(item)
                if path:
                    out.append(_event(ts, "scope", path=path))
        if kind != "response_item":
            continue
        if step == "message" and payload.get("role") == "user":
            out.append(_event(ts, "turn"))
        elif step == "message" and payload.get("role") == "assistant" and payload.get("phase") == "final_answer":
            out.append(_event(ts, "say"))
        elif step in ("function_call", "custom_tool_call") and identifier(payload.get("name")):
            ev = _event(ts, "tool", payload["name"], _target(payload.get("arguments")), done=False)
            out.append(ev)
            call_id = identifier(payload.get("call_id"))
            if call_id:
                pending[call_id] = ev
        elif step in ("function_call_output", "custom_tool_call_output"):
            ev = pending.pop(identifier(payload.get("call_id")), None)
            if ev:
                ev["done"] = True
    return out, model
