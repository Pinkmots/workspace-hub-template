#!/usr/bin/env python3
"""Global Git pre-push remote boundary guard (v3 · multi-machine standard).

Enforcement model (Fail-Closed on config/registry/parse errors):
1. Resolves canonical main repository root via `git rev-parse --path-format=absolute --git-common-dir`
   (Worktree-safe: a worktree outside WORKSPACE_ROOT still maps back to its parent repo inside WORKSPACE_ROOT).
2. Discovers `workspace_root` & `hub_root` via `env -> ~/.config/workspace-hub/local.json`.
3. Repos strictly outside WORKSPACE_ROOT (e.g. ~/.dsh/dsh-config-manager) are allowed by default.
4. Local filesystem remotes (offline `--bare` repos / `file://`) are allowed for offline sync.
5. Inside WORKSPACE_ROOT, pushing to any network remote (HTTP/HTTPS/SSH/git://, expanding git
   `insteadOf`/`pushInsteadOf` and `ssh -G` Host aliases) is ALLOWED ONLY IF:
   - The canonical repo root has an EXACT match in `registry/projects.yaml` with `sync: github`
     (no downward inheritance from parent directories), OR
   - The resolved host is explicitly listed in untracked `~/.config/git/local_patterns.json`
     under `allowed_push_hosts` (for private intranet remotes).
   All `local_git`, `manual`, and unregistered repos inside WORKSPACE_ROOT (including `10_Work/`
   and `90_Archive/work/`) are hard-blocked from pushing to network remotes.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

sys.dont_write_bytecode = True

LOCAL_HUB_CONFIG = Path.home() / ".config" / "workspace-hub" / "local.json"
LOCAL_GIT_PATTERNS = Path.home() / ".config" / "git" / "local_patterns.json"


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _run_git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _block(msg: str) -> int:
    sys.stderr.write(f"[BLOCKED] Global pre-push guard: {msg}\n")
    sys.stderr.write(
        "          Emergency bypass (use with extreme caution): SKIP_PRE_PUSH_GUARD=1\n"
    )
    return 1


def _load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def _resolve_roots() -> tuple[Path, Path]:
    cfg: dict[str, Any] = {}
    if LOCAL_HUB_CONFIG.is_file():
        cfg = _load_json(LOCAL_HUB_CONFIG)

    env_ws = os.environ.get("WORKSPACE_ROOT", "").strip()
    ws_str = env_ws or str(cfg.get("workspace_root") or "").strip()

    env_hub = os.environ.get("WORKSPACE_HUB_ROOT", "").strip()
    hub_str = env_hub or str(cfg.get("hub_root") or "").strip()

    if not ws_str and hub_str:
        hp = Path(hub_str).resolve(strict=False)
        if len(hp.parents) >= 3 and hp.parent.name.lower() == "workspace_ops":
            ws_str = str(hp.parents[2])

    if not ws_str:
        raise RuntimeError(
            f"Cannot resolve WORKSPACE_ROOT (set WORKSPACE_ROOT or run ops/deploy.ps1 to create {LOCAL_HUB_CONFIG})"
        )
    if not hub_str:
        raise RuntimeError(
            f"Cannot resolve WORKSPACE_HUB_ROOT (set WORKSPACE_HUB_ROOT or run ops/deploy.ps1 to create {LOCAL_HUB_CONFIG})"
        )

    ws_root = Path(ws_str).resolve(strict=False)
    hub_root = Path(hub_str).resolve(strict=False)
    return ws_root, hub_root


def _resolve_main_repo_root() -> Path:
    res = _run_git(["rev-parse", "--path-format=absolute", "--git-common-dir"])
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError("git rev-parse --git-common-dir failed")
    common = Path(res.stdout.strip()).resolve(strict=False)
    if common.name.lower() == ".git":
        return common.parent
    # Bare repo or unusual layout: check --show-toplevel fallback
    top = _run_git(["rev-parse", "--show-toplevel"])
    if top.returncode == 0 and top.stdout.strip():
        return Path(top.stdout.strip()).resolve(strict=False)
    return common


def _expand_git_insteadof(url: str) -> str:
    """Apply git url.<base>.pushInsteadOf / insteadOf rewrites so aliases cannot bypass checks."""
    res = _run_git(["config", "--get-regexp", r"^url\..*\.(push)?insteadOf$"])
    if res.returncode != 0 or not res.stdout.strip():
        return url
    rewrites: list[tuple[str, str]] = []
    for line in res.stdout.splitlines():
        m = re.match(r"^url\.(.+)\.(?:push)?insteadOf\s+(.+)$", line, re.IGNORECASE)
        if m:
            base, prefix = m.group(1), m.group(2).strip()
            rewrites.append((prefix, base))
    # Longest prefix wins (matches Git behavior)
    rewrites.sort(key=lambda x: len(x[0]), reverse=True)
    for prefix, base in rewrites:
        if url.startswith(prefix):
            return base + url[len(prefix) :]
    return url


def _resolve_ssh_hostname(host_alias: str) -> str:
    ssh_bin = shutil.which("ssh")
    if not ssh_bin:
        return host_alias.lower()
    try:
        proc = subprocess.run(
            [ssh_bin, "-G", host_alias],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3.0,
            check=False,
        )
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                if line.lower().startswith("hostname "):
                    resolved = line.split(None, 1)[1].strip().lower()
                    if resolved:
                        return resolved
    except Exception:
        pass
    return host_alias.lower()


def _classify_remote_url(raw_url: str) -> tuple[bool, str]:
    """Return (is_network_remote, resolved_host_lower)."""
    url = _expand_git_insteadof(raw_url.strip())
    if not url:
        return True, "<empty>"

    low = url.lower()
    # Local filesystem / file:// URLs are allowed (offline --bare sync)
    if low.startswith("file://"):
        return False, "local"
    if re.match(r"^[A-Za-z]:[\\/]", url) or url.startswith(("/", "\\\\", "./", "../")):
        return False, "local"

    # Standard scheme URLs: https://, http://, ssh://, git://
    if "://" in url:
        parsed = urlparse(url)
        scheme = (parsed.scheme or "").lower()
        host = (parsed.hostname or "").lower()
        if scheme == "file":
            return False, "local"
        if scheme == "ssh" and host:
            host = _resolve_ssh_hostname(host)
        return True, host or "<unknown>"

    # SCP-like SSH syntax: [user@]host:path
    m_scp = re.match(r"^(?:[^@/\s]+@)?([^:/\s]+):(.+)$", url)
    if m_scp:
        host_alias = m_scp.group(1)
        return True, _resolve_ssh_hostname(host_alias)

    # Check if local existing path (relative bare repo)
    if Path(url).exists():
        return False, "local"

    # Unknown syntax -> treat as network remote (Fail-Closed)
    return True, "<unknown>"


def _load_local_allowed_hosts() -> set[str]:
    if not LOCAL_GIT_PATTERNS.is_file():
        return set()
    try:
        data = _load_json(LOCAL_GIT_PATTERNS)
        hosts = data.get("allowed_push_hosts", [])
        if isinstance(hosts, list):
            return {str(h).strip().lower() for h in hosts if str(h).strip()}
    except Exception as exc:
        sys.stderr.write(
            f"[WARN] Global pre-push guard: failed to parse {LOCAL_GIT_PATTERNS} "
            f"(allowed_push_hosts degraded to empty): {exc}\n"
        )
    return set()


def _load_workspace_lib(hub_root: Path) -> Any:
    lib_path = hub_root / "ops" / "workspace_lib.py"
    if not lib_path.is_file():
        raise FileNotFoundError(f"Missing shared module: {lib_path}")
    spec = importlib.util.spec_from_file_location("ws_lib_prepush", str(lib_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load shared module: {lib_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str]) -> int:
    _configure_stdio()
    remote_name = argv[1] if len(argv) > 1 else ""
    remote_url = argv[2] if len(argv) > 2 else ""

    # Fallback: resolve URL from remote name if $2 empty
    if not remote_url and remote_name:
        r = _run_git(["remote", "get-url", "--push", remote_name])
        if r.returncode == 0:
            remote_url = r.stdout.strip()

    try:
        main_repo_root = _resolve_main_repo_root()
        ws_root, hub_root = _resolve_roots()
    except Exception as exc:
        return _block(f"failed to resolve repo/workspace roots (Fail-Closed): {exc}")

    # Check whether main_repo_root is inside WORKSPACE_ROOT OR is hub_root itself
    main_norm = str(main_repo_root.resolve(strict=False)).lower()
    hub_norm = str(hub_root.resolve(strict=False)).lower()
    is_hub_repo = main_norm == hub_norm

    try:
        rel_repo: str | None = main_repo_root.relative_to(ws_root).as_posix().strip("/")
    except ValueError:
        rel_repo = None

    if rel_repo is None and not is_hub_repo:
        # Legitimate repository outside WORKSPACE_ROOT (and not workspace_hub itself)
        return 0

    repo_disp = rel_repo if rel_repo is not None else str(main_repo_root)

    is_network, resolved_host = _classify_remote_url(remote_url)
    if not is_network:
        # Local filesystem bare repo sync is allowed
        return 0

    # Inside WORKSPACE_ROOT (or hub_root) + network remote -> load registry strictly (Fail-Closed)
    try:
        ws_lib = _load_workspace_lib(hub_root)
        reg_path = hub_root / "registry" / "projects.yaml"
        reg = ws_lib.load_projects_yaml(reg_path)
        projects = reg.get("projects", [])
        if not isinstance(projects, list):
            raise ValueError("projects.yaml has invalid projects list")
    except Exception as exc:
        return _block(
            f"cannot load workspace_hub registry for repo '{repo_disp}' (Fail-Closed): {exc}"
        )

    allowed_local_hosts = _load_local_allowed_hosts()
    if resolved_host in allowed_local_hosts:
        return 0

    # Exact canonical repo root match ONLY (no downward inheritance!)
    exact_match: dict[str, Any] | None = None
    resolve_fn = getattr(ws_lib, "resolve_project_path", None)
    get_decl_fn = getattr(ws_lib, "get_hub_declared_rel", None)
    if callable(resolve_fn):
        hub_decl = get_decl_fn(projects) if callable(get_decl_fn) else ""
        for p in projects:
            cand = resolve_fn(p, ws_root, hub_root, hub_decl)
            if str(Path(cand).resolve(strict=False)).lower() == main_norm:
                exact_match = p
                break
    else:
        # Backward-compatible fallback if workspace_lib predates resolve_project_path
        if is_hub_repo:
            for p in projects:
                if str(p.get("id") or "").strip().lower() == "workspace_hub":
                    exact_match = p
                    break
        if exact_match is None and rel_repo is not None:
            rel_low = rel_repo.lower()
            for p in projects:
                p_rel = str(p.get("path", "")).replace("\\", "/").strip("/").lower()
                if p_rel == rel_low:
                    exact_match = p
                    break

    if exact_match is not None:
        sync_mode = str(exact_match.get("sync", "")).strip()
        if sync_mode == "github":
            return 0
        return _block(
            f"repo '{exact_match['id']}' ({repo_disp}) has sync='{sync_mode}'; "
            f"pushing to network remote '{remote_name}' ({resolved_host}) is blocked.\n"
            f"          Use offline --bare / git bundle for local_git sync, or explicitly update registry sync: github."
        )

    return _block(
        f"unregistered repo inside WORKSPACE_ROOT ('{repo_disp}') is blocked from pushing to "
        f"network remote '{remote_name}' ({resolved_host}).\n"
        f"          Only repositories explicitly registered in registry/projects.yaml with sync: github "
        f"may push to external network remotes."
    )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
