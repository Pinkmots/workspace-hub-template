#!/usr/bin/env python3
"""Antigravity MCP App stdio server for workspace-navigator (v3 · N-machine thin shell).

Design principles:
- Pure Python 3 stdlib (zero third-party pip packages; runs cleanly with `py -3 -B`).
- Zero daily model intrusion: ALL tools declare `_meta.ui.visibility = ["app"]`.
- Zero business/company/machine hardcoding: reads `registry/projects.yaml` (v3),
  `registry/placement.json`, cross-machine snapshots in `infra/machines/snapshots/`,
  and machine-local overrides from `~/.config/workspace-hub/local.json`.
- Non-blocking UX: first paint uses on-disk snapshots; live `--who-uses` uses on-demand
  calls with 5-second TTL caching to keep single-threaded `run_stdio()` snappy.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

APP_URI = "ui://workspace-navigator/panel.html"
APP_MIME = "text/html;profile=mcp-app"
SERVER_NAME = "workspace-navigator"
SERVER_VERSION = "3.0.0"
DOMAIN_ORDER = ("hub", "queue", "active", "infra")
DOMAIN_DEFAULT_LABELS = {
    "hub": "Hub · 总控",
    "queue": "Queue · 施工域",
    "active": "Active · 在用域",
    "infra": "Infra · 基建域",
}

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PANEL_HTML_PATH = PLUGIN_ROOT / "ui" / "dist" / "panel.html"
LOCAL_CONFIG_PATH = Path.home() / ".config" / "workspace-hub" / "local.json"

# Short TTL cache for live `--who-uses` queries to avoid blocking stdio on rapid clicks
_WHO_USES_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_WHO_USES_TTL_SECONDS = 5.0


def _load_local_config() -> dict[str, Any]:
    if not LOCAL_CONFIG_PATH.is_file():
        return {}
    try:
        data = json.loads(LOCAL_CONFIG_PATH.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def resolve_workspace_root(local_cfg: dict[str, Any] | None = None) -> Path:
    env_root = os.environ.get("WORKSPACE_ROOT", "").strip()
    if env_root and Path(env_root).exists():
        return Path(env_root).resolve()
    cfg = local_cfg if local_cfg is not None else _load_local_config()
    cfg_ws = str(cfg.get("workspace_root") or "").strip()
    if cfg_ws and Path(cfg_ws).exists():
        return Path(cfg_ws).resolve()
    # Relative fallback if running inside repo tree (.../workspace_hub/plugins/workspace-navigator)
    repo_cand = PLUGIN_ROOT.parent.parent
    if (repo_cand / "registry" / "projects.yaml").is_file():
        if len(repo_cand.parents) >= 3 and repo_cand.parent.name.lower() == "workspace_ops":
            return repo_cand.parents[2].resolve()
    return Path(r"D:\Workspace")


def resolve_hub_root(workspace_root: Path, local_cfg: dict[str, Any] | None = None) -> Path:
    env_hub = os.environ.get("WORKSPACE_HUB_ROOT", "").strip()
    if env_hub and (Path(env_hub) / "registry" / "projects.yaml").is_file():
        return Path(env_hub).resolve()
    cfg = local_cfg if local_cfg is not None else _load_local_config()
    cfg_hub = str(cfg.get("hub_root") or "").strip()
    if cfg_hub and (Path(cfg_hub) / "registry" / "projects.yaml").is_file():
        return Path(cfg_hub).resolve()
    if (PLUGIN_ROOT.parent.parent / "registry" / "projects.yaml").is_file():
        return PLUGIN_ROOT.parent.parent.resolve()
    return (workspace_root / "40_Env" / "workspace_ops" / "workspace_hub").resolve()


def _load_workspace_lib(hub_root: Path) -> Any:
    lib_path = hub_root / "ops" / "workspace_lib.py"
    if not lib_path.is_file():
        raise FileNotFoundError(f"未找到共享引擎模块：{lib_path}")
    prev_dwbc = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("workspace_lib_nav", str(lib_path))
        if spec is None or spec.loader is None:
            raise RuntimeError(f"无法加载模块：{lib_path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = prev_dwbc


def resolve_panel_html_path() -> Path:
    override = os.environ.get("WORKSPACE_NAV_PANEL_HTML", "").strip()
    if override:
        return Path(override)
    return DEFAULT_PANEL_HTML_PATH


def load_panel_html() -> str:
    html_path = resolve_panel_html_path()
    if not html_path.is_file():
        raise FileNotFoundError(
            f"未找到面板单文件 HTML：{html_path}（请先在 ui/ 运行 npm run build 或运行 ops/deploy.ps1）"
        )
    text = html_path.read_text(encoding="utf-8")
    if not text.strip():
        raise RuntimeError(f"面板 HTML 为空：{html_path}")
    return text


def parse_cockpit(dashboard_path: Path | None) -> dict[str, Any]:
    exists = bool(dashboard_path and dashboard_path.is_file())
    result: dict[str, Any] = {
        "exists": exists,
        "path": str(dashboard_path) if dashboard_path else "",
        "uri": dashboard_path.resolve().as_uri() if exists and dashboard_path else "",
        "updated_at": "",
        "now": "",
        "next": "",
        "parked": "",
        "side": "",
    }
    if not exists or dashboard_path is None:
        return result

    text = dashboard_path.read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        stripped = line.strip()
        if not result["updated_at"] and "最后更新" in stripped:
            m = re.search(r"最后更新\*\*[:：]\s*(.+)$", stripped)
            if m:
                result["updated_at"] = m.group(1).strip()
        elif stripped.startswith("- **Now") and not result["now"]:
            result["now"] = re.sub(r"^- \*\*Now[^*]*\*\*[:：]\s*", "", stripped)
        elif stripped.startswith("- **Next") and not result["next"]:
            result["next"] = re.sub(r"^- \*\*Next[^*]*\*\*[:：]\s*", "", stripped)
        elif stripped.startswith("- **Parked") and not result["parked"]:
            result["parked"] = re.sub(r"^- \*\*Parked[^*]*\*\*[:：]\s*", "", stripped)
        elif stripped.startswith("- **侧线") and not result["side"]:
            result["side"] = re.sub(r"^- \*\*侧线[^*]*\*\*[:：]\s*", "", stripped)
    for key in ("now", "next", "parked", "side"):
        result[key] = result[key].replace("**", "").replace("`", "").strip()
    return result


def _has_ancestor_git(full_path: Path, workspace_root: Path, hub_root: Path | None = None) -> bool:
    ws_res = workspace_root.resolve(strict=False)
    full_res = full_path.resolve(strict=False)
    bounds: list[tuple[Path, bool]] = [(ws_res, False)]
    if hub_root is not None:
        hub_res = hub_root.resolve(strict=False)
        if hub_res != ws_res:
            bounds.append((hub_res, True))
    for b_res, include_root in bounds:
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


def _collect_snapshot_bindings_for_project(
    rel_posix: str,
    binding_snapshots: dict[str, dict[str, Any]],
    wl: Any,
) -> list[dict[str, str]]:
    hits: list[dict[str, str]] = []
    for mid, snap in sorted(binding_snapshots.items()):
        for src_name, src_obj in sorted((snap.get("sources") or {}).items()):
            st = str(src_obj.get("status") or "unknown")
            for sp in src_obj.get("paths", []):
                rel_kind = wl.paths_overlap(rel_posix, sp)
                if rel_kind:
                    hits.append(
                        {
                            "machine": mid,
                            "source": src_name,
                            "source_status": st,
                            "relation": rel_kind,
                            "rel_path": sp,
                        }
                    )
    return hits


def build_domains_payload(
    raw_domains: dict[str, Any], projects: list[dict[str, Any]], hub_root: Path
) -> list[dict[str, Any]]:
    counts = {k: 0 for k in DOMAIN_ORDER}
    for p in projects:
        d = str(p.get("domain") or "")
        if d in counts:
            counts[d] += 1

    out: list[dict[str, Any]] = []
    for key in DOMAIN_ORDER:
        spec = raw_domains.get(key) or {}
        dash_rel = str(spec.get("dashboard") or "")
        dash_path = (hub_root / Path(dash_rel)) if dash_rel else None
        dash_exists = bool(dash_path and dash_path.is_file())
        out.append(
            {
                "key": key,
                "label": str(spec.get("label") or DOMAIN_DEFAULT_LABELS[key]),
                "dashboard": dash_rel,
                "dashboard_path": str(dash_path) if dash_path else "",
                "dashboard_exists": dash_exists,
                "dashboard_uri": dash_path.resolve().as_uri() if dash_exists and dash_path else "",
                "count": None if key == "infra" else counts[key],
                "action": "open_lookup" if key == "infra" else "filter",
            }
        )
    return out


def build_overview_payload() -> dict[str, Any]:
    local_cfg = _load_local_config()
    workspace_root = resolve_workspace_root(local_cfg)
    hub_root = resolve_hub_root(workspace_root, local_cfg)
    wl = _load_workspace_lib(hub_root)

    registry_path = hub_root / "registry" / "projects.yaml"
    placement_path = hub_root / "registry" / "placement.json"
    if not registry_path.is_file():
        raise FileNotFoundError(f"未找到项目登记表：{registry_path}")
    if not placement_path.is_file():
        raise FileNotFoundError(f"未找到通用落位配置：{placement_path}")

    raw_reg = wl.load_projects_yaml(registry_path)
    placement = wl.load_placement_json(hub_root)
    machine_id, machine_configured = wl.resolve_machine_id("auto", local_cfg=local_cfg)

    binding_snaps = wl.load_all_snapshots(hub_root, "bindings")
    stats_snaps = wl.load_all_snapshots(hub_root, "stats")

    # Build quick lookup of which machines have each project id in their binding snapshots
    snap_presence: dict[str, list[str]] = {}
    for mid, snap in sorted(binding_snaps.items()):
        for pid in snap.get("present_projects", []) or []:
            snap_presence.setdefault(str(pid).lower(), []).append(mid)

    enriched: list[dict[str, Any]] = []
    stats = {
        "total": 0,
        "exists_on_disk": 0,
        "planned_count": 0,
        "git_count": 0,
        "domain_hub": 0,
        "domain_queue": 0,
        "domain_active": 0,
        "binding_machines": len(binding_snaps),
        "stats_machines": len(stats_snaps),
    }

    raw_projects = raw_reg.get("projects", [])
    hub_decl = wl.get_hub_declared_rel(raw_projects)

    for p in raw_projects:
        decl_rel = wl.normalize_rel_posix(str(p.get("path") or ""))
        full_path = wl.resolve_project_path(p, workspace_root, hub_root, hub_decl)
        rel_ws = wl.path_to_rel_under_workspace(full_path, workspace_root)
        exists = full_path.exists()
        planned = bool(p.get("planned", False))
        domain = str(p.get("domain") or "")
        sync_mode = str(p.get("sync") or "manual")
        zone = wl.derive_zone(rel_ws, placement)

        has_own_git = exists and (full_path / ".git").exists()
        is_git = has_own_git or (
            exists and sync_mode != "manual" and _has_ancestor_git(full_path, workspace_root, hub_root)
        )
        ai_files_detected = bool(
            exists and (full_path / "AGENTS.md").is_file() and (full_path / ".aiignore").is_file()
        )

        quick_docs: list[dict[str, str]] = []
        if exists and full_path.is_dir():
            for fname in ("HUB.md", "USAGE_GUIDE.md", "QUEUE.md", "BOARD.md", "AGENTS.md", "README.md", "REVIEW.md"):
                cand = full_path / fname
                if cand.is_file():
                    quick_docs.append(
                        {
                            "name": fname,
                            "path": str(cand),
                            "uri": cand.resolve().as_uri(),
                        }
                    )

        # Combine local live existence + cross-machine snapshot presence
        present_on = sorted(
            set(
                ([machine_id] if (exists and machine_configured) else [])
                + snap_presence.get(str(p["id"]).lower(), [])
            )
        )
        snap_bindings = (
            _collect_snapshot_bindings_for_project(rel_ws, binding_snaps, wl)
            if rel_ws
            else []
        )

        stats["total"] += 1
        if f"domain_{domain}" in stats:
            stats[f"domain_{domain}"] += 1
        if exists:
            stats["exists_on_disk"] += 1
        if planned:
            stats["planned_count"] += 1
        if is_git:
            stats["git_count"] += 1

        enriched.append(
            {
                "id": str(p["id"]),
                "name": str(p["name"]),
                "path": rel_ws or str(full_path),
                "full_path": str(full_path),
                "uri": full_path.resolve().as_uri() if exists else "",
                "domain": domain,
                "zone": zone,
                "sync": sync_mode,
                "planned": planned,
                "exists": exists,
                "is_git": is_git,
                "has_own_git": has_own_git,
                "ai_files_detected": ai_files_detected,
                "aliases": list(p.get("aliases") or []),
                "notes": str(p.get("notes") or ""),
                "goto_cmd": f"goto {p['id']}",
                "quick_docs": quick_docs,
                "present_on": present_on,
                "snapshot_bindings": snap_bindings,
            }
        )

    domains = build_domains_payload(raw_reg.get("domains") or {}, raw_projects, hub_root)
    dom_by_key = {d["key"]: d for d in domains}
    hub_dash = dom_by_key.get("hub", {}).get("dashboard_path") or str(hub_root / "HUB.md")

    key_docs_spec = [
        ("HUB.md（Hub · 总驾驶舱）", hub_root / "HUB.md"),
        ("USAGE_GUIDE.md（完整上手、自定义分区与排障指南）", hub_root / "USAGE_GUIDE.md"),
        ("AGENTS.md（本仓治理与脱敏边界）", hub_root / "AGENTS.md"),
        ("queue/QUEUE.md（施工域队列）", hub_root / "queue" / "QUEUE.md"),
        ("active/BOARD.md（在用域台账）", hub_root / "active" / "BOARD.md"),
        ("infra/README.md（基建域入口）", hub_root / "infra" / "README.md"),
        (f"registry/projects.yaml（{stats['total']} 项活跃项目登记表）", registry_path),
        ("registry/placement.json（分区落位与护栏）", placement_path),
        ("infra/specs/workspace_layout.md（工作区骨架与 .aiignore）", hub_root / "infra" / "specs" / "workspace_layout.md"),
        ("infra/specs/dev_and_software.md（环境与 6 类软件落位）", hub_root / "infra" / "specs" / "dev_and_software.md"),
        ("infra/specs/git_and_agents.md（Git / SourceGit / Orca 协同）", hub_root / "infra" / "specs" / "git_and_agents.md"),
        ("infra/git_guard/README.md（全局防泄露与防误推模板）", hub_root / "infra" / "git_guard" / "README.md"),
        ("infra/REVIEW.md（低频架构防偏复盘档案）", hub_root / "infra" / "REVIEW.md"),
        ("SKILL.md（/workspace-navigator 技能正文）", PLUGIN_ROOT / "skills" / "workspace-navigator" / "SKILL.md"),
    ]
    key_docs = [
        {
            "title": title,
            "path": str(doc_path),
            "exists": doc_path.is_file(),
            "uri": doc_path.resolve().as_uri() if doc_path.is_file() else "",
        }
        for title, doc_path in key_docs_spec
    ]

    binding_meta = [
        {
            "machine_id": mid,
            "present_count": len(snap.get("present_projects") or []),
            "sources": {
                k: {"status": v.get("status", "?"), "count": len(v.get("paths") or [])}
                for k, v in sorted((snap.get("sources") or {}).items())
            },
        }
        for mid, snap in sorted(binding_snaps.items())
    ]

    return {
        "machine": machine_id,
        "machine_configured": machine_configured,
        "workspace_root": str(workspace_root),
        "hub_root": str(hub_root),
        "registry_path": str(registry_path),
        "registry_updated_at": str(raw_reg.get("updated_at") or ""),
        "stats": stats,
        "cockpit": parse_cockpit(Path(hub_dash)),
        "domains": domains,
        "top_alerts": placement.get("top_alerts") or [],
        "zones": placement.get("zones") or [],
        "boundaries": placement.get("physical_boundaries") or [],
        "scenarios": placement.get("scenarios") or [],
        "guardrails": placement.get("guardrails") or [],
        "projects": enriched,
        "binding_snapshots_meta": binding_meta,
        "stats_snapshots": stats_snaps,
        "key_docs": key_docs,
    }


def run_health_check(strict_dirty: bool = False, update_snapshots: bool = False) -> dict[str, Any]:
    local_cfg = _load_local_config()
    workspace_root = resolve_workspace_root(local_cfg)
    hub_root = resolve_hub_root(workspace_root, local_cfg)
    script_path = hub_root / "ops" / "check_workspace.py"
    if not script_path.is_file():
        raise FileNotFoundError(f"未找到体检脚本：{script_path}")

    cmd = [sys.executable, "-B", str(script_path), "--json"]
    if strict_dirty:
        cmd.append("--strict-dirty")
    if update_snapshots:
        cmd.append("--update-snapshots")
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=45,
        check=False,
    )
    stdout = proc.stdout.strip()
    if not stdout:
        raise RuntimeError(f"体检脚本无输出（rc={proc.returncode}）：{proc.stderr.strip()}")
    data = json.loads(stdout)
    data["exit_code"] = proc.returncode
    data["strict_dirty"] = strict_dirty
    data["passed"] = proc.returncode == 0 and len(data.get("errors", [])) == 0
    return data


def run_who_uses(target: str, force_refresh: bool = False) -> dict[str, Any]:
    key = target.strip().lower()
    if not key:
        raise ValueError("请提供项目 ID、别名或目录路径")
    now = time.monotonic()
    if not force_refresh and key in _WHO_USES_CACHE:
        ts, cached = _WHO_USES_CACHE[key]
        if now - ts <= _WHO_USES_TTL_SECONDS:
            out = dict(cached)
            out["cached"] = True
            return out

    local_cfg = _load_local_config()
    workspace_root = resolve_workspace_root(local_cfg)
    hub_root = resolve_hub_root(workspace_root, local_cfg)
    wl = _load_workspace_lib(hub_root)
    reg_data = wl.load_projects_yaml(hub_root / "registry" / "projects.yaml")
    machine_id, _ = wl.resolve_machine_id("auto", local_cfg=local_cfg)

    report = wl.query_who_uses(
        target=target,
        workspace_root=workspace_root,
        hub_root=hub_root,
        projects=reg_data.get("projects", []),
        machine_id=machine_id,
        local_cfg=local_cfg,
        include_live_git_status=True,
        include_orca=True,
    )
    _WHO_USES_CACHE[key] = (now, report)
    out = dict(report)
    out["cached"] = False
    return out


def run_dir_stats(update_snapshot: bool = False) -> dict[str, Any]:
    local_cfg = _load_local_config()
    workspace_root = resolve_workspace_root(local_cfg)
    hub_root = resolve_hub_root(workspace_root, local_cfg)
    script_path = hub_root / "ops" / "check_workspace.py"
    if not script_path.is_file():
        raise FileNotFoundError(f"未找到统计脚本：{script_path}")

    cmd = [sys.executable, "-B", str(script_path), "--stats", "--json"]
    if update_snapshot:
        cmd.append("--update-snapshots")
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    stdout = proc.stdout.strip()
    if proc.returncode != 0 or not stdout:
        raise RuntimeError(f"目录统计失败（rc={proc.returncode}）：{proc.stderr.strip() or stdout}")
    local_stats = json.loads(stdout)

    wl = _load_workspace_lib(hub_root)
    all_snaps = wl.load_all_snapshots(hub_root, "stats")
    # Also include fresh live result under current machine_id for immediate display
    mid = str(local_stats.get("machine_id") or "local")
    all_snaps[mid] = local_stats
    return {
        "ok": True,
        "local_stats": local_stats,
        "stats_snapshots": all_snaps,
        "snapshot_updated": local_stats.get("snapshot_updated"),
    }


def _is_under_allowed_roots(
    target: Path,
    workspace_root: Path,
    local_cfg: dict[str, Any] | None = None,
    hub_root: Path | None = None,
) -> bool:
    resolved = target.resolve(strict=False)
    cfg = local_cfg if local_cfg is not None else _load_local_config()
    runtime_hub = (
        hub_root if hub_root is not None else resolve_hub_root(workspace_root, cfg)
    ).resolve(strict=False)
    allowed: list[Path] = [
        workspace_root.resolve(strict=False),
        runtime_hub,
        PLUGIN_ROOT.resolve(strict=False),
    ]
    hub_str = str(cfg.get("hub_root") or "").strip()
    if hub_str:
        allowed.append(Path(hub_str).resolve(strict=False))
    for raw_extra in cfg.get("extra_roots") or []:
        if isinstance(raw_extra, str) and raw_extra.strip():
            extra_p = Path(raw_extra.strip())
            if extra_p.exists():
                allowed.append(extra_p.resolve(strict=False))
    for root in allowed:
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def open_directory_in_explorer(raw_path: str) -> dict[str, Any]:
    local_cfg = _load_local_config()
    workspace_root = resolve_workspace_root(local_cfg)
    hub_root = resolve_hub_root(workspace_root, local_cfg)
    target = Path(raw_path)
    if not target.is_absolute():
        cand_ws = workspace_root / target
        cand_hub = hub_root / target
        target = cand_ws if cand_ws.exists() else (cand_hub if cand_hub.exists() else cand_ws)
    if not target.exists():
        raise FileNotFoundError(f"目标路径在本机不存在：{target}")
    if target.is_file():
        target = target.parent
    if not target.is_dir():
        raise ValueError(f"仅支持打开目录：{target}")
    if not _is_under_allowed_roots(target, workspace_root, local_cfg, hub_root=hub_root):
        raise PermissionError(
            f"安全限制：仅允许打开工作区、workspace_hub 及 ~/.config/workspace-hub/local.json 中登记的 extra_roots（{target}）"
        )

    if sys.platform == "win32":
        subprocess.Popen(["explorer.exe", str(target.resolve())])
    else:
        raise RuntimeError("当前系统非 Windows，无法调用 explorer.exe")
    return {"ok": True, "opened": str(target.resolve())}


def read_doc_preview(raw_path: str, max_chars: int = 24000) -> dict[str, Any]:
    local_cfg = _load_local_config()
    workspace_root = resolve_workspace_root(local_cfg)
    hub_root = resolve_hub_root(workspace_root, local_cfg)
    target = Path(raw_path)
    if not target.is_absolute():
        cand_ws = workspace_root / target
        cand_hub = hub_root / target
        target = cand_ws if cand_ws.is_file() else (cand_hub if cand_hub.is_file() else cand_ws)
    if not target.is_file():
        raise FileNotFoundError(f"文档不存在：{target}")
    if not _is_under_allowed_roots(target, workspace_root, local_cfg, hub_root=hub_root):
        raise PermissionError(f"安全限制：禁止预览允许根目录之外的文件（{target}）")
    if target.suffix.lower() not in {".md", ".yaml", ".yml", ".json", ".txt", ".ps1", ".py"}:
        raise ValueError(f"不支持预览该类型文件：{target.suffix}")

    raw_text = target.read_text(encoding="utf-8", errors="replace")
    truncated = len(raw_text) > max_chars
    content = raw_text[:max_chars] if truncated else raw_text
    return {
        "ok": True,
        "name": target.name,
        "path": str(target.resolve()),
        "uri": target.resolve().as_uri(),
        "truncated": truncated,
        "total_chars": len(raw_text),
        "content": content,
    }


def build_tool_definitions() -> list[dict[str, Any]]:
    """Every tool declares visibility=['app'] so daily conversations have 0 tool/context intrusion."""
    app_only_meta = {"ui": {"visibility": ["app"]}}
    panel_meta = {
        "ui": {
            "resourceUri": APP_URI,
            "visibility": ["app"],
        },
        "com.google.antigravity/ui": {
            "entrypoints": [
                {"type": "global", "title": "工作区导航"},
                {"type": "aux_pane", "title": "工作区导航"},
            ]
        },
    }
    return [
        {
            "name": "open_workspace_navigator",
            "title": "工作区导航",
            "description": "打开工作区导航面板（四域总控、项目检索、落位路径生成、跨机 --who-uses 反查、空间占用与体检）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "tab": {
                        "type": "string",
                        "description": "可选初始页签：projects | placement | lookup | health",
                    }
                },
                "additionalProperties": False,
            },
            "_meta": panel_meta,
        },
        {
            "name": "nav_get_overview",
            "title": "刷新工作区导航数据",
            "description": "动态读取 registry/projects.yaml、registry/placement.json、HUB.md 与跨机快照。",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            "_meta": app_only_meta,
        },
        {
            "name": "nav_run_health_check",
            "title": "运行工作区 6 项体检",
            "description": "调用 ops/check_workspace.py --json 返回纯只读健康体检结果（可选显式更新绑定快照）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "strict_dirty": {"type": "boolean"},
                    "update_snapshots": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
            "_meta": app_only_meta,
        },
        {
            "name": "nav_who_uses",
            "title": "跨机多工具绑定反查",
            "description": "对任意项目 ID、别名或路径执行递归 --who-uses 反查（本机 4+1 工具与跨机快照）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "target": {"type": "string"},
                    "force_refresh": {"type": "boolean"},
                },
                "required": ["target"],
                "additionalProperties": False,
            },
            "_meta": app_only_meta,
        },
        {
            "name": "nav_run_dir_stats",
            "title": "统计工作区目录空间占用",
            "description": "按需汇总各分区与已登记项目文件数及体积（可选显式写入本机 .stats.json 快照）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "update_snapshot": {"type": "boolean"},
                },
                "additionalProperties": False,
            },
            "_meta": app_only_meta,
        },
        {
            "name": "nav_open_in_explorer",
            "title": "在资源管理器中打开目录",
            "description": "使用 Windows 资源管理器打开工作区或 extra_roots 内的目标目录。",
            "inputSchema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
                "additionalProperties": False,
            },
            "_meta": app_only_meta,
        },
        {
            "name": "nav_read_doc_preview",
            "title": "预览工作区文档",
            "description": "只读预览工作区内的 Markdown / YAML / JSON / 脚本说明文档。",
            "inputSchema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
                "additionalProperties": False,
            },
            "_meta": app_only_meta,
        },
    ]


def build_resource_definitions() -> list[dict[str, Any]]:
    return [
        {
            "uri": APP_URI,
            "name": "工作区导航控制台",
            "description": "多端通用工作区导航、落位向导、跨机绑定反查与空间占用单文件面板",
            "mimeType": APP_MIME,
            "_meta": {"ui": {"prefersBorder": False}},
        }
    ]


class WorkspaceNavigatorMCPServer:
    """Minimal spec-compliant MCP stdio JSON-RPC 2.0 server with MCP Apps ui:// support."""

    def _ok(self, req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def _err(self, req_id: Any, code: int, message: str, data: Any = None) -> dict[str, Any]:
        err: dict[str, Any] = {"code": code, "message": message}
        if data is not None:
            err["data"] = data
        return {"jsonrpc": "2.0", "id": req_id, "error": err}

    def _tool_result(
        self, text: str, structured: dict[str, Any], is_error: bool = False
    ) -> dict[str, Any]:
        return {
            "content": [{"type": "text", "text": text}],
            "structuredContent": structured,
            "isError": is_error,
        }

    def handle_tool_call(self, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
        args = arguments or {}
        try:
            if name in ("open_workspace_navigator", "nav_get_overview"):
                payload = build_overview_payload()
                if args.get("tab"):
                    payload["initial_tab"] = str(args["tab"])
                st = payload["stats"]
                summary = (
                    f"工作区导航（{payload['machine']}）：共登记 {st['total']} 项，"
                    f"本机在位 {st['exists_on_disk']} 项，Git 仓 {st['git_count']} 个，"
                    f"跨机绑定快照 {st['binding_machines']} 台。"
                )
                return self._tool_result(summary, payload)

            if name == "nav_run_health_check":
                res = run_health_check(
                    strict_dirty=bool(args.get("strict_dirty", False)),
                    update_snapshots=bool(args.get("update_snapshots", False)),
                )
                status_text = "PASS" if res["passed"] else "FAIL"
                summary = (
                    f"工作区体检 {status_text}："
                    f"{len(res.get('errors', []))} errors / {len(res.get('warnings', []))} warnings"
                )
                return self._tool_result(summary, res)

            if name == "nav_who_uses":
                res = run_who_uses(
                    str(args.get("target") or ""),
                    force_refresh=bool(args.get("force_refresh", False)),
                )
                verdict = "SAFE" if res.get("safe_to_delete_or_rename") else "PROTECTED"
                summary = (
                    f"反查 {res['target']['query']} -> {verdict} "
                    f"(本机 {len(res['local_hits'])} 命中 / 跨机 {len(res['remote_hits'])} 命中)"
                )
                return self._tool_result(summary, res)

            if name == "nav_run_dir_stats":
                res = run_dir_stats(update_snapshot=bool(args.get("update_snapshot", False)))
                ls = res["local_stats"]
                summary = f"空间统计完成（{ls['machine_id']}）：{ls['total_files']} 文件"
                return self._tool_result(summary, res)

            if name == "nav_open_in_explorer":
                res = open_directory_in_explorer(str(args.get("path") or ""))
                return self._tool_result(f"已在资源管理器打开：{res['opened']}", res)

            if name == "nav_read_doc_preview":
                res = read_doc_preview(str(args.get("path") or ""))
                return self._tool_result(f"已加载文档预览：{res['name']}", res)

            return self._tool_result(
                f"未知工具：{name}", {"error": f"Unknown tool: {name}"}, is_error=True
            )

        except Exception as exc:
            return self._tool_result(f"执行失败：{exc}", {"ok": False, "error": str(exc)}, is_error=True)

    def handle_message(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        if req_id is None:
            return None

        if method == "initialize":
            client_proto = str(params.get("protocolVersion") or "2025-06-18")
            return self._ok(
                req_id,
                {
                    "protocolVersion": client_proto,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                    },
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                },
            )

        if method == "ping":
            return self._ok(req_id, {})

        if method == "tools/list":
            return self._ok(req_id, {"tools": build_tool_definitions()})

        if method == "tools/call":
            return self._ok(
                req_id,
                self.handle_tool_call(str(params.get("name") or ""), params.get("arguments")),
            )

        if method == "resources/list":
            return self._ok(req_id, {"resources": build_resource_definitions()})

        if method == "resources/templates/list":
            return self._ok(req_id, {"resourceTemplates": []})

        if method == "resources/read":
            uri = str(params.get("uri") or "")
            if uri != APP_URI:
                return self._err(req_id, -32602, f"Unknown resource URI: {uri}")
            try:
                html_text = load_panel_html()
            except Exception as exc:
                return self._err(req_id, -32603, str(exc))
            return self._ok(
                req_id,
                {
                    "contents": [
                        {
                            "uri": APP_URI,
                            "mimeType": APP_MIME,
                            "text": html_text,
                            "_meta": {"ui": {"prefersBorder": False}},
                        }
                    ]
                },
            )

        return self._err(req_id, -32601, f"Method not found: {method}")

    def run_stdio(self) -> int:
        stdin_buf = sys.stdin.buffer
        stdout_buf = sys.stdout.buffer
        while True:
            raw_line = stdin_buf.readline()
            if not raw_line:
                break
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = self._err(None, -32700, f"Parse error: {exc}")
                stdout_buf.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
                stdout_buf.flush()
                continue

            try:
                resp = self.handle_message(msg)
            except Exception as exc:
                traceback.print_exc(file=sys.stderr)
                resp = (
                    self._err(msg.get("id"), -32603, f"Internal error: {exc}")
                    if msg.get("id") is not None
                    else None
                )

            if resp is not None:
                stdout_buf.write((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))
                stdout_buf.flush()
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Workspace Navigator MCP App stdio server (v3)")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Run non-interactive protocol, panel HTML & payload smoke test",
    )
    args = parser.parse_args(argv)

    server = WorkspaceNavigatorMCPServer()
    if args.smoke_test:
        tools = build_tool_definitions()
        non_app = [
            t["name"]
            for t in tools
            if t.get("_meta", {}).get("ui", {}).get("visibility") != ["app"]
        ]
        if non_app:
            raise SystemExit(f"FAIL: tools missing app-only visibility: {non_app}")
        html_text = load_panel_html()
        overview = build_overview_payload()
        print(
            json.dumps(
                {
                    "ok": True,
                    "version": SERVER_VERSION,
                    "tools": [t["name"] for t in tools],
                    "all_app_only": True,
                    "panel_html_bytes": len(html_text.encode("utf-8")),
                    "machine": overview["machine"],
                    "machine_configured": overview["machine_configured"],
                    "projects": overview["stats"]["total"],
                    "scenarios": len(overview["scenarios"]),
                    "top_alerts": len(overview["top_alerts"]),
                    "cockpit_exists": overview["cockpit"]["exists"],
                    "domains": {d["key"]: [d["count"], d["dashboard_exists"], d["action"]] for d in overview["domains"]},
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    return server.run_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
