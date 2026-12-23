"""Headless worker harnesses: Claude Code, Codex, Gemini CLI, or OpenAI-compatible HTTP.

A round gets the prompt, runs in the worker's checkout and must end with a
structured proposal matching PROPOSAL. External HTTP harnesses (`openai-compat`,
covering BNL BRAIN and local `flm` servers) receive bounded editable file
snapshots and return `file_edits` validated to remain strictly inside `cwd`.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

PROPOSAL = {
    "type": "object",
    "additionalProperties": False,
    "required": ["action", "summary", "observations", "hypotheses", "files_changed", "stop_reason", "question",
                 "experiment_gate", "experiment_parameters"],
    "properties": {
        "action": {"type": "string", "enum": ["patch", "stop", "experiment"],
                   "description": "patch: the checkout now holds a change to be checked; stop: cannot proceed; "
                                  "experiment: run one tracked gate with other parameters (diagnosis)"},
        "summary": {"type": "string", "description": "what was done or found, in two or three sentences"},
        "observations": {"type": "array", "items": {"type": "string"},
                         "description": "facts seen directly (test output, file contents), each one sentence"},
        "hypotheses": {"type": "array", "items": {"type": "string"},
                       "description": "inferences not yet confirmed, each one sentence"},
        "files_changed": {"type": "array", "items": {"type": "string"}},
        "stop_reason": {"type": "string", "description": "if action is stop: why; else empty"},
        "question": {"type": "string",
                     "description": "if action is stop: the question the engineer must answer; else empty"},
        "experiment_gate": {"type": "string", "description": "if action is experiment: the tracked gate; else empty"},
        "experiment_parameters": {"type": "string",
                                  "description": "if action is experiment: its parameters as a JSON object; else empty"},
    },
}

#: Claude's tool allowance: edit files, read, run the tests, look at git. No
#: other shell command, so no ssh, no job launch, no commit, no push.
#: Both shell tools are listed: on Windows the model often reaches for
#: PowerShell, and pilot 1's worker could not run its tests with Bash rules only.
_SHELL_OK = ["py -3 -m pytest:*", "python -m pytest:*", "python3 -m pytest:*",
             "git diff:*", "git status:*", "git log:*", "git show:*"]
CLAUDE_TOOLS = (["Read", "Edit", "Write", "Glob", "Grep"]
                + ["Bash(%s)" % c for c in _SHELL_OK] + ["PowerShell(%s)" % c for c in _SHELL_OK])


def gemini_exe():
    if os.environ.get("WORKER_GEMINI_EXE"):
        return os.environ["WORKER_GEMINI_EXE"]
    return shutil.which("gemini") or "gemini"


def _scrub_secret(text, secret):
    if not text:
        return ""
    if secret:
        return text.replace(secret, "[REDACTED]")
    return text


def _read_api_key(harness_cfg):
    cfg = harness_cfg or {}
    key_file = cfg.get("api_key_file")
    if key_file:
        with open(key_file, "r", encoding="utf-8-sig") as fh:
            raw = fh.read()
        m = re.search(r"^\s*(sk-[A-Za-z0-9_-]+)\s*$", raw, re.M)
        return m.group(1) if m else raw.strip()
    key_env = cfg.get("api_key_env")
    if key_env:
        return os.environ.get(key_env, "").strip()
    return os.environ.get("WORKER_OPENAI_API_KEY", "").strip()


def _extract_json_object(text):
    if isinstance(text, dict):
        return text
    if not isinstance(text, str):
        raise ValueError("expected JSON string or object")
    stripped = text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return json.loads(stripped)
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON object found in output")
    return json.loads(m.group(0))


def _token_total(obj):
    if not isinstance(obj, dict):
        return None
    usage = obj.get("usage")
    if isinstance(usage, dict):
        total = usage.get("total_tokens")
        if isinstance(total, (int, float)):
            return int(total)
        pt = usage.get("prompt_tokens") or usage.get("input_tokens") or 0
        ct = usage.get("completion_tokens") or usage.get("output_tokens") or 0
        if isinstance(pt, (int, float)) and isinstance(ct, (int, float)):
            return int(pt + ct)
    stats = obj.get("stats")
    if isinstance(stats, dict):
        total = stats.get("total_tokens")
        if isinstance(total, (int, float)):
            return int(total)
        models = stats.get("models")
        if isinstance(models, dict):
            acc = 0
            saw = False
            for mv in models.values():
                toks = (mv or {}).get("tokens") if isinstance(mv, dict) else None
                if isinstance(toks, dict) and isinstance(toks.get("total"), (int, float)):
                    acc += int(toks["total"])
                    saw = True
            if saw:
                return acc
    return None


def _openai_chat(harness_cfg, messages, model, timeout, json_mode=False):
    cfg = harness_cfg or {}
    base_url = cfg.get("base_url") or os.environ.get("WORKER_OPENAI_BASE_URL") or ""
    if not base_url.strip():
        raise ValueError("openai-compat requires base_url")
    secret = _read_api_key(cfg)
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model or cfg.get("model") or "default",
        "messages": messages,
        "temperature": 0,
        "max_tokens": int(cfg.get("max_tokens") or 4096),
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if cfg.get("endpoint") == "bnl-brain":
        payload["cache"] = {"no-cache": True}
    headers = {"Content-Type": "application/json"}
    if secret:
        headers["Authorization"] = "Bearer " + secret
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body_text = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", "replace")[:400]
        except Exception:
            pass
        raise RuntimeError(_scrub_secret("HTTP %s: %s" % (exc.code, err_body or exc.reason), secret))
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_scrub_secret("%s: %s" % (type(exc).__name__, exc), secret))
    body_text = _scrub_secret(body_text, secret)
    data = json.loads(body_text)
    choices = data.get("choices") or []
    content = ""
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        content = msg.get("content") or ""
    return _scrub_secret(content, secret), _token_total(data), data


def _apply_file_edits(cwd, file_edits):
    """Validate and apply {rel_path: content} strictly inside cwd.

    Returns (applied_paths, error_or_None). Refuses ALL writes if ANY path is unsafe.
    """
    if not isinstance(file_edits, dict):
        return [], "file_edits must be an object mapping relative path to full text"
    real_root = os.path.realpath(cwd)
    validated = []
    for rel, content in file_edits.items():
        if not isinstance(rel, str) or not rel.strip():
            return [], "unsafe file_edits path: empty path"
        if rel.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", rel):
            return [], "unsafe file_edits path (absolute): %r" % (rel,)
        norm = rel.replace("\\", "/")
        parts = norm.split("/")
        if ".." in parts or "." in parts or "" in parts:
            return [], "unsafe file_edits path (traversal/non-normalized): %r" % (rel,)
        target = os.path.realpath(os.path.join(real_root, *parts))
        if not (target == real_root or target.startswith(real_root + os.sep)):
            return [], "unsafe file_edits path (escapes cwd): %r" % (rel,)
        if not isinstance(content, str):
            return [], "unsafe file_edits content for %r (expected string)" % (rel,)
        validated.append((norm, target, content))
    applied = []
    for norm, target, content in validated:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        applied.append(norm)
    return applied, None


def run_plain(name, prompt, cwd, budget_usd, timeout, record_dir, model=None, shell=(), harness_cfg=None):
    """Condition B of the B-versus-C comparison: ONE ordinary headless session.

    No schema, no rounds: the request is plain text and the answer is the
    session's last message. `shell` adds command prefixes to the file tools and
    the test/git-read commands (the gate commands, so B can run the checks it is
    told about). Claude records stream-json, so its tool calls can be audited.
    -> dict(ok, text, cost_usd, turns, tokens, seconds, error, raw).
    """
    start = time.time()
    raw = os.path.join(record_dir, "harness.jsonl")
    last = os.path.join(record_dir, "last_message.txt")
    result = dict(ok=False, text="", cost_usd=None, turns=None, tokens=None, seconds=None, error=None, raw=raw)
    if name == "openai-compat":
        try:
            content, tokens, data = _openai_chat(
                harness_cfg,
                [{"role": "user", "content": prompt}],
                model=model,
                timeout=timeout,
                json_mode=False,
            )
            with open(raw, "w", encoding="utf-8") as out:
                out.write(json.dumps({"model": data.get("model"), "usage": data.get("usage"),
                                      "content": content}, sort_keys=True) + "\n")
            result.update(ok=True, text=content, tokens=tokens, turns=1,
                          seconds=round(time.time() - start, 1))
        except Exception as exc:  # noqa: BLE001
            result.update(seconds=round(time.time() - start, 1), error=str(exc))
        return result
    if name == "claude":
        allowed = CLAUDE_TOOLS + ["%s(%s)" % (tool, c) for c in shell for tool in ("Bash", "PowerShell")]
        cmd = [shutil.which("claude") or "claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
               "--no-session-persistence", "--max-budget-usd", "%.2f" % budget_usd, "--allowedTools"] + allowed
        if model:
            cmd += ["--model", model]
        stdin = None
    elif name == "codex":
        cmd = [codex_exe(), "exec", "-C", cwd, "--json", "-s", "workspace-write", "--skip-git-repo-check",
               "-o", last, "-"]
        if model:
            cmd[2:2] = ["-m", model]
        stdin = prompt.encode("utf-8")
    elif name == "gemini":
        cmd = [gemini_exe(), "-p", prompt, "--output-format", "json"]
        if model:
            cmd += ["-m", model]
        stdin = None
    else:
        raise ValueError("unknown harness %r" % name)
    try:
        with open(raw, "wb") as out, tempfile.TemporaryFile() as err:
            proc = subprocess.run(cmd, cwd=cwd, input=stdin, stdout=out, stderr=err, timeout=timeout)
            err.seek(0)
            stderr = err.read().decode("utf-8", "replace")[-2000:]
    except subprocess.TimeoutExpired:
        result.update(seconds=round(time.time() - start, 1), error="harness timeout after %ds" % timeout)
        return result
    result["seconds"] = round(time.time() - start, 1)
    events = []
    raw_text = open(raw, encoding="utf-8", errors="replace").read()
    for line in raw_text.splitlines():
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
    if name == "claude":
        final = next((e for e in reversed(events) if e.get("type") == "result"), None)
        if final is None:
            result["error"] = "no result event (rc %s): %s" % (proc.returncode, stderr[-300:])
            return result
        result.update(text=final.get("result") or "", cost_usd=final.get("total_cost_usd"),
                      turns=final.get("num_turns"))
        if final.get("subtype") != "success":
            result["error"] = "session ended %s" % final.get("subtype")
            return result
    elif name == "gemini":
        try:
            env_obj = _extract_json_object(raw_text)
        except ValueError:
            result["error"] = "no JSON output (rc %s): %s" % (proc.returncode, stderr[-300:])
            return result
        text_val = env_obj.get("response") or env_obj.get("result") or env_obj.get("text") or ""
        result.update(text=str(text_val), tokens=_token_total(env_obj))
        if proc.returncode != 0:
            result["error"] = "gemini exited rc=%s: %s" % (proc.returncode, stderr[-300:])
            return result
    else:
        result["tokens"] = sum(int((e.get("usage") or {}).get("input_tokens") or 0)
                               + int((e.get("usage") or {}).get("output_tokens") or 0)
                               for e in events if e.get("type") == "turn.completed")
        try:
            result["text"] = open(last, encoding="utf-8", errors="replace").read()
        except OSError:
            result["error"] = "no last message (rc %s): %s" % (proc.returncode, stderr[-300:])
            return result
    result["ok"] = True
    return result


def codex_exe():
    # WORKER_CODEX_EXE pins one build: Codex updates itself, and the B-versus-C
    # campaign of 2026-09-26 ran 6 of its Codex runs on 0.155 and 12 on 0.158.
    if os.environ.get("WORKER_CODEX_EXE"):
        return os.environ["WORKER_CODEX_EXE"]
    found = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "OpenAI", "Codex", "bin", "*", "codex.exe"))
    return sorted(found, key=os.path.getmtime)[-1] if found else shutil.which("codex")


def run(name, prompt, cwd, budget_usd, timeout, record_dir, model=None, transcript=False, harness_cfg=None):
    """-> dict(ok, proposal, cost_usd, turns, tokens, seconds, error, raw).

    transcript: record Claude's tool calls (stream-json) as well as its result,
    so a replay's audit can read what it looked at. Codex's --json always does.
    """
    start = time.time()
    raw = os.path.join(record_dir, "harness.jsonl")
    result = dict(ok=False, proposal=None, cost_usd=None, turns=None, tokens=None,
                  seconds=None, error=None, raw=raw)
    if name == "openai-compat":
        cfg = harness_cfg or {}
        req_keys = ", ".join(PROPOSAL["required"])
        sys_msg = (
            "Reply with ONLY a single JSON object containing all required keys: " + req_keys + ". "
            "Valid actions: patch, stop, experiment. "
            "When action is \"patch\", include \"file_edits\": {\"relative/path\": \"full file content\"} "
            "for every edited file inside the repository."
        )
        user_msg = prompt
        snapshots = cfg.get("_editable_files") or {}
        if snapshots:
            parts = [prompt, "", "EDITABLE FILE SNAPSHOTS:"]
            for rel in sorted(snapshots):
                parts += ["--- FILE: %s ---" % rel, snapshots[rel], "--- END FILE ---"]
            user_msg = "\n".join(parts)
        try:
            content, tokens, data = _openai_chat(
                cfg,
                [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
                model=model,
                timeout=timeout,
                json_mode=True,
            )
            with open(raw, "w", encoding="utf-8") as out:
                out.write(json.dumps({"model": data.get("model"), "usage": data.get("usage"),
                                      "content": content}, sort_keys=True) + "\n")
            result["tokens"] = tokens
            result["turns"] = 1
            result["seconds"] = round(time.time() - start, 1)
            prop = _extract_json_object(content)
            file_edits = prop.pop("file_edits", None)
            if prop.get("action") == "patch" and file_edits is not None:
                applied, edit_err = _apply_file_edits(cwd, file_edits)
                if edit_err:
                    result["error"] = edit_err
                    return result
                if applied and not prop.get("files_changed"):
                    prop["files_changed"] = applied
            result["proposal"] = prop
        except Exception as exc:  # noqa: BLE001
            result["seconds"] = round(time.time() - start, 1)
            result["error"] = str(exc)
            return result
        missing = [k for k in PROPOSAL["required"] if k not in result["proposal"]]
        if missing or result["proposal"].get("action") not in ("patch", "stop", "experiment"):
            result["error"] = "proposal does not match the schema: missing %s" % missing
            return result
        result["ok"] = True
        return result
    if name == "claude":
        cmd = [shutil.which("claude") or "claude", "-p", prompt, "--output-format",
               "stream-json" if transcript else "json"] + (["--verbose"] if transcript else []) + [
               "--no-session-persistence", "--max-budget-usd", "%.2f" % budget_usd,
               "--json-schema", json.dumps(PROPOSAL), "--allowedTools"] + CLAUDE_TOOLS
        if model:
            cmd += ["--model", model]
        stdin = None
    elif name == "codex":
        schema = os.path.join(record_dir, "proposal.schema.json")
        last = os.path.join(record_dir, "last_message.json")
        with open(schema, "w", encoding="utf-8") as fh:
            json.dump(PROPOSAL, fh)
        cmd = [codex_exe(), "exec", "-C", cwd, "--json", "-s", "workspace-write", "--skip-git-repo-check",
               "--output-schema", schema, "-o", last, "-"]
        if model:
            cmd[2:2] = ["-m", model]
        stdin = prompt.encode("utf-8")
    elif name == "gemini":
        gem_prompt = (
            prompt + "\n\nRespond with ONLY a single JSON object matching these required keys: "
            + ", ".join(PROPOSAL["required"])
            + ". action must be one of patch, stop, experiment."
        )
        cmd = [gemini_exe(), "-p", gem_prompt, "--output-format", "json"]
        if model:
            cmd += ["-m", model]
        stdin = None
    else:
        raise ValueError("unknown harness %r" % name)
    try:
        with open(raw, "wb") as out, tempfile.TemporaryFile() as err:
            proc = subprocess.run(cmd, cwd=cwd, input=stdin, stdout=out, stderr=err, timeout=timeout)
            err.seek(0)
            stderr = err.read().decode("utf-8", "replace")[-2000:]
    except subprocess.TimeoutExpired:
        return dict(ok=False, proposal=None, cost_usd=None, turns=None, tokens=None,
                    seconds=time.time() - start, error="harness timeout after %ds" % timeout, raw=raw)
    result["seconds"] = round(time.time() - start, 1)
    text = open(raw, encoding="utf-8", errors="replace").read()
    if name == "claude":
        try:
            data = json.loads(text) if not transcript else next(
                e for e in reversed([json.loads(l) for l in text.splitlines() if l.strip().startswith("{")])
                if e.get("type") == "result")
        except (ValueError, StopIteration):
            result["error"] = "no JSON result (rc %s): %s" % (proc.returncode, stderr[-300:])
            return result
        result.update(cost_usd=data.get("total_cost_usd"), turns=data.get("num_turns"),
                      proposal=data.get("structured_output"))
        if data.get("subtype") != "success" or not isinstance(result["proposal"], dict):
            result["error"] = "harness ended %s without a proposal" % data.get("subtype")
            return result
    elif name == "gemini":
        try:
            env_obj = _extract_json_object(text)
            result["tokens"] = _token_total(env_obj)
            if isinstance(env_obj, dict) and "action" in env_obj:
                result["proposal"] = env_obj
            else:
                inner = env_obj.get("response") or env_obj.get("result") or env_obj.get("text") or ""
                result["proposal"] = _extract_json_object(inner)
        except (ValueError, TypeError):
            result["error"] = "no valid JSON proposal from gemini (rc %s): %s" % (proc.returncode, stderr[-300:])
            return result
        if proc.returncode != 0:
            result["error"] = "gemini exited rc=%s: %s" % (proc.returncode, stderr[-300:])
            return result
    else:
        tokens = 0
        for line in text.splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            usage = (event.get("usage") or {}) if event.get("type") == "turn.completed" else {}
            tokens += int(usage.get("input_tokens") or 0) + int(usage.get("output_tokens") or 0)
        result["tokens"] = tokens
        try:
            with open(last, encoding="utf-8") as fh:
                result["proposal"] = json.load(fh)
        except (OSError, ValueError):
            result["error"] = "no structured last message (rc %s): %s" % (proc.returncode, stderr[-300:])
            return result
    missing = [k for k in PROPOSAL["required"] if k not in result["proposal"]]
    if missing or result["proposal"].get("action") not in ("patch", "stop", "experiment"):
        result["error"] = "proposal does not match the schema: missing %s" % missing
        return result
    result["ok"] = True
    return result
