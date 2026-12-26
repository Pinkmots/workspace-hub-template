#!/usr/bin/env python3
"""Fully isolated end-to-end 11-assertion sandbox self-test for workspace_hub (v3.4).

Pure Python 3 stdlib (run with `py -3 -B ops/selftest_sandbox.py`).
Guarantees zero host pollution:
- Locates host `gitleaks` BEFORE overriding env vars and prepends its directory to full-mode sandbox PATH
  (and strips `gitleaks` from PATH in light-default Assertion 11).
- Isolates HOME, USERPROFILE, APPDATA, LOCALAPPDATA, XDG_CONFIG_HOME, GIT_CONFIG_GLOBAL
  strictly inside `<TEMP>/ws_hub_v32_sandbox/fake_home*`.
- Always passes `-SkipProfile -NonInteractive` to `ops/deploy.ps1`.
- Cleans up `<TEMP>/ws_hub_v32_sandbox` in a `finally` block (unless `--keep-sandbox` is passed).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

REPO_HUB_ROOT = Path(__file__).resolve().parent.parent


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _find_host_gitleaks_dir() -> str | None:
    found = shutil.which("gitleaks")
    if found:
        return str(Path(found).resolve().parent)
    real_up = os.environ.get("USERPROFILE") or str(Path.home())
    cand = Path(real_up) / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links" / "gitleaks.exe"
    if cand.is_file():
        return str(cand.resolve().parent)
    return None


def _force_remove_readonly(func: Any, path: str, _exc: Any) -> None:
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def _rmtree(path: Path) -> None:
    if not path.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_force_remove_readonly)
    else:
        shutil.rmtree(path, onerror=_force_remove_readonly)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _write_json(path: Path, data: Any) -> None:
    _write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _run(
    cmd: list[str],
    env: dict[str, str],
    cwd: Path | None = None,
    timeout: float = 60.0,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _git(args: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return _run(["git", "-c", "core.quotepath=false", *args], env=env, cwd=cwd)


def _init_repo(repo_dir: Path, env: dict[str, str], remote_url: str | None = None) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    r = _git(["init", "-b", "main"], repo_dir, env)
    if r.returncode != 0:
        raise RuntimeError(f"git init failed in {repo_dir}: {r.stderr}")
    _write_text(repo_dir / "README.md", f"# {repo_dir.name}\n")
    r2 = _git(["add", "."], repo_dir, env)
    if r2.returncode != 0:
        raise RuntimeError(f"git add failed in {repo_dir}: {r2.stderr}")
    r3 = _git(["commit", "--no-verify", "-m", "init"], repo_dir, env)
    if r3.returncode != 0:
        raise RuntimeError(f"git commit failed in {repo_dir}: {r3.stderr}")
    if remote_url:
        r4 = _git(["remote", "add", "origin", remote_url], repo_dir, env)
        if r4.returncode != 0:
            raise RuntimeError(f"git remote add failed in {repo_dir}: {r4.stderr}")


def _copy_hub_skeleton(dst_hub: Path) -> None:
    dst_hub.mkdir(parents=True, exist_ok=True)
    # Copy ops/
    shutil.copytree(
        REPO_HUB_ROOT / "ops",
        dst_hub / "ops",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    # Copy infra/git_guard/
    shutil.copytree(REPO_HUB_ROOT / "infra" / "git_guard", dst_hub / "infra" / "git_guard")
    # Copy plugins/workspace-navigator/ (without node_modules or __pycache__)
    shutil.copytree(
        REPO_HUB_ROOT / "plugins" / "workspace-navigator",
        dst_hub / "plugins" / "workspace-navigator",
        ignore=shutil.ignore_patterns("node_modules", "__pycache__", "*.pyc"),
    )
    # Minimal required domain docs
    _write_text(
        dst_hub / "HUB.md",
        "# Sandbox Hub\n\n> **最后更新**：2026-12-24\n\n- **Now**：sandbox test\n- **Next**：none\n- **Parked**：none\n",
    )
    _write_text(dst_hub / "AGENTS.md", "# Sandbox Agents\n")
    _write_text(dst_hub / "USAGE_GUIDE.md", "# Sandbox Usage Guide\n")
    _write_text(dst_hub / "queue" / "QUEUE.md", "# Sandbox Queue\n")
    _write_text(dst_hub / "active" / "BOARD.md", "# Sandbox Board\n")
    _write_text(dst_hub / "infra" / "README.md", "# Sandbox Infra\n")

    # Custom 3-zone placement.json (v2)
    placement_v2 = {
        "schema_version": 2,
        "updated_at": "2026-12-24",
        "zones": [
            {
                "key": "company",
                "dir": "Company",
                "label": "工作敏感区",
                "purpose": "Company repos",
                "avoid": "Public leaks",
                "register_projects": True,
                "sensitive": True,
                "skip_git_scan": False,
                "public_sanitize": False,
            },
            {
                "key": "code",
                "dir": "Code",
                "label": "代码开发区",
                "purpose": "Code repos",
                "avoid": "Secrets",
                "register_projects": True,
                "sensitive": False,
                "skip_git_scan": False,
                "public_sanitize": True,
            },
            {
                "key": "cold",
                "dir": "Cold",
                "label": "冷存归档区",
                "purpose": "Cold archive",
                "avoid": "Active edits",
                "register_projects": False,
                "sensitive": False,
                "skip_git_scan": True,
                "public_sanitize": False,
            },
        ],
        "top_alerts": [
            {"id": "a1", "severity": "critical", "text": "Sandbox alert 1"},
        ],
        "physical_boundaries": [],
        "scenarios": [
            {
                "id": "comp_proj",
                "index": 1,
                "category": "Company",
                "title": "New Company Project",
                "path_template": "{zone:company}/{group}/{project}",
                "placeholders": [
                    {"key": "group", "label": "Group", "default": "team_a", "hint": "group"},
                    {"key": "project", "label": "Project", "default": "proj_x", "hint": "project"},
                ],
                "open_level": "Open single project dir",
                "guardrails": ["Do not push unregistered repos"],
            },
            {
                "id": "code_proj",
                "index": 2,
                "category": "Code",
                "title": "New Code Project",
                "path_template": "{zone:code}/{project}",
                "placeholders": [
                    {"key": "project", "label": "Project", "default": "app_x", "hint": "project"},
                ],
                "open_level": "Open single project dir",
                "guardrails": ["No secrets"],
            },
        ],
        "guardrails": [
            {
                "id": "git_remote_and_sync",
                "severity": "high",
                "title": "Remote guard",
                "summary": "Fail-closed remote guard",
                "rule": "Only exact projects.yaml sync: github may push externally.",
            }
        ],
        "ignored_legacy_repos": [],
    }
    _write_json(dst_hub / "registry" / "placement.json", placement_v2)

    # projects.yaml intentionally keeps legacy default declared path for workspace_hub & workspace_navigator
    projects_yaml = """schema_version: 3
updated_at: "2026-12-24"
workspace_root_env: WORKSPACE_ROOT

domains:
  hub: {dashboard: HUB.md, label: "Hub"}
  queue: {dashboard: queue/QUEUE.md, label: "Queue"}
  active: {dashboard: active/BOARD.md, label: "Active"}
  infra: {dashboard: infra/README.md, label: "Infra"}

