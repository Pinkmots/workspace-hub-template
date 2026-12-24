#!/usr/bin/env python3
"""Shared stdlib-only core library for workspace_hub ops, git_guard, and workspace-navigator.

Zero third-party dependencies (runs cleanly on stock Python 3.8+ with `py -3 -B`).
Provides:
- Unified path & identity discovery: env -> ~/.config/workspace-hub/local.json -> relative fallback
- Single shared parser for registry/projects.yaml (schema v3) and registry/placement.json
- Deterministic, hostname-free, timestamp-free snapshot I/O
- Multi-tool binding scanner (DSH / AGY / SourceGit / Git + Orca online attachment)
- Recursive cross-machine `--who-uses` resolver and bounded 6-zone + registered-project `--stats`
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

sys.dont_write_bytecode = True

LOCAL_CONFIG_PATH = Path.home() / ".config" / "workspace-hub" / "local.json"
LOCAL_GIT_PATTERNS_PATH = Path.home() / ".config" / "git" / "local_patterns.json"

VALID_DOMAINS = ("hub", "queue", "active", "infra")
PROJECT_DOMAINS = ("hub", "queue", "active")
VALID_SYNCS = ("github", "local_git", "manual")
REQUIRED_PROJECT_FIELDS = ("id", "name", "path", "domain", "sync")
OPTIONAL_PROJECT_FIELDS = ("aliases", "notes", "planned")
ALLOWED_PROJECT_FIELDS = set(REQUIRED_PROJECT_FIELDS) | set(OPTIONAL_PROJECT_FIELDS)
LIST_FIELDS = {"aliases"}

ZONE_PREFIX_MAP = {
    "00_inbox": "inbox",
    "10_work": "work",
    "20_dev": "dev",
    "30_knowledge": "knowledge",
    "40_env": "env",
    "90_archive": "archive",
}

ZONE_DIR_ORDER = (
    ("inbox", "00_Inbox"),
    ("work", "10_Work"),
    ("dev", "20_Dev"),
    ("knowledge", "30_Knowledge"),
    ("env", "40_Env"),
    ("archive", "90_Archive"),
)

DEFAULT_ZONE_SPECS: tuple[dict[str, Any], ...] = (
    {"key": "inbox", "dir": "00_Inbox", "label": "临时缓冲", "register_projects": True, "sensitive": False, "skip_git_scan": False, "public_sanitize": False, "sanitize_depth": 2},
    {"key": "work", "dir": "10_Work", "label": "工作业务", "register_projects": True, "sensitive": True, "skip_git_scan": False, "public_sanitize": False, "sanitize_depth": 2},
    {"key": "dev", "dir": "20_Dev", "label": "个人开发", "register_projects": True, "sensitive": False, "skip_git_scan": False, "public_sanitize": True, "sanitize_depth": 2},
    {"key": "knowledge", "dir": "30_Knowledge", "label": "知识资料", "register_projects": True, "sensitive": False, "skip_git_scan": False, "public_sanitize": False, "sanitize_depth": 2},
    {"key": "env", "dir": "40_Env", "label": "环境控制面", "register_projects": True, "sensitive": False, "skip_git_scan": False, "public_sanitize": True, "sanitize_depth": 2},
    {"key": "archive", "dir": "90_Archive", "label": "只读冷存", "register_projects": False, "sensitive": False, "skip_git_scan": True, "public_sanitize": False, "sanitize_depth": 2},
)

GIT_SCAN_SKIP_DIRS = {
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".ipynb_checkpoints",
    "_worktrees",
}


def configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_git(
    args: list[str], cwd: Path | None = None, timeout: float = 15.0
) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-c", "core.quotepath=false", *args]
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def load_local_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or LOCAL_CONFIG_PATH
    if not cfg_path.is_file():
        return {}
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def resolve_hub_root(
    explicit: Path | None = None,
    workspace_root: Path | None = None,
    anchor_file: Path | None = None,
    local_cfg: dict[str, Any] | None = None,
) -> Path:
    if explicit is not None:
        return explicit.resolve()

    env_hub = os.environ.get("WORKSPACE_HUB_ROOT", "").strip()
    if env_hub and (Path(env_hub) / "registry" / "projects.yaml").is_file():
        return Path(env_hub).resolve()

    cfg = local_cfg if local_cfg is not None else load_local_config()
    cfg_hub = str(cfg.get("hub_root") or "").strip()
    if cfg_hub and (Path(cfg_hub) / "registry" / "projects.yaml").is_file():
        return Path(cfg_hub).resolve()

    if anchor_file is not None:
        cur = anchor_file.resolve()
        if cur.is_file():
            cur = cur.parent
        for cand in (cur, *cur.parents):
            if (cand / "registry" / "projects.yaml").is_file():
                return cand

    ws = workspace_root
    if ws is None:
        ws = resolve_workspace_root(anchor_file=anchor_file, local_cfg=cfg)
    return (ws / "40_Env" / "workspace_ops" / "workspace_hub").resolve()


def resolve_workspace_root(
    explicit: Path | None = None,
    anchor_file: Path | None = None,
    local_cfg: dict[str, Any] | None = None,
) -> Path:
    if explicit is not None:
        return explicit.resolve()

    env_ws = os.environ.get("WORKSPACE_ROOT", "").strip()
    if env_ws and Path(env_ws).exists():
        return Path(env_ws).resolve()

    cfg = local_cfg if local_cfg is not None else load_local_config()
    cfg_ws = str(cfg.get("workspace_root") or "").strip()
    if cfg_ws and Path(cfg_ws).exists():
        return Path(cfg_ws).resolve()

    # Relative fallback from hub_root (.../40_Env/workspace_ops/workspace_hub -> +3 parents)
    probe = anchor_file or Path(__file__)
    cur = probe.resolve()
    if cur.is_file():
        cur = cur.parent
    for cand in (cur, *cur.parents):
        if (cand / "registry" / "projects.yaml").is_file():
            if len(cand.parents) >= 3 and cand.parent.name.lower() == "workspace_ops":
                ws_cand = cand.parents[2]
                if ws_cand.exists():
                    return ws_cand.resolve()
            break

    return Path(r"D:\Workspace")


def resolve_machine_id(
    requested: str = "auto",
    local_cfg: dict[str, Any] | None = None,
) -> tuple[str, bool]:
    """Resolve short machine_id (never falls back to raw hostname for git writes).

    Returns (machine_id, configured_explicitly).
    """
    req = (requested or "auto").strip()
    if req and req.lower() != "auto":
        return req, True

    env_m = os.environ.get("WORKSPACE_MACHINE", "").strip()
    if env_m:
        return env_m, True

    cfg = local_cfg if local_cfg is not None else load_local_config()
    cfg_m = str(cfg.get("machine_id") or "").strip()
    if cfg_m:
        return cfg_m, True

    return "unconfigured", False


def build_zone_index(placement: dict[str, Any] | None) -> dict[str, Any]:
    """Build dynamic zone lookup maps (`by_dir`, `by_key`, `zones`) with v1 backward compatibility."""
    old_skip_prefixes: set[str] = set()
    if isinstance(placement, dict):
        legacy_pol = placement.get("git_remote_policy")
        if isinstance(legacy_pol, dict):
            for pref in legacy_pol.get("skip_unregistered_git_scan_prefixes") or []:
                if isinstance(pref, str) and pref.strip():
                    old_skip_prefixes.add(normalize_rel_posix(pref).lower())

    raw_zones = placement.get("zones") if isinstance(placement, dict) else None
    if not isinstance(raw_zones, list) or not raw_zones:
        zones = [dict(z) for z in DEFAULT_ZONE_SPECS]
        return {
            "zones": zones,
            "by_dir": {z["dir"].lower(): z for z in zones},
            "by_key": {z["key"].lower(): z for z in zones},
            "is_v1_compat": False,
        }

    schema_ver_raw = placement.get("schema_version") if isinstance(placement, dict) else 2
    try:
        schema_ver = int(schema_ver_raw) if schema_ver_raw is not None else 1
    except (TypeError, ValueError):
        schema_ver = 1

    zones_out: list[dict[str, Any]] = []
    by_dir: dict[str, dict[str, Any]] = {}
    by_key: dict[str, dict[str, Any]] = {}
    missing_policy = False

    for z in raw_zones:
        if not isinstance(z, dict):
            continue
        key = str(z.get("key") or "").strip()
        zdir = str(z.get("dir") or "").strip()
        if not key or not zdir:
            continue
        key_low = key.lower()
        dir_low = zdir.lower()

        if "sensitive" in z and isinstance(z.get("sensitive"), bool):
            sensitive = z["sensitive"]
        else:
            if "sensitive" not in z:
                missing_policy = True
            sensitive = dir_low == "10_work" or key_low == "work"

        if "skip_git_scan" in z and isinstance(z.get("skip_git_scan"), bool):
            skip_git_scan = z["skip_git_scan"]
        else:
            if "skip_git_scan" not in z:
                missing_policy = True
            skip_git_scan = (
                dir_low == "90_archive"
                or key_low == "archive"
                or dir_low in old_skip_prefixes
            )

        if "public_sanitize" in z and isinstance(z.get("public_sanitize"), bool):
            public_sanitize = z["public_sanitize"]
        else:
            if "public_sanitize" not in z:
                missing_policy = True
            public_sanitize = dir_low in {"20_dev", "40_env"} or key_low in {"dev", "env"}

        raw_depth = z.get("sanitize_depth", 2)
        if isinstance(raw_depth, int) and not isinstance(raw_depth, bool) and raw_depth >= 1:
            sanitize_depth = raw_depth
        else:
            sanitize_depth = 2

        norm_zone = {
            "key": key,
            "dir": zdir,
            "label": str(z.get("label") or key),
            "register_projects": bool(z.get("register_projects", True)),
            "sensitive": sensitive,
            "skip_git_scan": skip_git_scan,
            "public_sanitize": public_sanitize,
            "sanitize_depth": sanitize_depth,
        }
        zones_out.append(norm_zone)
        by_dir[dir_low] = norm_zone
        by_key[key_low] = norm_zone

    return {
        "zones": zones_out,
        "by_dir": by_dir,
        "by_key": by_key,
        "is_v1_compat": (schema_ver < 2) or missing_policy,
    }


def get_skip_git_scan_prefixes(placement: dict[str, Any] | None) -> list[str]:
    """Collect directory prefixes skipped during unregistered .git scans (v2 + v1 compat)."""
    idx = build_zone_index(placement)
    out: list[str] = []
    seen: set[str] = set()
    for z in idx["zones"]:
        if z["skip_git_scan"]:
            d = normalize_rel_posix(z["dir"])
            if d and d.lower() not in seen:
                seen.add(d.lower())
                out.append(d)
    if isinstance(placement, dict):
        legacy_pol = placement.get("git_remote_policy")
        if isinstance(legacy_pol, dict):
            for pref in legacy_pol.get("skip_unregistered_git_scan_prefixes") or []:
                if isinstance(pref, str) and pref.strip():
                    d = normalize_rel_posix(pref)
                    if d and d.lower() not in seen:
                        seen.add(d.lower())
                        out.append(d)
    return out


def get_hub_declared_rel(projects: list[dict[str, Any]]) -> str:
    """Return normalized declared relative path of `workspace_hub` in projects.yaml."""
    for p in projects:
        if str(p.get("id") or "").strip().lower() == "workspace_hub":
            return normalize_rel_posix(str(p.get("path") or ""))
    return ""


def resolve_project_path(
    project: dict[str, Any],
    workspace_root: Path,
    hub_root: Path,
    hub_declared_rel: str = "",
) -> Path:
    """Canonical project path resolver supporting custom in-workspace and out-of-workspace hub_root."""
    pid = str(project.get("id") or "").strip().lower()
    if pid == "workspace_hub":
        return hub_root.resolve(strict=False)

    rel = normalize_rel_posix(str(project.get("path") or ""))
    domain = str(project.get("domain") or "").strip().lower()
    if domain == "hub":
        decl = normalize_rel_posix(hub_declared_rel)
        if decl and rel.lower().startswith(decl.lower() + "/"):
            sub_rel = rel[len(decl) + 1 :]
            return (hub_root / sub_rel).resolve(strict=False)
        if rel and (hub_root / rel).exists():
            return (hub_root / rel).resolve(strict=False)

    return (workspace_root / rel).resolve(strict=False)


def derive_zone(rel_posix: str | None, placement: dict[str, Any] | None = None) -> str:
    if not rel_posix:
        return "other"
    head = normalize_rel_posix(rel_posix).split("/", 1)[0].lower()
    if not head:
        return "other"
    if placement is not None:
        z = build_zone_index(placement)["by_dir"].get(head)
        return str(z["key"]) if z else "other"
    return ZONE_PREFIX_MAP.get(head, "other")


def normalize_rel_posix(path_str: str) -> str:
    return path_str.replace("\\", "/").strip().strip("/")


def path_to_rel_under_workspace(raw_path: str | Path, workspace_root: Path) -> str | None:
    try:
        p = Path(raw_path)
        if not p.is_absolute():
            p = workspace_root / p
        rel = p.resolve(strict=False).relative_to(workspace_root.resolve(strict=False))
        rel_str = rel.as_posix()
        return "" if rel_str == "." else rel_str
    except Exception:
        return None


def is_same_or_descendant(candidate_posix: str, target_posix: str) -> bool:
    c = candidate_posix.replace("\\", "/").rstrip("/").lower()
    t = target_posix.replace("\\", "/").rstrip("/").lower()
    if not c or not t:
        return False
    return c == t or c.startswith(t + "/")


def paths_overlap(a_posix: str, b_posix: str) -> str | None:
    """Return relationship of binding path `b` relative to query target `a`:
    'exact' | 'child' (b inside a) | 'ancestor' (a inside b) | None.
    """
    a = a_posix.replace("\\", "/").rstrip("/").lower()
    b = b_posix.replace("\\", "/").rstrip("/").lower()
    if not a or not b:
        return None
    if a == b:
        return "exact"
    if b.startswith(a + "/"):
        return "child"
    if a.startswith(b + "/"):
        return "ancestor"
    return None


# ==================== Shared Flat YAML Parser (projects.yaml v3) ====================


def _strip_inline_comment(text: str) -> str:
    in_single = False
    in_double = False
    for idx, ch in enumerate(text):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or text[idx - 1].isspace():
                return text[:idx].strip()
    return text.strip()


def _parse_scalar(raw: str) -> Any:
    val = _strip_inline_comment(raw).strip()
    if len(val) >= 2 and (
        (val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")
    ):
        return val[1:-1]
    if val == "true":
        return True
    if val == "false":
        return False
    if val in ("null", "~", ""):
        return None
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    return val


def _split_outside_quotes(text: str, sep: str = ",") -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    in_single = False
    in_double = False
    for ch in text:
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        if ch == sep and not in_single and not in_double:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    parts.append("".join(buf))
    return parts


def _parse_inline_list(raw: str) -> list[str]:
    val = _strip_inline_comment(raw).strip()
    if not (val.startswith("[") and val.endswith("]")):
        return []
    inner = val[1:-1].strip()
    if not inner:
        return []
    items: list[str] = []
    for part in _split_outside_quotes(inner):
        parsed = _parse_scalar(part)
        if parsed is not None and str(parsed) != "":
            items.append(str(parsed))
    return items


def _parse_inline_map(raw: str) -> dict[str, Any]:
    val = _strip_inline_comment(raw).strip()
    if not (val.startswith("{") and val.endswith("}")):
        raise ValueError(f"expected inline mapping {{...}}, got: {raw!r}")
    out: dict[str, Any] = {}
    for part in _split_outside_quotes(val[1:-1]):
        if not part.strip():
            continue
        if ":" not in part:
            raise ValueError(f"invalid inline mapping item: {part!r}")
        k, v = part.split(":", 1)
        out[k.strip()] = _parse_scalar(v)
    return out


def load_projects_yaml(path: Path) -> dict[str, Any]:
    """Parse registry/projects.yaml (schema v3) using stdlib only."""
    text = path.read_text(encoding="utf-8")
    root: dict[str, Any] = {}
    projects: list[dict[str, Any]] = []
    domains: dict[str, dict[str, Any]] = {}
    in_projects = False
    in_domains = False
    current: dict[str, Any] | None = None

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not line.startswith(" "):
            if current is not None:
                projects.append(current)
                current = None
            in_projects = False
            in_domains = False
            m_top = re.match(r"^([A-Za-z0-9_]+):\s*(.*)$", line)
            if not m_top:
                raise ValueError(f"{path}:{lineno}: invalid top-level line: {line!r}")
            key, val_raw = m_top.group(1), m_top.group(2)
            if key == "projects":
                in_projects = True
            elif key == "domains":
                in_domains = True
            else:
                root[key] = _parse_scalar(val_raw)
            continue

        if in_domains:
            m_dom = re.match(r"^  ([A-Za-z0-9_]+):\s*(\{.*\})\s*(#.*)?$", line)
            if not m_dom:
                raise ValueError(f"{path}:{lineno}: unsupported domains syntax: {line!r}")
            domains[m_dom.group(1)] = _parse_inline_map(m_dom.group(2))
            continue

        if not in_projects:
            continue

        m_item = re.match(r"^  -\s+([A-Za-z0-9_]+):\s*(.*)$", line)
        if m_item:
            if current is not None:
                projects.append(current)
            current = {}
            key, val_raw = m_item.group(1), m_item.group(2)
            current[key] = (
                _parse_inline_list(val_raw)
                if key in LIST_FIELDS
                else _parse_scalar(val_raw)
            )
            continue

        m_field = re.match(r"^    ([A-Za-z0-9_]+):\s*(.*)$", line)
        if m_field and current is not None:
            key, val_raw = m_field.group(1), m_field.group(2)
            current[key] = (
                _parse_inline_list(val_raw)
                if key in LIST_FIELDS
                else _parse_scalar(val_raw)
            )
            continue

        raise ValueError(f"{path}:{lineno}: unsupported YAML syntax: {line!r}")

    if current is not None:
        projects.append(current)

    for p in projects:
        p.setdefault("aliases", [])
        p.setdefault("notes", "")
        p["planned"] = bool(p.get("planned", False))

    root["domains"] = domains
    root["projects"] = projects
    return root


def load_placement_json(hub_root: Path) -> dict[str, Any]:
    path = hub_root / "registry" / "placement.json"
    return json.loads(path.read_text(encoding="utf-8"))


# ==================== Snapshot I/O ====================


def snapshots_dir(hub_root: Path) -> Path:
    return hub_root / "infra" / "machines" / "snapshots"


def load_all_snapshots(hub_root: Path, kind: str) -> dict[str, dict[str, Any]]:
    """Load all `<machine_id>.<kind>.json` snapshots (kind in {'bindings', 'stats'})."""
    sdir = snapshots_dir(hub_root)
    result: dict[str, dict[str, Any]] = {}
    if not sdir.is_dir():
        return result
    suffix = f".{kind}.json"
    for f in sorted(sdir.glob(f"*{suffix}")):
        if f.name.startswith("."):
            continue
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                mid = str(data.get("machine_id") or f.name[: -len(suffix)])
                result[mid] = data
        except Exception:
            continue
    return result


def write_json_if_changed(path: Path, payload: dict[str, Any]) -> bool:
    """Write deterministic sorted JSON with LF newlines only if content changed."""
    serialized = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if path.is_file():
        try:
            existing = path.read_text(encoding="utf-8")
            if existing == serialized:
                return False
        except Exception:
            pass
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(serialized)
    return True


# ==================== Multi-Tool Binding Scanner ====================


def _decode_file_uri(uri: str) -> str | None:
    raw = uri.strip()
    if not raw:
        return None
    if not raw.lower().startswith("file://"):
        return raw
    parsed = urlparse(raw)
    decoded = unquote(parsed.path)
    if re.match(r"^/[A-Za-z]:", decoded):
        decoded = decoded[1:]
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        decoded = f"//{parsed.netloc}{decoded}"
    return decoded


def scan_dsh_bindings() -> tuple[str, list[str]]:
    dsh_json = Path.home() / ".dsh" / "storages" / "workspace.json"
    if not dsh_json.is_file():
        return "skipped", []
    try:
        data = json.loads(dsh_json.read_text(encoding="utf-8", errors="replace"))
        workspaces = data.get("tables", {}).get("workspaces", {})
        paths: list[str] = []
        if isinstance(workspaces, dict):
            for entry in workspaces.values():
                if isinstance(entry, dict):
                    raw = str(entry.get("path") or "").strip()
                    if raw:
                        paths.append(raw)
        return "ok", sorted(set(paths))
    except Exception:
        return "stale", []


def scan_agy_bindings() -> tuple[str, list[str]]:
    agy_dir = Path.home() / ".gemini" / "config" / "projects"
    if not agy_dir.is_dir():
        return "skipped", []
    paths: list[str] = []
    try:
        for fp in sorted(agy_dir.glob("*.json")):
            try:
                data = json.loads(fp.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            pr = data.get("projectResources")
            if not isinstance(pr, dict):
                continue
            resources = pr.get("resources")
            if not isinstance(resources, list):
                continue
            for item in resources:
                if not isinstance(item, dict):
                    continue
                uris: list[str] = []
                for key in ("folderUri", "workspaceUri", "uri", "path"):
                    if isinstance(item.get(key), str):
                        uris.append(item[key])
                gf = item.get("gitFolder")
                if isinstance(gf, dict):
                    for key in ("folderUri", "workspaceUri", "uri", "path"):
                        if isinstance(gf.get(key), str):
                            uris.append(gf[key])
                for u in uris:
                    dec = _decode_file_uri(u)
                    if dec:
                        paths.append(dec)
        return "ok", sorted(set(paths))
    except Exception:
        return "stale", []


def resolve_sourcegit_pref_path(
    workspace_root: Path, local_cfg: dict[str, Any] | None = None
) -> Path | None:
    cfg = local_cfg if local_cfg is not None else load_local_config()
    candidates: list[Path] = []
    cfg_sg = str(cfg.get("sourcegit_pref_path") or "").strip()
    if cfg_sg:
        candidates.append(Path(cfg_sg))
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        candidates.append(Path(appdata) / "SourceGit" / "preference.json")
    drive = workspace_root.drive
    if drive:
        candidates.append(Path(f"{drive}\\App_Data\\Portable_Tools\\SourceGit\\data\\preference.json"))
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def scan_sourcegit_bindings(
    workspace_root: Path, local_cfg: dict[str, Any] | None = None
) -> tuple[str, list[str]]:
    pref = resolve_sourcegit_pref_path(workspace_root, local_cfg=local_cfg)
    if pref is None:
        return "skipped", []
    paths: list[str] = []
    try:
        data = json.loads(pref.read_text(encoding="utf-8", errors="replace"))

        def walk_nodes(nodes: Any) -> None:
            if not isinstance(nodes, list):
                return
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                if node.get("IsRepository") is True:
                    repo_p = str(node.get("Id") or node.get("Path") or "").strip()
                    if repo_p:
                        paths.append(repo_p)
                if isinstance(node.get("SubNodes"), list):
                    walk_nodes(node["SubNodes"])

        walk_nodes(data.get("RepositoryNodes"))
        # Also support flat Repositories list if present in other versions
        for repo in data.get("Repositories", []) if isinstance(data.get("Repositories"), list) else []:
            if isinstance(repo, dict):
                repo_p = str(repo.get("Path") or repo.get("Id") or "").strip()
                if repo_p:
                    paths.append(repo_p)
        return "ok", sorted(set(paths))
    except Exception:
        return "stale", []


def discover_git_repos_and_worktrees(
    workspace_root: Path,
    skip_prefixes: list[str] | None = None,
    extra_repos: list[Path] | None = None,
) -> tuple[list[Path], list[dict[str, str]]]:
    """Walk workspace_root for .git repos (plus optional extra_repos) and collect all git worktrees."""
    repos: list[Path] = []
    seen_repo_keys: set[str] = set()
    worktrees: list[dict[str, str]] = []
    skip_low = [normalize_rel_posix(p).lower() for p in (skip_prefixes or []) if p]

    if workspace_root.is_dir():
        for dirpath, dirnames, filenames in os.walk(workspace_root):
            rel = Path(dirpath).relative_to(workspace_root).as_posix()
            rel_low = "" if rel == "." else rel.lower()
            if rel_low and any(rel_low == sp or rel_low.startswith(sp + "/") for sp in skip_low):
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in GIT_SCAN_SKIP_DIRS]
            if ".git" in dirnames or ".git" in filenames:
                if rel != ".":
                    rp = Path(dirpath)
                    rk = str(rp.resolve(strict=False)).lower()
                    if rk not in seen_repo_keys:
                        seen_repo_keys.add(rk)
                        repos.append(rp)
                if ".git" in dirnames:
                    dirnames.remove(".git")

    for extra in extra_repos or []:
        if extra is None:
            continue
        er = Path(extra).resolve(strict=False)
        if er.is_dir() and (er / ".git").exists():
            rk = str(er).lower()
            if rk not in seen_repo_keys:
                seen_repo_keys.add(rk)
                repos.append(er)

    seen_wt: set[str] = set()
    for repo in repos:
        res = run_git(["worktree", "list", "--porcelain"], cwd=repo, timeout=5.0)
        if res.returncode != 0:
            continue
        cur_wt = ""
        cur_branch = ""
        for line in res.stdout.splitlines() + [""]:
            if line.startswith("worktree "):
                cur_wt = line[len("worktree ") :].strip()
                cur_branch = ""
            elif line.startswith("branch "):
                cur_branch = line[len("branch ") :].strip().replace("refs/heads/", "")
            elif line == "" and cur_wt:
                key = str(Path(cur_wt).resolve(strict=False)).lower()
                if key not in seen_wt:
                    seen_wt.add(key)
                    worktrees.append(
                        {
                            "worktree": str(Path(cur_wt).resolve(strict=False)),
                            "main_repo": str(repo.resolve(strict=False)),
                            "branch": cur_branch or "detached",
                        }
                    )
                cur_wt = ""
                cur_branch = ""

    return sorted(repos), worktrees


def scan_orca_bindings() -> tuple[str, list[str]]:
    orca_bin = shutil.which("orca")
    if not orca_bin:
        return "skipped", []
    try:
        proc = subprocess.run(
            [orca_bin, "repo", "list", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3.0,
            check=False,
        )
        if proc.returncode != 0:
            # Fallback without --json in case CLI version differs
            proc2 = subprocess.run(
                [orca_bin, "repo", "list"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=3.0,
                check=False,
            )
            if proc2.returncode != 0:
                return "stale", []
            paths: list[str] = []
            for line in proc2.stdout.splitlines():
                m = re.search(r"([A-Za-z]:[\\/][^\s\"']+)", line)
                if m:
                    paths.append(m.group(1))
            return "ok", sorted(set(paths))

        paths = []
        raw = proc.stdout.strip()
        if raw:
            try:
                data = json.loads(raw)
                items = data if isinstance(data, list) else data.get("repos", []) if isinstance(data, dict) else []
                for it in items:
                    if isinstance(it, dict):
                        p = str(it.get("path") or it.get("root") or it.get("dir") or "").strip()
                        if p:
                            paths.append(p)
                    elif isinstance(it, str):
                        paths.append(it)
            except Exception:
                for line in raw.splitlines():
                    m = re.search(r"([A-Za-z]:[\\/][^\s\"']+)", line)
                    if m:
                        paths.append(m.group(1))
        return "ok", sorted(set(paths))
    except Exception:
        return "stale", []


def scan_local_bindings(
    workspace_root: Path,
    local_cfg: dict[str, Any] | None = None,
    include_orca: bool = True,
    hub_root: Path | None = None,
) -> dict[str, Any]:
    """Scan local bindings across 4 stable sources + optional Orca online probe."""
    dsh_st, dsh_paths = scan_dsh_bindings()
    agy_st, agy_paths = scan_agy_bindings()
    sg_st, sg_paths = scan_sourcegit_bindings(workspace_root, local_cfg=local_cfg)
    extra_repos: list[Path] = []
    if hub_root is not None and (hub_root / ".git").exists():
        extra_repos.append(hub_root)
    git_repos, git_worktrees = discover_git_repos_and_worktrees(
        workspace_root, skip_prefixes=[], extra_repos=extra_repos
    )
    git_paths = sorted(
        set([str(r.resolve(strict=False)) for r in git_repos] + [w["worktree"] for w in git_worktrees])
    )
    if include_orca:
        orca_st, orca_paths = scan_orca_bindings()
    else:
        orca_st, orca_paths = "skipped", []

    return {
        "sources": {
            "agy": {"status": agy_st, "raw_paths": agy_paths},
            "dsh": {"status": dsh_st, "raw_paths": dsh_paths},
            "git": {"status": "ok", "raw_paths": git_paths, "worktrees": git_worktrees},
            "orca": {"status": orca_st, "raw_paths": orca_paths},
            "sourcegit": {"status": sg_st, "raw_paths": sg_paths},
        }
    }


def sanitize_path_for_snapshot(
    raw_path: str,
    workspace_root: Path,
    vetted_rel_paths_lower: set[str],
    placement: dict[str, Any] | None = None,
) -> str | None:
    """Hard-filter to WORKSPACE_ROOT and truncate unregistered sensitive-zone paths to configured depth."""
    rel = path_to_rel_under_workspace(raw_path, workspace_root)
    if not rel:
        return None
    rel_clean = normalize_rel_posix(rel)
    rel_low = rel_clean.lower()
    zidx = build_zone_index(placement)
    head = rel_low.split("/", 1)[0]
    zone = zidx["by_dir"].get(head)
    if zone and zone["sensitive"]:
        if rel_low not in vetted_rel_paths_lower:
            depth = max(1, int(zone.get("sanitize_depth", 2)))
            parts = rel_clean.split("/")
            if len(parts) >= depth:
                return "/".join(parts[:depth])
            return rel_clean
    return rel_clean


def build_bindings_snapshot_payload(
    machine_id: str,
    workspace_root: Path,
    projects: list[dict[str, Any]],
    placement: dict[str, Any],
    live_scan: dict[str, Any],
    previous_snapshot: dict[str, Any] | None = None,
    hub_root: Path | None = None,
) -> dict[str, Any]:
    """Build deterministic, sanitized, timestamp-free bindings snapshot for Git storage."""
    vetted: set[str] = set()
    present_projects: list[str] = []
    hub_decl = get_hub_declared_rel(projects)
    for p in projects:
        rp = normalize_rel_posix(str(p.get("path", "")))
        if rp:
            vetted.add(rp.lower())
        if hub_root is not None:
            full = resolve_project_path(p, workspace_root, hub_root, hub_decl)
        else:
            full = (workspace_root / rp).resolve(strict=False)
        rel_ws = path_to_rel_under_workspace(full, workspace_root)
        if rel_ws:
            vetted.add(normalize_rel_posix(rel_ws).lower())
        if not p.get("planned") and full.exists():
            present_projects.append(str(p["id"]))
    for legacy in placement.get("ignored_legacy_repos", []):
        if isinstance(legacy, str) and legacy.strip():
            vetted.add(normalize_rel_posix(legacy).lower())

    prev_sources = (previous_snapshot or {}).get("sources", {})
    out_sources: dict[str, dict[str, Any]] = {}
    for src_name in ("agy", "dsh", "git", "orca", "sourcegit"):
        live_entry = live_scan["sources"].get(src_name, {"status": "skipped", "raw_paths": []})
        st = live_entry.get("status", "skipped")
        if st == "stale":
            # Preserve prior snapshot entries when tool is offline/unreadable
            old_paths = (prev_sources.get(src_name) or {}).get("paths", [])
            out_sources[src_name] = {
                "paths": sorted(set(str(x) for x in old_paths)),
                "status": "stale",
            }
        elif st == "skipped":
            out_sources[src_name] = {"paths": [], "status": "skipped"}
        else:
            sanitized: set[str] = set()
            for rp in live_entry.get("raw_paths", []):
                s = sanitize_path_for_snapshot(rp, workspace_root, vetted, placement=placement)
                if s:
                    sanitized.add(s)
            out_sources[src_name] = {"paths": sorted(sanitized), "status": "ok"}

    return {
        "machine_id": machine_id,
        "present_projects": sorted(set(present_projects)),
        "schema_version": 1,
        "sources": out_sources,
    }


# ==================== Recursive Cross-Machine --who-uses ====================


def resolve_who_uses_target(
    target: str,
    projects: list[dict[str, Any]],
    workspace_root: Path,
    hub_root: Path | None = None,
) -> dict[str, Any]:
    raw = target.strip()
    low = raw.lower()
    matched_proj: dict[str, Any] | None = None
    for p in projects:
        if str(p["id"]).lower() == low:
            matched_proj = p
            break
    if matched_proj is None:
        for p in projects:
            if any(str(a).lower() == low for a in p.get("aliases", [])):
                matched_proj = p
                break

    if matched_proj is not None:
        if hub_root is not None:
            hub_decl = get_hub_declared_rel(projects)
            abs_path = resolve_project_path(matched_proj, workspace_root, hub_root, hub_decl)
            rel_posix = path_to_rel_under_workspace(abs_path, workspace_root)
        else:
            rel_posix = normalize_rel_posix(str(matched_proj["path"]))
            abs_path = (workspace_root / rel_posix).resolve(strict=False)
        return {
            "query": raw,
            "matched_project_id": matched_proj["id"],
            "abs_path": str(abs_path),
            "rel_path": rel_posix,
            "exists": abs_path.exists(),
        }

    p_obj = Path(raw)
    if p_obj.is_absolute():
        abs_path = p_obj.resolve(strict=False)
    else:
        abs_path = (workspace_root / raw).resolve(strict=False)
    rel_posix = path_to_rel_under_workspace(abs_path, workspace_root)
    return {
        "query": raw,
        "matched_project_id": None,
        "abs_path": str(abs_path),
        "rel_path": rel_posix,
        "exists": abs_path.exists(),
    }


def query_who_uses(
    target: str,
    workspace_root: Path,
    hub_root: Path,
    projects: list[dict[str, Any]],
    machine_id: str,
    local_cfg: dict[str, Any] | None = None,
    include_live_git_status: bool = True,
    include_orca: bool = True,
    live_scan_cache: dict[str, Any] | None = None,
) -> dict[str, Any]:
    resolved = resolve_who_uses_target(target, projects, workspace_root, hub_root=hub_root)
    target_abs_posix = Path(resolved["abs_path"]).as_posix()
    target_rel = resolved["rel_path"]

    live_scan = live_scan_cache or scan_local_bindings(
        workspace_root, local_cfg=local_cfg, include_orca=include_orca, hub_root=hub_root
    )

    local_hits: list[dict[str, Any]] = []
    source_statuses: dict[str, str] = {}
    for src_name in ("agy", "dsh", "git", "orca", "sourcegit"):
        entry = live_scan["sources"].get(src_name, {"status": "skipped", "raw_paths": []})
        source_statuses[src_name] = entry.get("status", "skipped")
        for rp in entry.get("raw_paths", []):
            p_abs_posix = Path(rp).resolve(strict=False).as_posix()
            rel_kind = paths_overlap(target_abs_posix, p_abs_posix)
            if rel_kind:
                local_hits.append(
                    {
                        "source": src_name,
                        "relation": rel_kind,
                        "path": rp,
                        "rel_path": path_to_rel_under_workspace(rp, workspace_root),
                        "exists": Path(rp).exists(),
                    }
                )

    # Check git dirty state & worktrees for any overlapping git repos
    git_details: list[dict[str, Any]] = []
    if include_live_git_status:
        checked_repos: set[str] = set()
        for wt in live_scan["sources"].get("git", {}).get("worktrees", []):
            wt_abs = Path(wt["worktree"]).as_posix()
            main_abs = Path(wt["main_repo"]).as_posix()
            rel_wt = paths_overlap(target_abs_posix, wt_abs)
            rel_main = paths_overlap(target_abs_posix, main_abs)
            if rel_wt or rel_main:
                key = wt_abs.lower()
                if key in checked_repos:
                    continue
                checked_repos.add(key)
                wt_path = Path(wt["worktree"])
                dirty_count = 0
                if wt_path.is_dir():
                    porc = run_git(["status", "--porcelain"], cwd=wt_path, timeout=5.0)
                    if porc.returncode == 0 and porc.stdout.strip():
                        dirty_count = len(porc.stdout.strip().splitlines())
                git_details.append(
                    {
                        "path": wt["worktree"],
                        "main_repo": wt["main_repo"],
                        "branch": wt["branch"],
                        "relation": rel_wt or f"worktree_of_{rel_main}",
                        "dirty_count": dirty_count,
                    }
                )

    # Cross-machine snapshots
    all_snaps = load_all_snapshots(hub_root, "bindings")
    remote_hits: list[dict[str, Any]] = []
    if target_rel:
        for mid, snap in sorted(all_snaps.items()):
            if mid == machine_id:
                continue
            for src_name, src_obj in sorted((snap.get("sources") or {}).items()):
                st = src_obj.get("status", "unknown")
                for sp in src_obj.get("paths", []):
                    rel_kind = paths_overlap(target_rel, sp)
                    if rel_kind:
                        remote_hits.append(
                            {
                                "machine": mid,
                                "source": src_name,
                                "source_status": st,
                                "relation": rel_kind,
                                "rel_path": sp,
                            }
                        )

    safe_to_modify = (
        len(local_hits) == 0
        and len(remote_hits) == 0
        and all(g["dirty_count"] == 0 for g in git_details)
    )
    return {
        "target": resolved,
        "machine_id": machine_id,
        "source_statuses": source_statuses,
        "local_hits": local_hits,
        "git_details": git_details,
        "remote_hits": remote_hits,
        "safe_to_delete_or_rename": safe_to_modify,
    }


# ==================== Bounded Directory Stats (--stats) ====================


def _dir_size_and_files(root: Path, skip_stats_snapshots: bool = True) -> tuple[int, int]:
    """Fast iterative scandir walk skipping reparse points/symlinks (and self-referential *.stats.json)."""
    total_files = 0
    total_bytes = 0
    if not root.exists():
        return 0, 0
    if root.is_file():
        try:
            return 1, root.stat().st_size
        except OSError:
            return 0, 0
    stack: list[Path] = [root]
    while stack:
        cur = stack.pop()
        in_snapshots = skip_stats_snapshots and cur.name.lower() == "snapshots"
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if hasattr(os.path, "isjunction") and os.path.isjunction(entry.path):
                                continue
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            if in_snapshots and entry.name.lower().endswith(".stats.json"):
                                continue
                            total_files += 1
                            total_bytes += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total_files, total_bytes


def compute_workspace_stats(
    machine_id: str,
    workspace_root: Path,
    projects: list[dict[str, Any]],
    placement: dict[str, Any] | None = None,
    hub_root: Path | None = None,
) -> dict[str, Any]:
    """Bounded stats snapshot: ONLY configured zones totals + registered projects (zero unregistered subdirs)."""
    zidx = build_zone_index(placement)
    zones_out: list[dict[str, Any]] = []
    grand_files = 0
    grand_bytes = 0
    for z in zidx["zones"]:
        zone_key = z["key"]
        dir_name = z["dir"]
        zpath = workspace_root / dir_name
        exists = zpath.is_dir()
        fcount, bsize = _dir_size_and_files(zpath) if exists else (0, 0)
        grand_files += fcount
        grand_bytes += bsize
        zones_out.append(
            {
                "dir": dir_name,
                "exists": exists,
                "file_count": fcount,
                "size_bytes": bsize,
                "zone": zone_key,
            }
        )

    hub_decl = get_hub_declared_rel(projects)
    projects_out: list[dict[str, Any]] = []
    for p in sorted(projects, key=lambda x: str(x["id"]).lower()):
        decl_rel = normalize_rel_posix(str(p["path"]))
        if hub_root is not None:
            full = resolve_project_path(p, workspace_root, hub_root, hub_decl)
        else:
            full = (workspace_root / decl_rel).resolve(strict=False)
        rel_ws = path_to_rel_under_workspace(full, workspace_root)
        exists = full.exists()
        fcount, bsize = _dir_size_and_files(full) if exists else (0, 0)
        projects_out.append(
            {
                "domain": p["domain"],
                "exists": exists,
                "file_count": fcount,
                "id": p["id"],
                "path": rel_ws or decl_rel,
                "size_bytes": bsize,
                "zone": derive_zone(rel_ws, placement),
            }
        )

    return {
        "machine_id": machine_id,
        "projects": projects_out,
        "schema_version": 1,
        "total_bytes": grand_bytes,
        "total_files": grand_files,
        "zones": zones_out,
    }
