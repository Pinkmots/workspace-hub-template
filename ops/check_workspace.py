#!/usr/bin/env python3
"""Workspace Health, Multi-Tool Binding & Bounded Stats Engine (v3 · N-machine pure stdlib).

Modes:
- Default health check (100% PURE READ-ONLY; compatible with `--strict-dirty` and `git pull --rebase`):
  1. Registry (projects.yaml v3) & placement.json schema + duplicate id/alias & id<->alias collision
  2. Path existence (hub missing -> ERROR; unpulled non-planned -> OK + cross-machine typo WARN)
  3. Git repos (3-state auto-derivation, all remotes/pushurls, local core.hooksPath override,
     unregistered repos skipping 90_Archive/ & ignored_legacy_repos)
  4. Multi-tool bindings one-way broken-link WARN + ignored_agy_orphans + snapshot drift notice
  5. Global Git guard (~/.config/git vs infra/git_guard/ 5-file SHA-256 parity + gitleaks)
  6. Navigator plugin mounts, zero-intrusion contract (dont_write_bytecode), mcp_config portability,
     and ui/src vs ui/dist/panel.html freshness check
- `--who-uses <target>` : Recursive local + cross-machine binding & git dirty status check
- `--stats`             : On-demand bounded stats (6 zones + registered projects ONLY)
- `--update-snapshots`  : Explicit opt-in write of `<machine_id>.bindings.json` (and `.stats.json` with `--stats`)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

_OPS_DIR = Path(__file__).resolve().parent
if str(_OPS_DIR) not in sys.path:
    sys.path.insert(0, str(_OPS_DIR))

import workspace_lib as wl  # noqa: E402

GUARD_REL_FILES = (
    "ignore",
    "hooks/pre-commit",
    "hooks/pre_commit_secret_guard.py",
    "hooks/pre-push",
    "hooks/pre_push_guard.py",
)

PLUGIN_RUNTIME_FILES = (
    "plugin.json",
    "mcp_config.json",
    "README.md",
    "assets/logo.svg",
    "server/nav_mcp_server.py",
    "ui/dist/panel.html",
    "skills/workspace-navigator/SKILL.md",
)


def _format_bytes(num_bytes: int) -> str:
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            return f"{val:.2f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{num_bytes} B"


def _is_network_remote_url(raw_url: str) -> bool:
    url = raw_url.strip()
    if not url:
        return False
    low = url.lower()
    if low.startswith("file://"):
        return False
    if re.match(r"^[A-Za-z]:[\\/]", url) or url.startswith(("/", "\\\\", "./", "../")):
        return False
    if "://" in url:
        return True
    if re.match(r"^(?:[^@/\s]+@)?([^:/\s]+):(.+)$", url):
        return True
    if Path(url).exists():
        return False
    return True


def _get_all_git_remote_urls(repo_dir: Path) -> list[tuple[str, str]]:
    """Return all configured (config_key, url) pairs including remote.*.url and remote.*.pushurl."""
    res = wl.run_git(["config", "--local", "--get-regexp", r"^remote\..*\.(url|pushurl)$"], cwd=repo_dir)
    if res.returncode != 0 or not res.stdout.strip():
        return []
    out: list[tuple[str, str]] = []
    for line in res.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            out.append((parts[0].strip(), parts[1].strip()))
    return out


def _get_local_hooks_path(repo_dir: Path) -> str:
    res = wl.run_git(["config", "--local", "--get", "core.hooksPath"], cwd=repo_dir)
    return res.stdout.strip() if res.returncode == 0 else ""


def _has_ancestor_git_within_bounds(
    full_path: Path, bounds: list[Path], workspace_root: Path | None = None
) -> bool:
    ws_resolved = workspace_root.resolve(strict=False) if workspace_root is not None else None
    full_res = full_path.resolve(strict=False)
    for bound in bounds:
        b_res = bound.resolve(strict=False)
        include_root = ws_resolved is None or b_res != ws_resolved
        cur = full_res.parent
        while True:
            try:
                cur.relative_to(b_res)
            except ValueError:
                break
            if cur == b_res and not include_root:
                break
            if (cur / ".git").exists():
                return True
            if cur == b_res or cur.parent == cur:
                break
            cur = cur.parent
    return False


def check_registry_and_placement(
    reg_data: dict[str, Any],
    placement: dict[str, Any] | None,
    hub_root: Path,
) -> tuple[dict[str, int], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    domains = reg_data.get("domains") or {}
    projects = reg_data.get("projects") or []

    counts = {d: 0 for d in wl.VALID_DOMAINS}
    seen_ids: dict[str, str] = {}
    seen_aliases: dict[str, str] = {}

    # 1) Validate domains block (hub/queue/active required; infra optional)
    for dom in wl.PROJECT_DOMAINS:
        if dom not in domains:
            errors.append(f"domains: missing required domain '{dom}'")
    for dom, spec in domains.items():
        if dom not in wl.VALID_DOMAINS:
            errors.append(f"domains: unknown domain key '{dom}'")
            continue
        if not isinstance(spec, dict) or not spec.get("dashboard") or not spec.get("label"):
            errors.append(f"domains.{dom}: requires both 'dashboard' and 'label'")
            continue
        dash_path = hub_root / Path(str(spec["dashboard"]))
        if not dash_path.is_file():
            errors.append(f"domains.{dom}: dashboard file not found: {spec['dashboard']}")

    # 2) Validate projects entries
    for idx, p in enumerate(projects):
        pid = str(p.get("id") or f"<idx:{idx}>")
        missing = [k for k in wl.REQUIRED_PROJECT_FIELDS if k not in p or p[k] in (None, "")]
        if missing:
            errors.append(f"registry entry '{pid}' missing required fields: {', '.join(missing)}")
            continue

        extra = sorted(k for k in p.keys() if k not in wl.ALLOWED_PROJECT_FIELDS)
        if extra:
            errors.append(f"{pid}: disallowed legacy/unknown fields: {', '.join(extra)}")

        pid_low = pid.lower()
        if pid_low in seen_ids:
            errors.append(f"duplicate project id: '{pid}'")
        seen_ids[pid_low] = pid

        dom = str(p["domain"])
        if dom not in wl.PROJECT_DOMAINS:
            errors.append(
                f"{pid}: invalid domain '{dom}' (expected one of {', '.join(wl.PROJECT_DOMAINS)})"
            )
        else:
            counts[dom] += 1

        sync_mode = str(p["sync"])
        if sync_mode not in wl.VALID_SYNCS:
            errors.append(
                f"{pid}: invalid sync '{sync_mode}' (expected one of {', '.join(wl.VALID_SYNCS)})"
            )

        if not isinstance(p.get("planned", False), bool):
            errors.append(f"{pid}: planned must be boolean")

        for alias in p.get("aliases", []):
            al = str(alias).strip().lower()
            if not al:
                continue
            if al in seen_aliases and seen_aliases[al] != pid:
                errors.append(
                    f"duplicate alias '{alias}' shared by '{seen_aliases[al]}' and '{pid}'"
                )
            seen_aliases[al] = pid

    # Check id <-> alias collisions across entire registry
    for al, owner in seen_aliases.items():
        if al in seen_ids:
            errors.append(
                f"alias '{al}' on '{owner}' collides with project id '{seen_ids[al]}'"
            )

    # 3) Validate placement.json (v2 with v1 backward compatibility)
    if placement is None:
        errors.append("registry/placement.json missing or invalid JSON")
    else:
        for req_key in ("zones", "top_alerts", "scenarios", "guardrails"):
            if req_key not in placement:
                errors.append(f"registry/placement.json missing required section '{req_key}'")

        raw_zones = placement.get("zones")
        seen_zone_keys: set[str] = set()
        seen_zone_dirs: set[str] = set()
        missing_v2_policy = False

        if not isinstance(raw_zones, list) or not raw_zones:
            errors.append("registry/placement.json 'zones' must be a non-empty list")
        else:
            for zidx_i, z in enumerate(raw_zones):
                if not isinstance(z, dict):
                    errors.append(f"placement.json zones[{zidx_i}] must be an object")
                    continue
                zkey = str(z.get("key") or "").strip()
                zdir = str(z.get("dir") or "").strip()
                zlabel = str(z.get("label") or "").strip()

                if not zkey:
                    errors.append(f"placement.json zones[{zidx_i}] missing non-empty 'key'")
                elif zkey.lower() == "other":
                    errors.append(f"placement.json zones[{zidx_i}] key 'other' is reserved")
                elif not re.fullmatch(r"[a-z0-9_-]+", zkey):
                    errors.append(
                        f"placement.json zones[{zidx_i}] invalid key '{zkey}' (expected ^[a-z0-9_-]+$)"
                    )
                elif zkey.lower() in seen_zone_keys:
                    errors.append(f"placement.json duplicate zone key '{zkey}'")
                else:
                    seen_zone_keys.add(zkey.lower())

                if not zdir:
                    errors.append(f"placement.json zones[{zidx_i}] missing non-empty 'dir'")
                elif "/" in zdir or "\\" in zdir or ".." in zdir or zdir == ".":
                    errors.append(
                        f"placement.json zones[{zidx_i}] invalid dir '{zdir}' (must be a single folder name)"
                    )
                elif zdir.lower() in seen_zone_dirs:
                    errors.append(f"placement.json duplicate zone dir '{zdir}'")
                else:
                    seen_zone_dirs.add(zdir.lower())

                if not zlabel:
                    errors.append(f"placement.json zones[{zidx_i}] missing non-empty 'label'")

                for bfield in ("register_projects", "sensitive", "skip_git_scan", "public_sanitize"):
                    if bfield in z:
                        if not isinstance(z[bfield], bool):
                            errors.append(
                                f"placement.json zone '{zkey or zidx_i}' field '{bfield}' must be boolean"
                            )
                    elif bfield in ("sensitive", "skip_git_scan", "public_sanitize"):
                        missing_v2_policy = True

                if "sanitize_depth" in z:
                    sd = z["sanitize_depth"]
                    if not isinstance(sd, int) or isinstance(sd, bool) or sd < 1:
                        errors.append(
                            f"placement.json zone '{zkey or zidx_i}' field 'sanitize_depth' must be integer >= 1"
                        )

        # Validate {zone:<key>} placeholders in scenarios[].path_template
        raw_scenarios = placement.get("scenarios")
        if isinstance(raw_scenarios, list):
            for sc in raw_scenarios:
                if not isinstance(sc, dict):
                    continue
                tpl = str(sc.get("path_template") or "")
                sc_id = str(sc.get("id") or "<unknown>")
                for ref_key in re.findall(r"\{zone:([^}]+)\}", tpl):
                    if ref_key.lower() not in seen_zone_keys:
                        errors.append(
                            f"placement.json scenario '{sc_id}' has unresolved {{zone:{ref_key}}} "
                            "(not declared in zones[].key)"
                        )

        schema_ver_raw = placement.get("schema_version")
        try:
            schema_ver = int(schema_ver_raw) if schema_ver_raw is not None else 1
        except (TypeError, ValueError):
            schema_ver = 1
        if schema_ver < 2 or missing_v2_policy:
            warnings.append(
                f"placement.json schema_version={schema_ver} uses v1 compatibility defaults "
                "(consider upgrading to v2 with explicit sensitive/skip_git_scan/public_sanitize flags; see USAGE_GUIDE.md)"
            )

    return counts, errors, warnings


def check_paths(
    projects: list[dict[str, Any]],
    workspace_root: Path,
    hub_root: Path,
    machine_id: str,
) -> tuple[dict[str, int], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    all_snaps = wl.load_all_snapshots(hub_root, "bindings")
    remote_present: set[str] = set()
    any_present_data = False
    for mid, snap in all_snaps.items():
        if mid == machine_id:
            continue
        plist = snap.get("present_projects")
        if isinstance(plist, list) and plist:
            any_present_data = True
            remote_present.update(str(x).lower() for x in plist)

    hub_decl = wl.get_hub_declared_rel(projects)
    stats = {"present": 0, "unpulled": 0, "planned": 0}
    for p in projects:
        full = wl.resolve_project_path(p, workspace_root, hub_root, hub_decl)
        rel_ws = wl.path_to_rel_under_workspace(full, workspace_root)
        disp = rel_ws or str(full)
        if p.get("planned"):
            stats["planned"] += 1
            continue
        if full.exists():
            stats["present"] += 1
            continue
        # Missing locally
        if p["domain"] == "hub":
            errors.append(f"missing hub path: {p['id']} -> {disp}")
        else:
            stats["unpulled"] += 1
            if str(p["id"]).lower() not in remote_present:
                suffix = (
                    " (not seen in any other machine snapshot)"
                    if any_present_data
                    else " (not found locally; verify path or run --update-snapshots on host owning it)"
                )
                warnings.append(f"project '{p['id']}' missing locally: {disp}{suffix}")

    return stats, errors, warnings


def check_git_repos(
    projects: list[dict[str, Any]],
    placement: dict[str, Any] | None,
    workspace_root: Path,
    hub_root: Path,
    strict_dirty: bool,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    repo_rows: list[dict[str, Any]] = []
    registered_git_rel: set[str] = set()

    zidx = wl.build_zone_index(placement)
    skip_prefixes = wl.get_skip_git_scan_prefixes(placement)
    ignored_legacy = {
        wl.normalize_rel_posix(x).lower()
        for x in ((placement or {}).get("ignored_legacy_repos") or [])
        if isinstance(x, str) and x.strip()
    }

    def _is_sensitive_rel(rel_posix: str | None) -> bool:
        if not rel_posix:
            return False
        head = wl.normalize_rel_posix(rel_posix).split("/", 1)[0].lower()
        z = zidx["by_dir"].get(head)
        return bool(z and z["sensitive"])

    hub_decl = wl.get_hub_declared_rel(projects)
    bounds = [workspace_root, hub_root]

    for p in projects:
        if p.get("planned"):
            continue
        full = wl.resolve_project_path(p, workspace_root, hub_root, hub_decl)
        rel_ws = wl.path_to_rel_under_workspace(full, workspace_root)
        disp = rel_ws or str(full)
        if not full.exists():
            continue

        own_git = (full / ".git").exists()
        sync_mode = str(p["sync"])

        if not own_git:
            if sync_mode == "manual":
                continue
            # Auto-derive state 2: ancestor repo within workspace_root or hub_root (e.g. workspace_navigator)
            if _has_ancestor_git_within_bounds(full, bounds, workspace_root=workspace_root):
                continue
            # Auto-derive state 3: sync != manual, on disk, no own or ancestor .git -> ERROR
            errors.append(
                f"git repo missing .git directory (sync={sync_mode}): {p['id']} -> {disp}"
            )
            continue

        # Own .git directory/file exists
        if rel_ws:
            registered_git_rel.add(wl.normalize_rel_posix(rel_ws).lower())

        head = wl.run_git(["rev-parse", "--short", "HEAD"], cwd=full).stdout.strip() or "?"
        branch = wl.run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=full).stdout.strip() or "?"
        porcelain = wl.run_git(["status", "--porcelain"], cwd=full).stdout.strip()
        dirty_count = len(porcelain.splitlines()) if porcelain else 0
        state = "clean" if dirty_count == 0 else f"dirty({dirty_count})"

        if dirty_count > 0:
            msg = f"git repo dirty: {p['id']} ({disp}) [{dirty_count} changed path(s)]"
            if strict_dirty:
                errors.append(msg)
            else:
                warnings.append(msg)

        # Audit ALL remotes & pushurls
        remote_pairs = _get_all_git_remote_urls(full)
        origin_urls = [u for k, u in remote_pairs if k.lower().startswith("remote.origin.")]
        net_remotes = [(k, u) for k, u in remote_pairs if _is_network_remote_url(u)]

        if sync_mode == "github" and not origin_urls:
            errors.append(f"sync=github repo missing origin remote: {p['id']} ({disp})")

        if sync_mode == "local_git" and net_remotes:
            for rk, ru in net_remotes:
                errors.append(
                    f"SECURITY BOUNDARY: sync=local_git repo '{p['id']}' ({disp}) has network remote {rk}={ru}"
                )
        elif sync_mode == "manual":
            if net_remotes:
                if _is_sensitive_rel(rel_ws):
                    for rk, ru in net_remotes:
                        errors.append(
                            f"SECURITY BOUNDARY: sync=manual sensitive repo '{p['id']}' ({disp}) has network remote {rk}={ru}"
                        )
                else:
                    rk0, ru0 = net_remotes[0]
                    extra_cnt = f" (+{len(net_remotes) - 1} more)" if len(net_remotes) > 1 else ""
                    warnings.append(
                        f"project '{p['id']}' ({disp}) has .git with network remote {rk0}={ru0}{extra_cnt} "
                        "while sync='manual' (if hosted on private GitHub and enabling git_guard, set sync: github)"
                    )
            else:
                warnings.append(
                    f"project '{p['id']}' ({disp}) has .git on disk but sync='manual' (set local_git or github)"
                )

        # Audit local core.hooksPath override (bypasses global pre-commit / pre-push!)
        local_hooks = _get_local_hooks_path(full)
        if local_hooks:
            msg = (
                f"local core.hooksPath='{local_hooks}' in '{p['id']}' ({disp}) "
                "overrides global git_guard (pre-commit & pre-push bypassed)"
            )
            if _is_sensitive_rel(rel_ws):
                errors.append(f"SECURITY BOUNDARY: {msg}")
            else:
                warnings.append(msg)

        repo_rows.append(
            {
                "id": p["id"],
                "sync": sync_mode,
                "branch": branch,
                "head": head,
                "state": state,
                "path": disp,
                "local_hooks_path": local_hooks,
                "remotes": len(remote_pairs),
            }
        )

    # Scan for unregistered .git repos (skipping configured skip_git_scan zones & exempting ignored_legacy_repos)
    discovered_repos, _ = wl.discover_git_repos_and_worktrees(
        workspace_root, skip_prefixes=skip_prefixes
    )
    for repo_dir in discovered_repos:
        rel = wl.path_to_rel_under_workspace(repo_dir, workspace_root)
        if not rel:
            continue
        rel_low = wl.normalize_rel_posix(rel).lower()
        if rel_low in registered_git_rel or rel_low in ignored_legacy:
            continue

        warnings.append(f"unregistered .git repository discovered: {rel}")

        # Still enforce security checks on unregistered sensitive-zone repos
        if _is_sensitive_rel(rel):
            for rk, ru in _get_all_git_remote_urls(repo_dir):
                if _is_network_remote_url(ru):
                    errors.append(
                        f"SECURITY BOUNDARY: unregistered sensitive repo ({rel}) has network remote {rk}={ru}"
                    )
            lh = _get_local_hooks_path(repo_dir)
            if lh:
                errors.append(
                    f"SECURITY BOUNDARY: unregistered sensitive repo ({rel}) overrides core.hooksPath='{lh}'"
                )

    return repo_rows, errors, warnings


def check_bindings_and_snapshots(
    projects: list[dict[str, Any]],
    placement: dict[str, Any] | None,
    workspace_root: Path,
    hub_root: Path,
    machine_id: str,
    machine_configured: bool,
    local_cfg: dict[str, Any],
    update_snapshots: bool,
) -> tuple[dict[str, Any], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    live_scan = wl.scan_local_bindings(
        workspace_root, local_cfg=local_cfg, include_orca=True, hub_root=hub_root
    )
    ignored_orphans = {
        wl.normalize_rel_posix(str(x)).lower()
        for x in (local_cfg.get("ignored_agy_orphans") or [])
        if str(x).strip()
    }

    source_summary: dict[str, Any] = {}
    missing_count = 0
    ignored_count = 0

    for src_name in ("agy", "dsh", "git", "orca", "sourcegit"):
        entry = live_scan["sources"].get(src_name, {"status": "skipped", "raw_paths": []})
        st = entry.get("status", "skipped")
        raw_paths = entry.get("raw_paths", [])
        source_summary[src_name] = {"status": st, "count": len(raw_paths)}
        if st != "ok":
            continue
        for rp in raw_paths:
            p_obj = Path(rp)
            if p_obj.exists():
                continue
            rel = wl.path_to_rel_under_workspace(rp, workspace_root)
            rel_low = (rel or "").lower()
            abs_low = rp.replace("\\", "/").strip().lower()
            if src_name == "agy" and (rel_low in ignored_orphans or abs_low in ignored_orphans):
                ignored_count += 1
                continue
            missing_count += 1
            # One-way broken-link check ALWAYS emits WARN (never ERROR, per P0-6)
            warnings.append(f"broken {src_name.upper()} binding (path missing on disk): {rel or rp}")

    # Build sanitized payload and compare read-only against existing snapshot (skip in single-machine unconfigured mode)
    snapshot_changed = False
    snapshot_updated = False
    snapshot_file_rel = ""

    if not machine_configured:
        if update_snapshots:
            errors.append(
                "cannot --update-snapshots without configured machine_id "
                "(run ops/deploy.ps1 -MachineId <short_name> or pass --machine <short_name>; raw hostname is forbidden)"
            )
    else:
        snap_path = wl.snapshots_dir(hub_root) / f"{machine_id}.bindings.json"
        snapshot_file_rel = str(snap_path.relative_to(hub_root).as_posix())
        existing_snap = None
        if snap_path.is_file():
            try:
                existing_snap = json.loads(snap_path.read_text(encoding="utf-8"))
            except Exception:
                existing_snap = None

        new_payload = wl.build_bindings_snapshot_payload(
            machine_id=machine_id,
            workspace_root=workspace_root,
            projects=projects,
            placement=placement or {},
            live_scan=live_scan,
            previous_snapshot=existing_snap,
            hub_root=hub_root,
        )
        serialized_new = json.dumps(new_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        serialized_old = snap_path.read_text(encoding="utf-8") if snap_path.is_file() else None
        snapshot_changed = serialized_new != serialized_old

        if update_snapshots:
            snapshot_updated = wl.write_json_if_changed(snap_path, new_payload)
            snapshot_changed = False

    all_snaps = wl.load_all_snapshots(hub_root, "bindings")
    info = {
        "sources": source_summary,
        "broken_links": missing_count,
        "ignored_orphans": ignored_count,
        "snapshot_machines": sorted(all_snaps.keys()),
        "snapshot_drift": snapshot_changed,
        "snapshot_updated": snapshot_updated,
        "snapshot_file": snapshot_file_rel,
    }
    return info, errors, warnings


def _same_resolved_path(p1: Path, p2: Path) -> bool:
    return os.path.normcase(str(p1.resolve(strict=False))) == os.path.normcase(str(p2.resolve(strict=False)))


def check_git_guard(hub_root: Path) -> tuple[dict[str, Any], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    info: dict[str, Any] = {}

    excludes = wl.run_git(["config", "--global", "--get", "core.excludesfile"]).stdout.strip()
    hooks_path = wl.run_git(["config", "--global", "--get", "core.hooksPath"]).stdout.strip()
    info["core.excludesfile"] = excludes or "<unset>"
    info["core.hooksPath"] = hooks_path or "<unset>"

    git_cfg_dir = Path.home() / ".config" / "git"
    expected_hooks_dir = git_cfg_dir / "hooks"
    hooks_enabled = bool(hooks_path) and _same_resolved_path(
        Path(os.path.expanduser(hooks_path)), expected_hooks_dir
    )

    if not hooks_enabled:
        info["status"] = "skipped"
        info["parity"] = "skipped"
        info["gitleaks"] = "skipped"
        return info, errors, warnings

    if not excludes:
        errors.append("global git core.excludesfile is not set (run ops/deploy.ps1 -EnableGitGuard)")
    else:
        ex_path = Path(os.path.expanduser(excludes))
        if not ex_path.is_file():
            errors.append(f"global git ignore file missing: {ex_path}")

    hk_dir = Path(os.path.expanduser(hooks_path))
    if not hk_dir.is_dir():
        errors.append(f"global git hooks directory missing: {hk_dir}")

    guard_dir = hub_root / "infra" / "git_guard"
    matched = 0
    for rel in GUARD_REL_FILES:
        installed = git_cfg_dir / Path(rel)
        template = guard_dir / Path(rel)
        if not template.is_file():
            errors.append(f"repo git_guard template missing: infra/git_guard/{rel}")
            continue
        if not installed.is_file():
            errors.append(
                f"installed global git guard file missing: {installed} (run ops/deploy.ps1 -EnableGitGuard)"
            )
            continue
        if wl.sha256_file(installed) != wl.sha256_file(template):
            warnings.append(
                f"global git guard drift: ~/.config/git/{rel} differs from repo infra/git_guard/{rel} "
                "(run ops/deploy.ps1 -EnableGitGuard)"
            )
        else:
            matched += 1
    info["parity"] = f"{matched}/{len(GUARD_REL_FILES)}"

    gitleaks_bin = shutil.which("gitleaks")
    if not gitleaks_bin:
        winget_link = (
            Path.home()
            / "AppData"
            / "Local"
            / "Microsoft"
            / "WinGet"
            / "Links"
            / "gitleaks.exe"
        )
        if winget_link.is_file():
            gitleaks_bin = str(winget_link)
    if not gitleaks_bin:
        errors.append("gitleaks executable not found on PATH or WinGet Links")
        info["gitleaks"] = "<missing>"
    else:
        ver = subprocess.run(
            [gitleaks_bin, "version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        ).stdout.strip()
        info["gitleaks"] = ver or gitleaks_bin

    info["status"] = "fail" if errors else "ok"
    return info, errors, warnings


def check_navigator_mounts(hub_root: Path) -> tuple[dict[str, Any], list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    plugin_src = (hub_root / "plugins" / "workspace-navigator").resolve()
    skill_src = (plugin_src / "skills" / "workspace-navigator").resolve()

    agy_home = Path.home() / ".gemini"
    agy_plugin_dir = agy_home / "config" / "plugins" / "workspace-navigator"
    dsh_home_exists = (Path.home() / ".dsh").exists() or (Path.home() / ".agents").exists()
    dsh_skill_link = Path.home() / ".agents" / "skills" / "workspace-navigator"

    info: dict[str, Any] = {
        "repo_source": str(plugin_src),
        "agy_plugin": str(agy_plugin_dir),
        "agy_status": "skipped",
        "dsh_link": str(dsh_skill_link),
        "dsh_status": "skipped",
        "ui_dist_fresh": True,
    }

    # 1) Repo source files & mcp_config portability check
    for rel in PLUGIN_RUNTIME_FILES:
        src_f = plugin_src / Path(rel)
        if not src_f.is_file():
            errors.append(f"repo plugin file missing: plugins/workspace-navigator/{rel}")

    src_mcp = plugin_src / "mcp_config.json"
    if src_mcp.is_file():
        mcp_text = src_mcp.read_text(encoding="utf-8", errors="replace")
        if re.search(r"[A-Za-z]:[/\\]", mcp_text):
            errors.append("repo mcp_config.json contains hardcoded Windows drive path (must be portable)")

    # 2) ui/src vs ui/dist/panel.html freshness check
    dist_html = plugin_src / "ui" / "dist" / "panel.html"
    ui_src_dir = plugin_src / "ui" / "src"
    if dist_html.is_file() and ui_src_dir.is_dir():
        dist_mtime = dist_html.stat().st_mtime
        newest_src = 0.0
        newest_name = ""
        for cand in list(ui_src_dir.rglob("*")) + [plugin_src / "ui" / "build.mjs"]:
            if cand.is_file():
                mt = cand.stat().st_mtime
                if mt > newest_src:
                    newest_src = mt
                    newest_name = cand.relative_to(plugin_src).as_posix()
        if newest_src > dist_mtime + 1.0:
            info["ui_dist_fresh"] = False
            warnings.append(
                f"ui/dist/panel.html may be stale (newer source file: {newest_name}; run 'npm run build' in ui/)"
            )

    # 3) AGY Plugin mount (optional; skipped cleanly if AGY or plugin dir not installed)
    if agy_home.is_dir() and agy_plugin_dir.exists():
        is_reparse = agy_plugin_dir.is_symlink() or (
            hasattr(os.path, "isjunction") and os.path.isjunction(agy_plugin_dir)
        )
        if is_reparse:
            errors.append(
                f"AGY plugin mount is a junction/symlink ({agy_plugin_dir}); "
                "AGY skips junctions under plugins/. Run ops/deploy.ps1 -EnablePlugin."
            )
            info["agy_status"] = "invalid_junction"
        else:
            agy_errors_before = len(errors)
            agy_manifest = agy_plugin_dir / "plugin.json"
            agy_mcp_cfg = agy_plugin_dir / "mcp_config.json"
            agy_skill_md = agy_plugin_dir / "skills" / "workspace-navigator" / "SKILL.md"
            agy_server_py = agy_plugin_dir / "server" / "nav_mcp_server.py"

            if not agy_manifest.is_file():
                errors.append(f"AGY plugin.json missing: {agy_manifest}")
            else:
                try:
                    mdata = json.loads(agy_manifest.read_text(encoding="utf-8"))
                    if mdata.get("name") != "workspace-navigator":
                        errors.append(f"AGY plugin.json name mismatch: {mdata.get('name')!r}")
                except Exception as exc:
                    errors.append(f"AGY plugin.json invalid JSON: {exc}")

            if not agy_mcp_cfg.is_file():
                errors.append(f"AGY mcp_config.json missing: {agy_mcp_cfg}")
            else:
                try:
                    mcp_text = agy_mcp_cfg.read_text(encoding="utf-8")
                    if re.search(r"[A-Za-z]:[/\\]", mcp_text):
                        errors.append("AGY mcp_config.json contains hardcoded machine path")
                    mcp_data = json.loads(mcp_text)
                    if not isinstance(mcp_data.get("mcpServers"), dict) or "navigator" not in mcp_data["mcpServers"]:
                        errors.append("AGY mcp_config.json missing mcpServers.navigator entry")
                except Exception as exc:
                    errors.append(f"AGY mcp_config.json invalid JSON: {exc}")

            if not agy_skill_md.is_file():
                errors.append(f"AGY plugin SKILL.md missing: {agy_skill_md}")
            else:
                content = agy_skill_md.read_text(encoding="utf-8", errors="replace")
                if "projects.yaml" not in content:
                    warnings.append("AGY SKILL.md does not reference projects.yaml dynamically")
                if not re.search(r"(?m)^disable-model-invocation:\s*true\s*$", content):
                    errors.append(
                        "AGY SKILL.md missing 'disable-model-invocation: true' (daily auto-injection must stay off)"
                    )

            for forbidden in ("rules", "hooks.json", "agents"):
                if (agy_plugin_dir / forbidden).exists():
                    errors.append(
                        f"AGY workspace-navigator plugin must not contain '{forbidden}' (zero-intrusion violated)"
                    )

            # Inspect MCP tool visibility with dont_write_bytecode=True (no __pycache__ pollution!)
            if agy_server_py.is_file():
                prev_dwbc = sys.dont_write_bytecode
                sys.dont_write_bytecode = True
                try:
                    spec = importlib.util.spec_from_file_location("wn_server_check", str(agy_server_py))
                    if spec and spec.loader:
                        srv_mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(srv_mod)
                        tools = srv_mod.build_tool_definitions()
                        exposed = [
                            t.get("name")
                            for t in tools
                            if t.get("_meta", {}).get("ui", {}).get("visibility") != ["app"]
                        ]
                        if exposed:
                            errors.append(
                                f"AGY MCP tools violate app-only zero-intrusion contract: {exposed}"
                            )
                except Exception as exc:
                    errors.append(f"AGY nav_mcp_server.py failed contract inspection: {exc}")
                finally:
                    sys.dont_write_bytecode = prev_dwbc

            for rel in PLUGIN_RUNTIME_FILES:
                src_f = plugin_src / Path(rel)
                dst_f = agy_plugin_dir / Path(rel)
                if not dst_f.is_file():
                    errors.append(f"AGY installed file missing: {rel} (run ops/deploy.ps1 -EnablePlugin)")
                elif src_f.is_file() and wl.sha256_file(dst_f) != wl.sha256_file(src_f):
                    warnings.append(
                        f"AGY {rel} differs from repo plugins/workspace-navigator/{rel} (run ops/deploy.ps1 -EnablePlugin)"
                    )

            info["agy_status"] = "ok" if len(errors) == agy_errors_before else "error"

    # 4) DSH Skill Junction (optional; skipped cleanly if DSH/agents or skill link not installed)
    if dsh_home_exists and dsh_skill_link.exists():
        dsh_skill_md = dsh_skill_link / "SKILL.md"
        resolved = dsh_skill_link.resolve()
        info["dsh_resolved_target"] = str(resolved)
        if str(resolved).lower() != str(skill_src).lower():
            errors.append(
                f"DSH skill junction points to unexpected target: {resolved} (expected {skill_src})"
            )
            info["dsh_status"] = "mismatch"
        elif not dsh_skill_md.is_file():
            errors.append(f"DSH SKILL.md not readable through junction: {dsh_skill_md}")
            info["dsh_status"] = "error"
        else:
            info["dsh_status"] = "ok"

    info["status"] = (
        "fail"
        if errors
        else ("skipped" if info["agy_status"] == "skipped" and info["dsh_status"] == "skipped" else "ok")
    )
    return info, errors, warnings


def _print_who_uses_report(report: dict[str, Any]) -> None:
    tgt = report["target"]
    print("=" * 72)
    print(f"WHO-USES Binding Lookup | machine={report['machine_id']}")
    print(f"Query   : {tgt['query']}")
    print(f"Path    : {tgt['abs_path']} (exists={tgt['exists']})")
    if tgt.get("rel_path"):
        print(f"RelPath : {tgt['rel_path']}")
    if tgt.get("matched_project_id"):
        print(f"Project : {tgt['matched_project_id']}")
    st_str = " · ".join(f"{k}={v}" for k, v in sorted(report["source_statuses"].items()))
    print(f"Sources : {st_str}")
    print("-" * 72)

    local_hits = report["local_hits"]
    print(f"LOCAL BINDINGS ({len(local_hits)}):")
    if not local_hits:
        print("  (none)")
    for h in local_hits:
        print(
            f"  - [{h['source'].upper():<9}] ({h['relation']:<8}) {h.get('rel_path') or h['path']}"
            + ("" if h["exists"] else " [MISSING]")
        )

    git_details = report["git_details"]
    if git_details:
        print(f"\nGIT / WORKTREE DETAILS ({len(git_details)}):")
        for g in git_details:
            dirty_txt = f"dirty({g['dirty_count']})" if g["dirty_count"] else "clean"
            print(
                f"  - [{g['relation']}] branch={g['branch']} {dirty_txt} | {g['path']}"
            )

    remote_hits = report["remote_hits"]
    print(f"\nOTHER MACHINE SNAPSHOTS ({len(remote_hits)}):")
    if not remote_hits:
        print("  (none)")
    for rh in remote_hits:
        print(
            f"  - [{rh['machine']}:{rh['source'].upper()}] ({rh['relation']:<8}, {rh['source_status']}) {rh['rel_path']}"
        )

    print("-" * 72)
    verdict = "SAFE (no local/remote bindings or dirty git changes detected)" if report["safe_to_delete_or_rename"] else "PROTECTED (bindings or dirty changes found — review before deleting/renaming!)"
    print(f"VERDICT: {verdict}")


def _print_stats_report(stats: dict[str, Any], updated: bool | None) -> None:
    print("=" * 72)
    print(
        f"Workspace Directory Stats | machine={stats['machine_id']} | "
        f"total={stats['total_files']} files / {_format_bytes(stats['total_bytes'])}"
    )
    print("=" * 72)
    print(f"ZONES ({len(stats['zones'])}):")
    for z in stats["zones"]:
        ex = "" if z["exists"] else " [missing]"
        print(
            f"  - {z['dir']:<14} {z['file_count']:>8} files  {_format_bytes(z['size_bytes']):>12}{ex}"
        )
    print("\nREGISTERED PROJECTS (sorted by size desc):")
    for p in sorted(stats["projects"], key=lambda x: x["size_bytes"], reverse=True):
        ex = "" if p["exists"] else " [missing]"
        print(
            f"  - {p['id']:<22} {p['domain']:<6} {p['file_count']:>7} files  "
            f"{_format_bytes(p['size_bytes']):>12}  {p['path']}{ex}"
        )
    if updated is not None:
        print("-" * 72)
        print(f"Stats snapshot: {'UPDATED' if updated else 'UNCHANGED'}")


def main() -> int:
    wl.configure_stdio()
    local_cfg = wl.load_local_config()
    default_hub = wl.resolve_hub_root(anchor_file=Path(__file__), local_cfg=local_cfg)
    default_ws = wl.resolve_workspace_root(anchor_file=Path(__file__), local_cfg=local_cfg)

    parser = argparse.ArgumentParser(
        description="Workspace health check, multi-tool --who-uses lookup, and bounded --stats"
    )
    parser.add_argument("--machine", default="auto", help="Short machine id (default: env/local.json)")
    parser.add_argument(
        "--registry",
        type=Path,
        default=default_hub / "registry" / "projects.yaml",
        help="Path to registry/projects.yaml",
    )
    parser.add_argument(
        "--workspace-root",
        type=Path,
        default=default_ws,
        help="Workspace root directory",
    )
    parser.add_argument(
        "--strict-dirty",
        action="store_true",
        help="Treat dirty Git repositories as errors instead of warnings",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument(
        "--who-uses",
        metavar="TARGET",
        help="Recursive local + cross-machine binding lookup for a project id, alias, or path",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Compute bounded configured-zone + registered-project file count and byte size stats",
    )
    parser.add_argument(
        "--update-snapshots",
        action="store_true",
        help="Explicitly write deterministic snapshot(s) to infra/machines/snapshots/",
    )
    args = parser.parse_args()

    workspace_root: Path = args.workspace_root.resolve(strict=False)
    reg_path: Path = args.registry.resolve(strict=False)
    hub_root: Path = reg_path.parent.parent if reg_path.parent.name == "registry" else default_hub
    machine_id, machine_configured = wl.resolve_machine_id(args.machine, local_cfg=local_cfg)

    if not reg_path.is_file():
        sys.stderr.write(f"[ERROR] Registry not found: {reg_path}\n")
        return 1

    try:
        reg_data = wl.load_projects_yaml(reg_path)
    except Exception as exc:
        sys.stderr.write(f"[ERROR] Failed to parse {reg_path}: {exc}\n")
        return 1
    projects: list[dict[str, Any]] = reg_data.get("projects", [])

    try:
        placement: dict[str, Any] | None = wl.load_placement_json(hub_root)
    except Exception:
        placement = None

    # Mode A: --who-uses
    if args.who_uses:
        report = wl.query_who_uses(
            target=args.who_uses,
            workspace_root=workspace_root,
            hub_root=hub_root,
            projects=projects,
            machine_id=machine_id,
            local_cfg=local_cfg,
        )
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            _print_who_uses_report(report)
        return 0

    # Mode B: --stats (standalone on-demand stats + optional snapshot write)
    if args.stats:
        if args.update_snapshots and not machine_configured:
            sys.stderr.write(
                "[ERROR] Cannot write stats snapshot without configured machine_id "
                "(run ops/deploy.ps1 or pass --machine <short_name>).\n"
            )
            return 1
        stats_payload = wl.compute_workspace_stats(
            machine_id, workspace_root, projects, placement=placement, hub_root=hub_root
        )
        updated: bool | None = None
        if args.update_snapshots:
            snap_file = wl.snapshots_dir(hub_root) / f"{machine_id}.stats.json"
            updated = wl.write_json_if_changed(snap_file, stats_payload)
        if args.json:
            out = dict(stats_payload)
            if updated is not None:
                out["snapshot_updated"] = updated
            print(json.dumps(out, ensure_ascii=False, indent=2))
        else:
            _print_stats_report(stats_payload, updated)
        return 0

    # Mode C: Full health check (100% pure read-only unless --update-snapshots explicitly set)
    domain_counts, e1, w1 = check_registry_and_placement(reg_data, placement, hub_root)
    path_stats, e2, w2 = check_paths(projects, workspace_root, hub_root, machine_id)
    repo_rows, e3, w3 = check_git_repos(
        projects, placement, workspace_root, hub_root=hub_root, strict_dirty=args.strict_dirty
    )
    binding_info, e4, w4 = check_bindings_and_snapshots(
        projects=projects,
        placement=placement,
        workspace_root=workspace_root,
        hub_root=hub_root,
        machine_id=machine_id,
        machine_configured=machine_configured,
        local_cfg=local_cfg,
        update_snapshots=args.update_snapshots,
    )
    guard_info, e5, w5 = check_git_guard(hub_root)
    nav_info, e6, w6 = check_navigator_mounts(hub_root)

    all_errors = e1 + e2 + e3 + e4 + e5 + e6
    all_warnings = w1 + w2 + w3 + w4 + w5 + w6

    summary = {
        "machine": machine_id,
        "machine_configured": machine_configured,
        "workspace_root": str(workspace_root),
        "hub_root": str(hub_root),
        "registry": str(reg_path),
        "total_entries": len(projects),
        "domain_counts": domain_counts,
        "paths": path_stats,
        "git_repos": repo_rows,
        "bindings": binding_info,
        "git_guard": guard_info,
        "navigator": nav_info,
        "warnings": all_warnings,
        "errors": all_errors,
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 1 if all_errors else 0

    print("=" * 72)
    print(f"Workspace Health Check | machine={machine_id} | root={workspace_root}")
    print(f"Registry: {reg_path} ({len(projects)} entries)")
    print("=" * 72)
    print(
        f"[1/6] Registry & placement  : {'OK' if not e1 else 'FAIL'} "
        + "("
        + " · ".join(f"{k}={domain_counts.get(k, 0)}" for k in wl.PROJECT_DOMAINS)
        + ")"
    )
    print(
        f"[2/6] Path existence        : {'OK' if not e2 else 'FAIL'} "
        f"(present={path_stats['present']}, unpulled={path_stats['unpulled']}, planned={path_stats['planned']})"
    )
    dirty_repos = sum(1 for r in repo_rows if r["state"] != "clean")
    print(
        f"[3/6] Git repositories      : {'OK' if not e3 else 'FAIL'} "
        f"(checked={len(repo_rows)}, clean={len(repo_rows) - dirty_repos}, dirty={dirty_repos})"
    )
    for r in repo_rows:
        hk = f" [localHooks:{r['local_hooks_path']}]" if r["local_hooks_path"] else ""
        print(
            f"      - {r['id']:<20} {r['sync']:<10} {r['branch']:<12} "
            f"{r['head']:<8} {r['state']:<10} {r['path']}{hk}"
        )
    src_brief = " · ".join(
        f"{k}:{v['status']}({v['count']})" for k, v in sorted(binding_info["sources"].items())
    )
    print(f"[4/6] Tool bindings & snaps : {'OK' if not e4 else 'FAIL'} ({src_brief})")
    if binding_info["snapshot_updated"]:
        print(f"      - Snapshot UPDATED    : {binding_info['snapshot_file']}")
    elif binding_info["snapshot_drift"]:
        print(
            f"      - [INFO] Local bindings differ from {binding_info['snapshot_file']}; "
            "run 'py -3 -B ops/check_workspace.py --update-snapshots' to refresh."
        )
    if guard_info.get("status") == "skipped":
        print("[5/6] Global Git guard      : SKIP (optional; enable with ops/deploy.ps1 -EnableGitGuard)")
    else:
        print(
            f"[5/6] Global Git guard      : {'OK' if not e5 else 'FAIL'} "
            f"(parity={guard_info.get('parity')}, gitleaks={guard_info.get('gitleaks')})"
        )
    if not e6 and nav_info.get("status") == "skipped":
        print("[6/6] Navigator AGY+DSH     : SKIP (optional; enable with ops/deploy.ps1 -EnablePlugin)")
    else:
        print(
            f"[6/6] Navigator AGY+DSH     : {'OK' if not e6 else 'FAIL'} "
            f"(AGY={nav_info.get('agy_status')}, DSH={nav_info.get('dsh_status')}, ui_fresh={nav_info.get('ui_dist_fresh')})"
        )
    print("-" * 72)
    if all_warnings:
        print(f"WARNINGS ({len(all_warnings)}):")
        for w in all_warnings:
            print(f"  [WARN] {w}")
    if all_errors:
        print(f"ERRORS ({len(all_errors)}):")
        for err in all_errors:
            print(f"  [ERROR] {err}")
        print("-" * 72)
        print(f"RESULT: FAIL ({len(all_errors)} error(s), {len(all_warnings)} warning(s))")
        return 1

    print(f"RESULT: PASS (0 errors, {len(all_warnings)} warning(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