projects:
  - id: workspace_hub
    name: Sandbox Hub
    path: 40_Env/workspace_ops/workspace_hub
    domain: hub
    sync: github
    aliases: [hub]
    notes: "Hub repo with default declared path"

  - id: workspace_navigator
    name: Sandbox Navigator
    path: 40_Env/workspace_ops/workspace_hub/plugins/workspace-navigator
    domain: hub
    sync: github
    aliases: [nav]
    notes: "Navigator sub-item inside hub"

  - id: reg_local
    name: Company Local Repo
    path: Company/team_a/reg_local
    domain: active
    sync: local_git
    aliases: [rloc]
    notes: "Local-only company repo"

  - id: reg_pub
    name: Company Public Allowed Repo
    path: Company/team_a/reg_pub
    domain: active
    sync: github
    aliases: [rpub]
    notes: "Explicit sync github repo under sensitive zone"

  - id: my_app
    name: Personal Code App
    path: Code/my_app
    domain: queue
    sync: local_git
    aliases: [myapp]
    notes: "Code zone repo"
"""
    _write_text(dst_hub / "registry" / "projects.yaml", projects_yaml)


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _build_base_env(fake_home: Path, gitleaks_dir: str | None) -> dict[str, str]:
    env = dict(os.environ)
    for k in (
        "WORKSPACE_ROOT",
        "WORKSPACE_HUB_ROOT",
        "WORKSPACE_MACHINE",
        "GUARD_SIMULATE_20_DEV",
        "SKIP_PRE_PUSH_GUARD",
        "SKIP_GITLEAKS",
        "WORKSPACE_NAV_PANEL_HTML",
    ):
        env.pop(k, None)

    appdata = fake_home / "AppData" / "Roaming"
    localappdata = fake_home / "AppData" / "Local"
    xdg_cfg = fake_home / ".config"
    gitconfig = fake_home / ".gitconfig"
    for d in (fake_home, appdata, localappdata, xdg_cfg):
        d.mkdir(parents=True, exist_ok=True)
    _write_text(gitconfig, "[user]\n\tname = Sandbox Tester\n\temail = sandbox@example.invalid\n")

    env["HOME"] = str(fake_home)
    env["USERPROFILE"] = str(fake_home)
    env["APPDATA"] = str(appdata)
    env["LOCALAPPDATA"] = str(localappdata)
    env["XDG_CONFIG_HOME"] = str(xdg_cfg)
    env["GIT_CONFIG_GLOBAL"] = str(gitconfig)
    env["PYTHONUTF8"] = "1"
    if gitleaks_dir:
        env["PATH"] = gitleaks_dir + os.pathsep + env.get("PATH", "")
    return env


def run_all_assertions(keep_sandbox: bool = False) -> int:
    _configure_stdio()
    gitleaks_dir = _find_host_gitleaks_dir()
    if not gitleaks_dir:
        sys.stderr.write("[ERROR] gitleaks not found on host; cannot run sandbox selftest.\n")
        return 1

    sandbox_root = Path(tempfile.gettempdir()).resolve() / "ws_hub_v32_sandbox"
    _rmtree(sandbox_root)
    sandbox_root.mkdir(parents=True, exist_ok=True)

    passed = 0
    total = 11

    def _pass(idx: int, label: str) -> None:
        nonlocal passed
        passed += 1
        print(f"[PASS {idx:>2}/{total}] {label}")

    try:
        fake_home = sandbox_root / "fake_home"
        base_env = _build_base_env(fake_home, gitleaks_dir)

        custom_ws = sandbox_root / "custom_ws"
        my_hub = custom_ws / "Tools" / "my_hub"
        external_hub = sandbox_root / "external_hub"
        nogit_zip_hub = sandbox_root / "nogit_zip_hub"
        linked_wt_hub = sandbox_root / "linked_wt_hub"
        ext_short_zone_repo = sandbox_root / "other" / "Code" / "tmp_repo"

        # Build 3-zone workspace repos (unreg_secret added in Assertion 3)
        reg_local = custom_ws / "Company" / "team_a" / "reg_local"
        reg_pub = custom_ws / "Company" / "team_a" / "reg_pub"
        my_app = custom_ws / "Code" / "my_app"
        cold_old_repo = custom_ws / "Cold" / "old_repo"

        _init_repo(reg_local, base_env)
        _init_repo(reg_pub, base_env, remote_url="https://github.com/example/reg_pub.git")
        _init_repo(my_app, base_env)
        _init_repo(cold_old_repo, base_env)
        _init_repo(ext_short_zone_repo, base_env)

        # Build my_hub, external_hub, nogit_zip_hub, linked_wt_hub
        _copy_hub_skeleton(my_hub)
        _init_repo(my_hub, base_env, remote_url="https://github.com/example/my_hub.git")

        _copy_hub_skeleton(external_hub)
        _init_repo(external_hub, base_env, remote_url="https://github.com/example/external_hub.git")

        _copy_hub_skeleton(nogit_zip_hub)

        wt_res = _git(["worktree", "add", "-b", "wt-test", str(linked_wt_hub)], my_hub, base_env)
        _assert(wt_res.returncode == 0, f"failed to create linked worktree: {wt_res.stderr}")
        _assert((linked_wt_hub / ".git").is_file(), "linked_wt_hub/.git must be a file")

        # ------------------------------------------------------------------
        # Assertion 1: deploy.ps1 isolation, worktree & hub_root hijack guard,
        #              -SwitchHubRoot, non-git ZIP ok, external_hub ok
        # ------------------------------------------------------------------
        def _deploy(
            hub_dir: Path,
            switch_hub_root: bool = False,
            machine_id: str | None = "sandbox1",
            enable_git_guard: bool = True,
            enable_plugin: bool = False,
            env_override: dict[str, str] | None = None,
            ws_override: Path | None = None,
        ) -> subprocess.CompletedProcess[str]:
            cmd = [
                "pwsh",
                "-NoProfile",
                "-File",
                str(hub_dir / "ops" / "deploy.ps1"),
                "-WorkspaceRoot",
                str(ws_override or custom_ws),
                "-SkipProfile",
                "-NonInteractive",
            ]
            if machine_id is not None:
                cmd.extend(["-MachineId", machine_id])
            if enable_git_guard:
                cmd.append("-EnableGitGuard")
            if enable_plugin:
                cmd.append("-EnablePlugin")
            if switch_hub_root:
                cmd.append("-SwitchHubRoot")
            return _run(cmd, env=(env_override or base_env), cwd=hub_dir)

        r_dep = _deploy(my_hub)
        _assert(r_dep.returncode == 0, f"A1 deploy my_hub failed: {r_dep.stdout}\n{r_dep.stderr}")

        local_json_path = fake_home / ".config" / "workspace-hub" / "local.json"
        _assert(local_json_path.is_file(), "A1 local.json not created in fake_home")
        lcfg = json.loads(local_json_path.read_text(encoding="utf-8-sig"))
        _assert(lcfg.get("machine_id") == "sandbox1", f"A1 wrong machine_id: {lcfg}")
        _assert(
            Path(lcfg["workspace_root"]).resolve() == custom_ws.resolve(),
            f"A1 wrong workspace_root: {lcfg}",
        )
        _assert(Path(lcfg["hub_root"]).resolve() == my_hub.resolve(), f"A1 wrong hub_root: {lcfg}")
        _assert(
            not lcfg.get("sourcegit_pref_path"),
            f"A1 host SourceGit leaked into sandbox local.json: {lcfg.get('sourcegit_pref_path')}",
        )
        for rel in (
            "ignore",
            "hooks/pre-commit",
            "hooks/pre_commit_secret_guard.py",
            "hooks/pre-push",
            "hooks/pre_push_guard.py",
        ):
            _assert((fake_home / ".config" / "git" / rel).is_file(), f"A1 missing installed guard {rel}")

        # Idempotent re-deploy on same hub_root (ignoring case & trailing slash) must pass without -SwitchHubRoot
        lcfg_variant = dict(lcfg)
        lcfg_variant["hub_root"] = str(my_hub).replace("\\", "/").lower() + "/"
        _write_json(local_json_path, lcfg_variant)
        r_idem = _deploy(my_hub)
        _assert(
            r_idem.returncode == 0,
            f"A1 idempotent re-deploy with case/slash variant failed: {r_idem.stdout}\n{r_idem.stderr}",
        )
        lcfg_before_hijack_raw = local_json_path.read_text(encoding="utf-8")

        r_wt = _deploy(linked_wt_hub)
        _assert(
            r_wt.returncode != 0 and "Refusing to run inside linked git worktree" in (r_wt.stdout + r_wt.stderr),
            f"A1 linked worktree was not blocked: rc={r_wt.returncode} out={r_wt.stdout} err={r_wt.stderr}",
        )

        # Anti-hijack hard lock: deploying from another existing directory without -SwitchHubRoot MUST fail
        # and leave sandbox local.json completely untouched (hub_root stays my_hub).
        r_hijack = _deploy(external_hub, machine_id="hijacked_id")
        _assert(
            r_hijack.returncode != 0
            and "Refusing to overwrite existing hub_root" in (r_hijack.stdout + r_hijack.stderr),
            f"A1 hub_root hijack was not blocked: rc={r_hijack.returncode} out={r_hijack.stdout} err={r_hijack.stderr}",
        )
        lcfg_after_hijack_raw = local_json_path.read_text(encoding="utf-8")
        _assert(
            lcfg_after_hijack_raw == lcfg_before_hijack_raw,
            "A1 local.json was mutated during refused hub_root hijack",
        )
        lcfg_after_hijack = json.loads(lcfg_after_hijack_raw)
        _assert(
            Path(lcfg_after_hijack["hub_root"]).resolve() == my_hub.resolve(),
            f"A1 hub_root changed after refused hijack: {lcfg_after_hijack}",
        )

        # Non-git ZIP dir with explicit -SwitchHubRoot must succeed and update hub_root
        r_zip = _deploy(nogit_zip_hub, switch_hub_root=True)
        _assert(
            r_zip.returncode == 0,
            f"A1 non-git ZIP dir was falsely blocked: rc={r_zip.returncode} err={r_zip.stderr}",
        )
        lcfg_zip = json.loads(local_json_path.read_text(encoding="utf-8-sig"))
        _assert(
            Path(lcfg_zip["hub_root"]).resolve() == nogit_zip_hub.resolve(),
            f"A1 nogit_zip_hub hub_root not updated with -SwitchHubRoot: {lcfg_zip}",
        )

        # Explicit -SwitchHubRoot to external_hub must succeed and update hub_root
        r_ext = _deploy(external_hub, switch_hub_root=True)
        _assert(
            r_ext.returncode == 0,
            f"A1 external_hub deploy with -SwitchHubRoot failed: rc={r_ext.returncode} out={r_ext.stdout} err={r_ext.stderr}",
        )
        lcfg_ext = json.loads(local_json_path.read_text(encoding="utf-8-sig"))
        _assert(
            Path(lcfg_ext["hub_root"]).resolve() == external_hub.resolve(),
            f"A1 external_hub hub_root mismatch: {lcfg_ext}",
        )

        # Compatibility boundary: if previous hub_root no longer exists on disk, allow rebind without -SwitchHubRoot
        lcfg_stale = dict(lcfg_ext)
        lcfg_stale["hub_root"] = str(sandbox_root / "deleted_old_hub")
        _write_json(local_json_path, lcfg_stale)
        r_rebind = _deploy(my_hub)
        _assert(
            r_rebind.returncode == 0,
            f"A1 re-deploy after old hub_root removed failed: {r_rebind.stdout}\n{r_rebind.stderr}",
        )
        lcfg_rebind = json.loads(local_json_path.read_text(encoding="utf-8-sig"))
        _assert(
            Path(lcfg_rebind["hub_root"]).resolve() == my_hub.resolve(),
            f"A1 hub_root not rebound after old hub_root removed: {lcfg_rebind}",
        )
        _pass(1, "deploy.ps1 isolation, worktree & hub_root hijack guard, -SwitchHubRoot, non-git ZIP & external hub")

        # ------------------------------------------------------------------
        # Assertion 2: Custom 3-zone check_workspace.py [1/6]-[6/6] 0 ERROR
        # ------------------------------------------------------------------
        r_chk2 = _run(
            ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--json"],
            env=base_env,
            cwd=my_hub,
        )
        _assert(r_chk2.returncode == 0, f"A2 check_workspace failed: {r_chk2.stdout}\n{r_chk2.stderr}")
        d2 = json.loads(r_chk2.stdout)
        _assert(d2["errors"] == [], f"A2 unexpected errors: {d2['errors']}")
        _assert(d2["navigator"]["agy_status"] == "skipped", f"A2 expected agy_status=skipped: {d2['navigator']}")
        _assert(d2["git_guard"]["parity"] == "5/5", f"A2 expected guard parity 5/5: {d2['git_guard']}")
        _pass(2, "Custom 3-zone check_workspace [1/6]-[6/6] 0 ERROR, agy skipped, guard 5/5")

        # ------------------------------------------------------------------
        # Assertion 3: sensitive=true strict check on unregistered Company repo
        # ------------------------------------------------------------------
        unreg_secret = custom_ws / "Company" / "team_a" / "unreg_secret"
        _init_repo(unreg_secret, base_env, remote_url="https://github.com/example/unreg_secret.git")
        (unreg_secret / "sub").mkdir(parents=True, exist_ok=True)
        _write_text(unreg_secret / "sub" / "note.txt", "nested\n")
        _assert(
            _git(["config", "--local", "core.hooksPath", ".githooks"], unreg_secret, base_env).returncode == 0,
            "A3 failed to set local core.hooksPath",
        )

        r_chk3 = _run(
            ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--json"],
            env=base_env,
            cwd=my_hub,
        )
        _assert(r_chk3.returncode == 1, f"A3 expected FAIL rc=1, got {r_chk3.returncode}")
        d3 = json.loads(r_chk3.stdout)
        err_blob3 = "\n".join(d3["errors"])
        _assert(
            any("SECURITY BOUNDARY" in e and "unreg_secret" in e and "network remote" in e for e in d3["errors"]),
            f"A3 missing network remote SECURITY BOUNDARY error: {err_blob3}",
        )
        _assert(
            any("SECURITY BOUNDARY" in e and "unreg_secret" in e and "core.hooksPath" in e for e in d3["errors"]),
            f"A3 missing hooksPath SECURITY BOUNDARY error: {err_blob3}",
        )
        _pass(3, "sensitive=true triggers SECURITY BOUNDARY on unregistered remote & hooksPath")

        # ------------------------------------------------------------------
        # Assertion 4: skip_git_scan=true skips Cold/old_repo without WARN
        # ------------------------------------------------------------------
        all_warn_err = d3["warnings"] + d3["errors"]
        _assert(
            not any("old_repo" in m or "Cold/" in m for m in all_warn_err),
            f"A4 Cold/old_repo should be skipped cleanly, got: {all_warn_err}",
        )
        _pass(4, "skip_git_scan=true skips Cold/old_repo with zero WARN")

        # ------------------------------------------------------------------
        # Assertion 5: pre_push_guard.py sync:github allow, local_git/unreg block, legacy getattr fallback
        # ------------------------------------------------------------------
        installed_pre_push = fake_home / ".config" / "git" / "hooks" / "pre_push_guard.py"

        def _pre_push(cwd_repo: Path, url: str, env_use: dict[str, str]) -> subprocess.CompletedProcess[str]:
            return _run(
                ["py", "-3", "-B", str(installed_pre_push), "origin", url],
                env=env_use,
                cwd=cwd_repo,
            )

        _assert(
            _pre_push(reg_pub, "https://github.com/example/reg_pub.git", base_env).returncode == 0,
            "A5 reg_pub (sync: github) should be allowed",
        )
        _assert(
            _pre_push(reg_local, "https://github.com/example/reg_local.git", base_env).returncode == 1,
            "A5 reg_local (sync: local_git) should be blocked",
        )
        _assert(
            _pre_push(unreg_secret, "https://github.com/example/unreg_secret.git", base_env).returncode == 1,
            "A5 unreg_secret (unregistered) should be blocked",
        )

        # Simulate legacy workspace_lib without resolve_project_path
        legacy_hub = sandbox_root / "legacy_hub"
        shutil.copytree(my_hub, legacy_hub, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        legacy_lib = legacy_hub / "ops" / "workspace_lib.py"
        legacy_src = legacy_lib.read_text(encoding="utf-8")
        legacy_src = legacy_src.replace("def resolve_project_path(", "def _legacy_disabled_resolve_project_path(")
        _write_text(legacy_lib, legacy_src)
        env_legacy = dict(base_env)
        env_legacy["WORKSPACE_HUB_ROOT"] = str(legacy_hub)
        _assert(
            _pre_push(reg_pub, "https://github.com/example/reg_pub.git", env_legacy).returncode == 0,
            "A5 legacy workspace_lib fallback should allow reg_pub",
        )
        _assert(
            _pre_push(reg_local, "https://github.com/example/reg_local.git", env_legacy).returncode == 1,
            "A5 legacy workspace_lib fallback should block reg_local",
        )
        _pass(5, "pre_push_guard allows sync:github, blocks local_git/unreg & supports legacy fallback")

        # ------------------------------------------------------------------
        # Assertion 6: In-workspace custom subpath hub (custom_ws/Tools/my_hub) full loop
        # ------------------------------------------------------------------
        _assert(
            _pre_push(my_hub, "https://github.com/example/my_hub.git", base_env).returncode == 0,
            "A6 my_hub self-push should be allowed",
        )
        _assert(
            not any("Tools/my_hub" in w and "unregistered" in w for w in d3["warnings"]),
            f"A6 my_hub falsely warned as unregistered: {d3['warnings']}",
        )
        hub_rows6 = [r for r in d3["git_repos"] if r["id"] == "workspace_hub"]
        _assert(
            len(hub_rows6) == 1 and hub_rows6[0]["path"] == "Tools/my_hub",
            f"A6 expected workspace_hub repo row path='Tools/my_hub', got {hub_rows6}",
        )

        # Write binding snapshot so panel cross-machine snapshot_bindings is populated
        _run(
            ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--update-snapshots"],
            env=base_env,
            cwd=my_hub,
        )

        r_who6 = _run(
            ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--who-uses", "hub", "--json"],
            env=base_env,
            cwd=my_hub,
        )
        _assert(r_who6.returncode == 0, f"A6 --who-uses hub failed: {r_who6.stderr}")
        who6 = json.loads(r_who6.stdout)
        _assert(
            Path(who6["target"]["abs_path"]).resolve() == my_hub.resolve() and len(who6["local_hits"]) > 0,
            f"A6 --who-uses hub missed my_hub: {who6}",
        )

        r_st6 = _run(
            ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--stats", "--json"],
            env=base_env,
            cwd=my_hub,
        )
        _assert(r_st6.returncode == 0, f"A6 --stats failed: {r_st6.stderr}")
        st6 = json.loads(r_st6.stdout)
        st6_hub = next((p for p in st6["projects"] if p["id"] == "workspace_hub"), None)
        _assert(
            st6_hub is not None and st6_hub["exists"] is True and st6_hub["file_count"] > 0,
            f"A6 --stats missed my_hub: {st6_hub}",
        )

        # Verify nav_mcp_server.py snapshot_bindings count > 0 for custom subpath hub
        r_ov6 = _run(
            [
                "py",
                "-3",
                "-B",
                "-c",
                (
                    "import importlib.util, json; "
                    f"spec=importlib.util.spec_from_file_location('nav', r'{my_hub / 'plugins/workspace-navigator/server/nav_mcp_server.py'}'); "
                    "m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
                    "ov=m.build_overview_payload(); "
                    "p=[x for x in ov['projects'] if x['id']=='workspace_hub'][0]; "
                    "print(json.dumps({'bindings': len(p['snapshot_bindings']), 'path': p['path']}))"
                ),
            ],
            env=base_env,
            cwd=my_hub,
        )
        _assert(r_ov6.returncode == 0, f"A6 overview check failed: {r_ov6.stderr}")
        ov6 = json.loads(r_ov6.stdout)
        _assert(ov6["bindings"] > 0, f"A6 panel snapshot_bindings dropped to 0: {ov6}")
        _pass(6, "Custom in-workspace subpath hub (Tools/my_hub) full loop + panel bindings > 0")

        # ------------------------------------------------------------------
        # Assertion 7: Out-of-workspace external_hub full loop
        # ------------------------------------------------------------------
        _assert(_deploy(external_hub, switch_hub_root=True).returncode == 0, "A7 deploy external_hub failed")

        _assert(
            _pre_push(external_hub, "https://github.com/example/external_hub.git", base_env).returncode == 0,
            "A7 external_hub self-push (sync: github) should be allowed",
        )

        # Flip sync to local_git -> must be blocked -> restore
        ext_reg = external_hub / "registry" / "projects.yaml"
        ext_reg_orig = ext_reg.read_text(encoding="utf-8")
        ext_reg_local = ext_reg_orig.replace(
            "  - id: workspace_hub\n    name: Sandbox Hub\n    path: 40_Env/workspace_ops/workspace_hub\n    domain: hub\n    sync: github",
            "  - id: workspace_hub\n    name: Sandbox Hub\n    path: 40_Env/workspace_ops/workspace_hub\n    domain: hub\n    sync: local_git",
            1,
        )
        _assert(ext_reg_local != ext_reg_orig, "A7 failed to patch external_hub projects.yaml")
        _write_text(ext_reg, ext_reg_local)
        try:
            _assert(
                _pre_push(external_hub, "https://github.com/example/external_hub.git", base_env).returncode == 1,
                "A7 external_hub with sync: local_git MUST be blocked",
            )
        finally:
            _write_text(ext_reg, ext_reg_orig)

        # read_doc_preview("HUB.md") must succeed without PermissionError
        r_prev7 = _run(
            [
                "py",
                "-3",
                "-B",
                "-c",
                (
                    "import importlib.util, json; "
                    f"spec=importlib.util.spec_from_file_location('nav', r'{external_hub / 'plugins/workspace-navigator/server/nav_mcp_server.py'}'); "
                    "m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); "
                    "r1=m.read_doc_preview('HUB.md'); "
                    f"r2=m.read_doc_preview(r'{external_hub / 'HUB.md'}'); "
                    "print(json.dumps({'ok1': r1['ok'], 'ok2': r2['ok'], 'has_title': 'Sandbox Hub' in r1['content']}))"
                ),
            ],
            env=base_env,
            cwd=external_hub,
        )
        _assert(r_prev7.returncode == 0, f"A7 read_doc_preview failed: {r_prev7.stderr}")
        prev7 = json.loads(r_prev7.stdout)
        _assert(prev7["ok1"] and prev7["ok2"] and prev7["has_title"], f"A7 bad preview result: {prev7}")

        # --who-uses hub detects dirty git state on external_hub
        dirty_probe = external_hub / "dirty_probe.txt"
        _write_text(dirty_probe, "dirty\n")
        try:
            r_who7 = _run(
                ["py", "-3", "-B", str(external_hub / "ops" / "check_workspace.py"), "--who-uses", "hub", "--json"],
                env=base_env,
                cwd=external_hub,
            )
            _assert(r_who7.returncode == 0, f"A7 --who-uses hub failed: {r_who7.stderr}")
            who7 = json.loads(r_who7.stdout)
            _assert(
                Path(who7["target"]["abs_path"]).resolve() == external_hub.resolve()
                and who7["target"]["rel_path"] is None
                and any(g["dirty_count"] >= 1 for g in who7["git_details"])
                and who7["safe_to_delete_or_rename"] is False,
                f"A7 --who-uses hub failed to detect external dirty state: {who7}",
            )
        finally:
            if dirty_probe.exists():
                dirty_probe.unlink()

        # --stats detects external_hub exists & zone == "other"
        r_st7 = _run(
            ["py", "-3", "-B", str(external_hub / "ops" / "check_workspace.py"), "--stats", "--json"],
            env=base_env,
            cwd=external_hub,
        )
        _assert(r_st7.returncode == 0, f"A7 --stats failed: {r_st7.stderr}")
        st7 = json.loads(r_st7.stdout)
        st7_hub = next((p for p in st7["projects"] if p["id"] == "workspace_hub"), None)
        _assert(
            st7_hub is not None and st7_hub["exists"] is True and st7_hub["zone"] == "other",
            f"A7 --stats external_hub mismatch: {st7_hub}",
        )

        # present_projects includes workspace_hub without leaking external path in sources.*.paths
        _run(
            ["py", "-3", "-B", str(external_hub / "ops" / "check_workspace.py"), "--update-snapshots"],
            env=base_env,
            cwd=external_hub,
        )
        ext_snap_file = external_hub / "infra" / "machines" / "snapshots" / "sandbox1.bindings.json"
        _assert(ext_snap_file.is_file(), "A7 external_hub bindings snapshot missing")
        ext_snap = json.loads(ext_snap_file.read_text(encoding="utf-8"))
        _assert(
            "workspace_hub" in ext_snap.get("present_projects", [])
            and "workspace_navigator" in ext_snap.get("present_projects", []),
            f"A7 present_projects missing external hub items: {ext_snap.get('present_projects')}",
        )
        for src_obj in ext_snap.get("sources", {}).values():
            for sp in src_obj.get("paths", []):
                _assert("external_hub" not in sp.lower(), f"A7 external path leaked into snapshot: {sp}")

        # goto.ps1 resolves external_hub to zone="other" and prints external_hub path
        r_goto7 = _run(
            [
                "pwsh",
                "-NoProfile",
                "-Command",
                f". '{external_hub / 'ops' / 'goto.ps1'}'; $p = goto -PrintPath hub; $l = (goto -List -Zone other | Out-String); Write-Output \"PRINT=$p\"; Write-Output $l",
            ],
            env=base_env,
            cwd=external_hub,
        )
        _assert(r_goto7.returncode == 0, f"A7 goto.ps1 failed: {r_goto7.stderr}")
        _assert(
            f"PRINT={external_hub.resolve()}" in r_goto7.stdout and "workspace_hub" in r_goto7.stdout,
            f"A7 goto.ps1 external hub mismatch: {r_goto7.stdout}",
        )
        _pass(7, "Out-of-workspace external_hub full loop (push, preview, who-uses, stats, snapshot, goto)")

        # ------------------------------------------------------------------
        # Assertion 8: pre_commit_secret_guard short-zone accuracy, GUARD_SIMULATE_20_DEV,
        #              B1 hub rules + exclude_hub, P0-2 filename/path scan, P0-1 Fail-Closed
        # ------------------------------------------------------------------
        installed_pre_commit = fake_home / ".config" / "git" / "hooks" / "pre_commit_secret_guard.py"
        local_pat_file = fake_home / ".config" / "git" / "local_patterns.json"
        valid_local_patterns = {
            "rules": [
                {"name": "code_rule", "pattern": "SANDBOX_CODE_SECRET_991", "zones": ["Code"]},
                {"name": "dev_rule", "pattern": "SANDBOX_DEV_SECRET_992", "zones": ["dev"]},
                {"name": "company_rule", "pattern": "SANDBOX_CORP_SECRET_993", "zones": ["Company"]},
                {
                    "name": "dev_only_hub_exempt",
                    "pattern": "SANDBOX_DEV_ONLY_994",
                    "zones": ["Code"],
                    "exclude_hub": True,
                },
            ]
        }
        _write_json(local_pat_file, valid_local_patterns)

        def _stage_and_test_precommit_detail(
            repo_dir: Path,
            content: str,
            env_use: dict[str, str],
            filename: str = "_guard_probe.txt",
        ) -> subprocess.CompletedProcess[str]:
            probe = repo_dir / filename
            _write_text(probe, content)
            _assert(_git(["add", filename], repo_dir, env_use).returncode == 0, "stage probe failed")
            try:
                return _run(["py", "-3", "-B", str(installed_pre_commit)], env=env_use, cwd=repo_dir)
            finally:
                _git(["reset", "HEAD", "--", filename], repo_dir, env_use)
                if probe.exists():
                    probe.unlink()

        def _stage_and_test_precommit(repo_dir: Path, content: str, env_use: dict[str, str]) -> int:
            return _stage_and_test_precommit_detail(repo_dir, content + "\n", env_use).returncode

        # 8a: External repo containing `/Code/` in path must NOT be falsely blocked
        _assert(
            _stage_and_test_precommit(ext_short_zone_repo, "SANDBOX_CODE_SECRET_991", base_env) == 0,
            "A8 short zone name /Code/ falsely blocked external repo",
        )
        # 8b: GUARD_SIMULATE_20_DEV=1 matches rule targeting "dev"
        env_sim = dict(base_env)
        env_sim["GUARD_SIMULATE_20_DEV"] = "1"
        _assert(
            _stage_and_test_precommit(ext_short_zone_repo, "SANDBOX_DEV_SECRET_992", env_sim) == 1,
            "A8 GUARD_SIMULATE_20_DEV=1 failed to match 'dev' zone rule",
        )
        # 8c: B1 — external_hub commits Company-only secret -> BLOCKED; exclude_hub rule -> ALLOWED
        _assert(
            _stage_and_test_precommit(external_hub, "SANDBOX_CORP_SECRET_993", base_env) == 1,
            "A8 B1 external_hub failed to activate Company-only private rule",
        )
        _assert(
            _stage_and_test_precommit(external_hub, "SANDBOX_DEV_ONLY_994", base_env) == 0,
            "A8 exclude_hub rule falsely blocked external_hub",
        )
        # 8d: B1 — in-workspace my_hub commits Company-only secret -> BLOCKED; exclude_hub rule -> ALLOWED
        _assert(_deploy(my_hub, switch_hub_root=True).returncode == 0, "A8 re-deploy my_hub failed")
        _assert(
            _stage_and_test_precommit(my_hub, "SANDBOX_CORP_SECRET_993", base_env) == 1,
            "A8 B1 in-workspace my_hub failed to activate Company-only private rule",
        )
        _assert(
            _stage_and_test_precommit(my_hub, "SANDBOX_DEV_ONLY_994", base_env) == 0,
            "A8 exclude_hub rule falsely blocked my_hub",
        )
        # 8e: Code/my_app matches Code & exclude_hub rules; Company/team_a/reg_local does not match Code rule
        _assert(
            _stage_and_test_precommit(my_app, "SANDBOX_CODE_SECRET_991", base_env) == 1,
            "A8 Code/my_app should match Code rule",
        )
        _assert(
            _stage_and_test_precommit(my_app, "SANDBOX_DEV_ONLY_994", base_env) == 1,
            "A8 Code/my_app should still match exclude_hub Code rule",
        )
        _assert(
            _stage_and_test_precommit(reg_local, "SANDBOX_CODE_SECRET_991", base_env) == 0,
            "A8 Company/team_a/reg_local should not match Code rule",
        )
        # 8f: P0-2 filename/path scan catches empty 0-byte file with sensitive filename
        r_fname = _stage_and_test_precommit_detail(
            my_app, "", base_env, filename="SANDBOX_CODE_SECRET_991_empty.txt"
        )
        _assert(
            r_fname.returncode == 1
            and "(filename/path)" in r_fname.stderr
            and "[REDACTED]" in r_fname.stderr,
            f"A8 P0-2 filename scan did not block empty sensitive filename: rc={r_fname.returncode} err={r_fname.stderr}",
        )
        # 8g: P0-1 Fail-Closed on malformed JSON (with line number & --no-verify hint) and bad regex
        try:
            _write_text(local_pat_file, '{\n  "rules": [\n')
            r_bad_json = _stage_and_test_precommit_detail(my_app, "benign\n", base_env)
            _assert(
                r_bad_json.returncode == 1
                and "JSON syntax error" in r_bad_json.stderr
                and "--no-verify" in r_bad_json.stderr,
                f"A8 P0-1 malformed JSON did not Fail-Closed properly: rc={r_bad_json.returncode} err={r_bad_json.stderr}",
            )
            _write_json(local_pat_file, {"rules": [{"name": "broken_rx_rule", "pattern": "[unclosed"}]})
            r_bad_rx = _stage_and_test_precommit_detail(my_app, "benign\n", base_env)
            _assert(
                r_bad_rx.returncode == 1
                and "broken_rx_rule" in r_bad_rx.stderr
                and "--no-verify" in r_bad_rx.stderr,
                f"A8 P0-1 invalid regex did not Fail-Closed properly: rc={r_bad_rx.returncode} err={r_bad_rx.stderr}",
            )
        finally:
            _write_json(local_pat_file, valid_local_patterns)
        _pass(8, "pre_commit_secret_guard zone accuracy, exclude_hub, P0-2 filename scan & P0-1 Fail-Closed")

        # ------------------------------------------------------------------
        # Assertion 9: Snapshot 2-level truncation, {zone:company} expansion, dynamic goto
        # ------------------------------------------------------------------
        _write_json(
            fake_home / ".dsh" / "storages" / "workspace.json",
            {
                "tables": {
                    "workspaces": {
                        "w1": {"path": str(unreg_secret / "sub")},
                    }
                }
            },
        )
        try:
            _run(
                ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--update-snapshots"],
                env=base_env,
                cwd=my_hub,
            )
            snap9 = json.loads((my_hub / "infra" / "machines" / "snapshots" / "sandbox1.bindings.json").read_text(encoding="utf-8"))
            dsh_paths9 = snap9["sources"]["dsh"]["paths"]
            _assert(
                "Company/team_a" in dsh_paths9 and all("unreg_secret" not in p for p in dsh_paths9),
                f"A9 snapshot did not truncate sensitive path to 2 levels: {dsh_paths9}",
            )
        finally:
            _rmtree(fake_home / ".dsh")

        # Verify UI app.js & built panel.html {zone:company} expansion and zero legacy hardcoded UI text
        app_js_text = (my_hub / "plugins" / "workspace-navigator" / "ui" / "src" / "app.js").read_text(encoding="utf-8")
        panel_html_text = (my_hub / "plugins" / "workspace-navigator" / "ui" / "dist" / "panel.html").read_text(encoding="utf-8")
        _assert("expandZoneTokens" in app_js_text and "getScenarioPath" in app_js_text, "A9 app.js missing expandZoneTokens")
        _assert("<区目录>/<分组>/<项目>" in panel_html_text, "A9 built panel.html missing generic lookup placeholder")
        _assert("仅汇总 6 大区" not in panel_html_text, "A9 built panel.html still has hardcoded 6 大区")
        node_bin = shutil.which("node")
        if node_bin:
            plc9 = json.loads((my_hub / "registry" / "placement.json").read_text(encoding="utf-8"))
            js_test = f"""
const zones = {json.dumps(plc9["zones"])};
const tpl = {json.dumps(plc9["scenarios"][0]["path_template"])};
const dirMap = Object.fromEntries(zones.map(z => [z.key.toLowerCase(), z.dir]));
const expanded = tpl.replace(/\\{{zone:([^}}]+)\\}}/g, (full, k) => dirMap[k.trim().toLowerCase()] || full);
console.log(expanded);
"""
            r_node = _run([node_bin, "-e", js_test], env=base_env)
            _assert(
                r_node.returncode == 0 and r_node.stdout.strip() == "Company/{group}/{project}",
                f"A9 {{zone:company}} expansion failed: {r_node.stdout} {r_node.stderr}",
            )

        r_goto9 = _run(
            [
                "pwsh",
                "-NoProfile",
                "-Command",
                f". '{my_hub / 'ops' / 'goto.ps1'}'; $l = (goto -List -Zone company | Out-String); $p = goto -PrintPath hub; Write-Output $l; Write-Output \"PRINT=$p\"",
            ],
            env=base_env,
            cwd=my_hub,
        )
        _assert(r_goto9.returncode == 0, f"A9 dynamic goto failed: {r_goto9.stderr}")
        _assert(
            "reg_local" in r_goto9.stdout
            and "reg_pub" in r_goto9.stdout
            and f"PRINT={my_hub.resolve()}" in r_goto9.stdout,
            f"A9 dynamic goto output mismatch: {r_goto9.stdout}",
        )
        _pass(9, "Sensitive 2-level snapshot truncation, {zone:company} expansion & dynamic goto")

        # ------------------------------------------------------------------
        # Assertion 10: v1 placement.json backward compatibility regression
        # ------------------------------------------------------------------
        # Remove offending remote/hooksPath from unreg_secret so we can test pure v1 defaults cleanly
        _git(["remote", "remove", "origin"], unreg_secret, base_env)
        _git(["config", "--local", "--unset", "core.hooksPath"], unreg_secret, base_env)

        # Build a v1 placement.json (no sensitive/skip_git_scan/public_sanitize, keeps git_remote_policy)
        v1_placement = {
            "schema_version": 1,
            "updated_at": "2026-12-20",
            "zones": [
                {"key": "work", "dir": "10_Work", "label": "Work", "register_projects": True},
                {"key": "company", "dir": "Company", "label": "Company", "register_projects": True},
                {"key": "code", "dir": "Code", "label": "Code", "register_projects": True},
                {"key": "cold", "dir": "Cold", "label": "Cold", "register_projects": False},
            ],
            "top_alerts": [{"id": "a1", "severity": "critical", "text": "v1 alert"}],
            "scenarios": [
                {
                    "id": "v1_sc",
                    "index": 1,
                    "category": "Work",
                    "title": "v1 work",
                    "path_template": "10_Work/{project}",
                    "placeholders": [{"key": "project", "label": "p", "default": "p1", "hint": "p"}],
                    "open_level": "single",
                    "guardrails": [],
                }
            ],
            "guardrails": [],
            "git_remote_policy": {
                "skip_unregistered_git_scan_prefixes": ["Cold"],
            },
            "ignored_legacy_repos": [],
        }
        _write_json(my_hub / "registry" / "placement.json", v1_placement)

        # First verify v1 default sensitive behavior on 10_Work still triggers SECURITY BOUNDARY
        v1_work_unreg = custom_ws / "10_Work" / "v1_unreg"
        _init_repo(v1_work_unreg, base_env, remote_url="https://github.com/example/v1_leak.git")
        r_v1_sec = _run(
            ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--json"],
            env=base_env,
            cwd=my_hub,
        )
        d_v1_sec = json.loads(r_v1_sec.stdout)
        _assert(
            any("SECURITY BOUNDARY" in e and "v1_unreg" in e for e in d_v1_sec["errors"]),
            f"A10 v1 default 10_Work sensitive check did not fire: {d_v1_sec['errors']}",
        )

        # Clean up v1_work_unreg remote and verify 0 ERROR + exactly 1 gentle v1 WARN + Cold still skipped
        _git(["remote", "remove", "origin"], v1_work_unreg, base_env)
        r_v1_ok = _run(
            ["py", "-3", "-B", str(my_hub / "ops" / "check_workspace.py"), "--json"],
            env=base_env,
            cwd=my_hub,
        )
        _assert(r_v1_ok.returncode == 0, f"A10 v1 compat should PASS with 0 ERROR: {r_v1_ok.stdout}")
        d_v1_ok = json.loads(r_v1_ok.stdout)
        _assert(d_v1_ok["errors"] == [], f"A10 v1 compat emitted errors: {d_v1_ok['errors']}")
        v1_warns = [w for w in d_v1_ok["warnings"] if "schema_version=1" in w]
        _assert(len(v1_warns) == 1, f"A10 expected exactly 1 v1 upgrade WARN, got: {d_v1_ok['warnings']}")
        _assert(
            not any("old_repo" in w or "Cold/" in w for w in d_v1_ok["warnings"]),
            f"A10 v1 skip_unregistered_git_scan_prefixes failed for Cold: {d_v1_ok['warnings']}",
        )
        _pass(10, "v1 placement.json backward compatibility (0 ERROR, 1 upgrade WARN, defaults intact)")

        # ------------------------------------------------------------------
        # Assertion 11: Light-default zero-dependency first-run (no gitleaks, no AGY/DSH,
        #               no machine_id, ZIP 0 ERROR 0 WARN & GitHub clone 0 ERROR 1 WARN,
        #               optional domains.infra & sensitive manual hard-block)
        # ------------------------------------------------------------------
        fake_home_light = sandbox_root / "fake_home_light"
        light_env = _build_base_env(fake_home_light, gitleaks_dir=None)
        # Strip any PATH entries containing gitleaks to verify zero gitleaks dependency in light mode
        orig_path_parts = [p for p in light_env.get("PATH", "").split(os.pathsep) if p]
        filtered_path = [
            p
            for p in orig_path_parts
            if not (Path(p) / "gitleaks.exe").is_file() and not (Path(p) / "gitleaks").is_file()
        ]
        light_env["PATH"] = os.pathsep.join(filtered_path)

        light_ws = sandbox_root / "light_ws"
        light_hub = light_ws / "40_Env" / "workspace_ops" / "workspace_hub"
        _copy_hub_skeleton(light_hub)
        # Use the real template registry/projects.yaml & registry/placement.json
        shutil.copy2(REPO_HUB_ROOT / "registry" / "projects.yaml", light_hub / "registry" / "projects.yaml")
        shutil.copy2(REPO_HUB_ROOT / "registry" / "placement.json", light_hub / "registry" / "placement.json")

        # 11a: Reject reserved placeholder machine_id ('local' / 'default')
        r_bad_mid = _deploy(
            light_hub,
            machine_id="local",
            enable_git_guard=False,
            enable_plugin=False,
            env_override=light_env,
            ws_override=light_ws,
        )
        _assert(r_bad_mid.returncode != 0, "A11 -MachineId local should be rejected")

        # 11b: Default light deploy (no -MachineId, no -EnableGitGuard, no -EnablePlugin) on ZIP state (no .git)
        r_light_dep = _deploy(
            light_hub,
            machine_id=None,
            enable_git_guard=False,
            enable_plugin=False,
            env_override=light_env,
            ws_override=light_ws,
        )
        _assert(
            r_light_dep.returncode == 0,
            f"A11 light-default deploy failed: {r_light_dep.stdout}\n{r_light_dep.stderr}",
        )
        light_local_json = fake_home_light / ".config" / "workspace-hub" / "local.json"
        _assert(light_local_json.is_file(), "A11 light local.json missing")
        light_lcfg = json.loads(light_local_json.read_text(encoding="utf-8-sig"))
        _assert(light_lcfg.get("machine_id") == "", f"A11 expected empty machine_id, got: {light_lcfg}")
        _assert(
            not (fake_home_light / ".config" / "git" / "hooks").exists(),
            "A11 light-default deploy should NOT install global git_guard hooks",
        )

        # ZIP state: 0 ERROR, 0 WARN, [5/6] & [6/6] SKIP, no unconfigured snapshot drift
        r_zip_chk = _run(
            ["py", "-3", "-B", str(light_hub / "ops" / "check_workspace.py"), "--json"],
            env=light_env,
            cwd=light_hub,
        )
        _assert(r_zip_chk.returncode == 0, f"A11 ZIP state check failed: {r_zip_chk.stdout}\n{r_zip_chk.stderr}")
        d_zip = json.loads(r_zip_chk.stdout)
        _assert(d_zip["errors"] == [], f"A11 ZIP state emitted errors: {d_zip['errors']}")
        _assert(d_zip["warnings"] == [], f"A11 ZIP state expected 0 warnings, got: {d_zip['warnings']}")
        _assert(d_zip["git_guard"]["status"] == "skipped", f"A11 expected git_guard skipped: {d_zip['git_guard']}")
        _assert(d_zip["navigator"]["status"] == "skipped", f"A11 expected navigator skipped: {d_zip['navigator']}")
        _assert(
            d_zip["bindings"]["snapshot_drift"] is False,
            f"A11 unconfigured single-machine should not report snapshot drift: {d_zip['bindings']}",
        )

        r_zip_txt = _run(
            ["py", "-3", "-B", str(light_hub / "ops" / "check_workspace.py")],
            env=light_env,
            cwd=light_hub,
        )
        _assert(
            "SKIP (optional" in r_zip_txt.stdout and "unconfigured.bindings.json" not in r_zip_txt.stdout,
            f"A11 text output mismatch:\n{r_zip_txt.stdout}",
        )

        # 11c: GitHub Use-this-template clone state (.git + origin remote, sync: manual) -> 0 ERROR, 1 guidance WARN
        _init_repo(light_hub, light_env, remote_url="https://github.com/example/personal-hub.git")
        r_gh_chk = _run(
            ["py", "-3", "-B", str(light_hub / "ops" / "check_workspace.py"), "--json"],
            env=light_env,
            cwd=light_hub,
        )
        _assert(r_gh_chk.returncode == 0, f"A11 GitHub clone state failed: {r_gh_chk.stdout}\n{r_gh_chk.stderr}")
        d_gh = json.loads(r_gh_chk.stdout)
        _assert(d_gh["errors"] == [], f"A11 GitHub clone state emitted errors: {d_gh['errors']}")
        _assert(
            len(d_gh["warnings"]) == 1 and "sync='manual'" in d_gh["warnings"][0],
            f"A11 GitHub clone state expected exactly 1 guidance WARN, got: {d_gh['warnings']}",
        )

        # 11d: Optional domains.infra removed + AGY dir exists without plugin installed -> still 0 ERROR & SKIP
        (fake_home_light / ".gemini").mkdir(parents=True, exist_ok=True)
        light_reg_path = light_hub / "registry" / "projects.yaml"
        light_reg_orig = light_reg_path.read_text(encoding="utf-8")
        light_reg_no_infra = "\n".join(
            line for line in light_reg_orig.splitlines() if not line.strip().startswith("infra:")
        ) + "\n"
        _write_text(light_reg_path, light_reg_no_infra)
        r_no_infra = _run(
            ["py", "-3", "-B", str(light_hub / "ops" / "check_workspace.py"), "--json"],
            env=light_env,
            cwd=light_hub,
        )
        _assert(r_no_infra.returncode == 0, f"A11 optional domains.infra failed: {r_no_infra.stdout}")
        d_ni = json.loads(r_no_infra.stdout)
        _assert(d_ni["errors"] == [], f"A11 optional domains.infra emitted errors: {d_ni['errors']}")
        _assert(
            d_ni["navigator"]["agy_status"] == "skipped" and d_ni["navigator"]["status"] == "skipped",
            f"A11 AGY installed without plugin should still SKIP: {d_ni['navigator']}",
        )

        # 11e: Sensitive zone (10_Work) with sync: manual + network remote MUST still hard-block SECURITY BOUNDARY
        sens_manual = light_ws / "10_Work" / "team_x" / "sens_manual"
        _init_repo(sens_manual, light_env, remote_url="https://github.com/example/sens_leak.git")
        _write_text(
            light_reg_path,
            light_reg_orig
            + "\n  - id: sens_manual\n    name: Sensitive Manual\n    path: 10_Work/team_x/sens_manual\n    domain: active\n    sync: manual\n",
        )
        r_sens = _run(
            ["py", "-3", "-B", str(light_hub / "ops" / "check_workspace.py"), "--json"],
            env=light_env,
            cwd=light_hub,
        )
        _assert(r_sens.returncode == 1, f"A11 sensitive manual repo with remote MUST fail: {r_sens.stdout}")
        d_sens = json.loads(r_sens.stdout)
        _assert(
            any("SECURITY BOUNDARY" in e and "sens_manual" in e for e in d_sens["errors"]),
            f"A11 missing SECURITY BOUNDARY for sensitive manual repo: {d_sens['errors']}",
        )

        # 11f: Full opt-in (-EnableGitGuard -EnablePlugin -MachineId test) on clean template -> 0 ERROR, guard 5/5, AGY+DSH ok
        _rmtree(sens_manual)
        _write_text(light_reg_path, light_reg_orig)
        (fake_home_light / ".dsh").mkdir(parents=True, exist_ok=True)
        light_full_env = dict(light_env)
        light_full_env["PATH"] = gitleaks_dir + os.pathsep + light_full_env.get("PATH", "")
        r_optin = _deploy(
            light_hub,
            machine_id="test",
            enable_git_guard=True,
            enable_plugin=True,
            env_override=light_full_env,
            ws_override=light_ws,
        )
        _assert(
            r_optin.returncode == 0,
            f"A11 full opt-in deploy failed: {r_optin.stdout}\n{r_optin.stderr}",
        )
        try:
            r_optin_chk = _run(
                ["py", "-3", "-B", str(light_hub / "ops" / "check_workspace.py"), "--json"],
                env=light_full_env,
                cwd=light_hub,
            )
            _assert(
                r_optin_chk.returncode == 0,
                f"A11 full opt-in check failed: {r_optin_chk.stdout}\n{r_optin_chk.stderr}",
            )
            d_opt = json.loads(r_optin_chk.stdout)
            _assert(d_opt["errors"] == [], f"A11 full opt-in emitted errors: {d_opt['errors']}")
            _assert(d_opt["git_guard"]["parity"] == "5/5", f"A11 full opt-in guard parity: {d_opt['git_guard']}")
            _assert(
                d_opt["navigator"]["agy_status"] == "ok" and d_opt["navigator"]["dsh_status"] == "ok",
                f"A11 full opt-in navigator mismatch: {d_opt['navigator']}",
            )
        finally:
            dsh_junc = fake_home_light / ".agents" / "skills" / "workspace-navigator"
            if dsh_junc.exists():
                try:
                    os.rmdir(dsh_junc)
                except OSError:
                    pass
        _pass(11, "Light-default zero-dependency (ZIP 0E/0W, GH 0E/1W) + full opt-in (-EnableGitGuard -EnablePlugin -MachineId test)")

        print("=" * 72)
        print(f"SANDBOX SELFTEST PASS: {passed}/{total} assertions green (0 host pollution)")
        return 0
    finally:
        if not keep_sandbox:
            _rmtree(sandbox_root)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run isolated 10-assertion sandbox selftest for workspace_hub")
    parser.add_argument(
        "--keep-sandbox",
        action="store_true",
        help="Keep temporary sandbox directory for post-mortem debugging",
    )
    args = parser.parse_args()
    try:
        return run_all_assertions(keep_sandbox=args.keep_sandbox)
    except Exception as exc:
        sys.stderr.write(f"[FAIL] Sandbox selftest aborted: {exc}\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
