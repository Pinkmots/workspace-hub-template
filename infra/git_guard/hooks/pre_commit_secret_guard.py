#!/usr/bin/env python3
"""Global Git pre-commit anti-leak & boundary guard (v3 · multi-machine standard).

Checks staged changes (Added/Copied/Modified, `--no-renames`) for:
1. Single staged file size > 20 MB
2. `**/data/*` hard block (explicitly allows `data/schema.md`)
3. Forbidden file extensions & credential filenames (prevents `git add -f`)
   - Explicitly exempts lightweight `manifest.csv` (<= 1 MB)
4. Value-level secrets & mainstream token prefixes:
   - Alibaba Cloud `LTAI...`, AWS `AKIA...`, Google `AIza...`, GitHub `gh[pousr]_...`,
     OpenAI/Anthropic `sk-...`, Slack `xox[baprs]-...`, GitLab `glpat-...`, Ark `ark-...`
   - PEM private key headers
   - Quoted AND unquoted secret assignments (`SECRET_KEY=...`, `api_secret: ...`, etc.)
5. Optional machine-local sensitive pattern rules from untracked
   `~/.config/git/local_patterns.json` (zero company table names hardcoded in Git):
   - Fail-Closed if the file exists with malformed JSON, invalid schema, or bad regex
   - Scans both staged file diffs AND staged relative filenames/paths (`--no-renames`)
   - Supports optional `"exclude_hub": true` on rules that should apply to public/dev repos
     without self-blocking legitimate hub navigation metadata

Security & Unicode guarantees:
- NEVER prints matched secret values (always outputs `[REDACTED]`).
- Uses `git -c core.quotepath=false ... -z` and `--git-common-dir` (Worktree-safe).
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB
MANIFEST_CSV_MAX_BYTES = 1 * 1024 * 1024  # 1 MB allowlist cap for manifest.csv

FORBIDDEN_EXTS = {
    ".csv",
    ".tsv",
    ".parquet",
    ".feather",
    ".xlsx",
    ".xls",
    ".rds",
    ".rdata",
    ".pkl",
    ".joblib",
    ".h5",
    ".onnx",
    ".safetensors",
    ".gguf",
    ".bin",
    ".pt",
    ".db",
    ".sqlite",
    ".exe",
    ".dll",
    ".zip",
    ".7z",
    ".rar",
    ".pem",
    ".key",
    ".odps",
    ".p12",
    ".pfx",
}

FORBIDDEN_BASENAMES = {
    ".env",
    ".env.local",
    ".odps",
    ".odps.ini",
    "odps_config.json",
}

SAFE_TEMPLATE_SUFFIXES = (".example", ".sample", ".template")

PLACEHOLDER_RE = re.compile(
    r"(?i)(xxx|your|example|dummy|123456|placeholder|redacted|super_secret|fake_secret|changeme|sample|<|>)"
)
PRIVKEY_RE = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")

# Quoted OR unquoted secret assignments (e.g., ODPS_SK=Abc123..., api_secret: "...")
SECRET_ASSIGN_RE = re.compile(
    r"""(?i)\b(secret_access_key|access_key_secret|access_secret|odps_secret|odps_sk|odps_access_key|ark_api_key|api_secret|openai_api_key|anthropic_api_key|private_key)\b\s*[:=]\s*(?:["']([^"'\s]{16,})["']|([A-Za-z0-9_/+=-]{16,}))"""
)

TOKEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Alibaba Cloud LTAI AccessKey", re.compile(r"\bLTAI[0-9A-Za-z]{12,}\b")),
    ("AWS Access Key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("GitLab PAT", re.compile(r"\bglpat-[0-9A-Za-z_-]{20,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("ARK API key", re.compile(r"\bark-[0-9A-Za-z_-]{20,}\b")),
    ("OpenAI/Anthropic sk- token", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
)

HUNK_HEADER_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
LOCAL_PATTERNS_PATH = Path.home() / ".config" / "git" / "local_patterns.json"
LOCAL_HUB_CONFIG_PATH = Path.home() / ".config" / "workspace-hub" / "local.json"
FALLBACK_PUBLIC_ZONES = ["20_dev", "40_env"]
FALLBACK_KEY_TO_DIR = {
    "inbox": "00_inbox",
    "work": "10_work",
    "dev": "20_dev",
    "knowledge": "30_knowledge",
    "env": "40_env",
    "archive": "90_archive",
}


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _run_git(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-c", "core.quotepath=false", *args],
        capture_output=True,
        check=False,
    )


def _shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts = Counter(value)
    length = len(value)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _is_regex_or_path(value: str) -> bool:
    if value.startswith(("http://", "https://", "/", "\\", "${", "$env:")):
        return True
    regex_markers = ("[A-Za-z", "[0-9", "\\w", "\\d", "{16,", "{12,", ".*")
    return any(m in value for m in regex_markers)


def _looks_like_secret_value(value: str) -> bool:
    if not value or PLACEHOLDER_RE.search(value) or _is_regex_or_path(value):
        return False
    # Reject obvious snake_case or dotted identifier names (e.g., os.environ.get...)
    if re.fullmatch(r"[a-z_][a-z0-9_.]*", value):
        return False
    classes = sum(
        bool(cond)
        for cond in (
            any(c.isupper() for c in value),
            any(c.islower() for c in value),
            any(c.isdigit() for c in value),
        )
    )
    if classes >= 2:
        return True
    return _shannon_entropy(value) >= 3.3


def _get_canonical_repo_root() -> str:
    """Resolve main repo root using --git-common-dir so Worktrees match their parent repo."""
    res = _run_git(["rev-parse", "--path-format=absolute", "--git-common-dir"])
    if res.returncode == 0:
        common = res.stdout.decode("utf-8", errors="replace").strip()
        if common:
            p = Path(common)
            if p.name.lower() == ".git":
                return str(p.parent)
            return str(p)
    res2 = _run_git(["rev-parse", "--show-toplevel"])
    if res2.returncode == 0:
        return res2.stdout.decode("utf-8", errors="replace").strip()
    return ""


def _resolve_guard_context() -> dict[str, Any]:
    """Fail-safe resolution of workspace_root, hub_root, and placement.json zone mappings (v2 + v1 compat)."""
    cfg: dict[str, Any] = {}
    if LOCAL_HUB_CONFIG_PATH.is_file():
        try:
            loaded = json.loads(LOCAL_HUB_CONFIG_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                cfg = loaded
        except Exception:
            cfg = {}

    ws_str = os.environ.get("WORKSPACE_ROOT", "").strip() or str(cfg.get("workspace_root") or "").strip()
    hub_str = os.environ.get("WORKSPACE_HUB_ROOT", "").strip() or str(cfg.get("hub_root") or "").strip()
    ws_root = Path(ws_str).resolve(strict=False) if ws_str else None
    hub_root = Path(hub_str).resolve(strict=False) if hub_str else None

    key_to_dir = dict(FALLBACK_KEY_TO_DIR)
    dir_to_key = {v: k for k, v in key_to_dir.items()}
    default_public_zones = list(FALLBACK_PUBLIC_ZONES)

    if hub_root is not None:
        plc_path = hub_root / "registry" / "placement.json"
        if plc_path.is_file():
            try:
                plc = json.loads(plc_path.read_text(encoding="utf-8-sig"))
                raw_zones = plc.get("zones") if isinstance(plc, dict) else None
                if isinstance(raw_zones, list) and raw_zones:
                    parsed_k2d: dict[str, str] = {}
                    parsed_d2k: dict[str, str] = {}
                    pub_dirs: list[str] = []
                    for z in raw_zones:
                        if not isinstance(z, dict):
                            continue
                        k = str(z.get("key") or "").strip().lower()
                        d = str(z.get("dir") or "").strip().lower()
                        if not k or not d:
                            continue
                        parsed_k2d[k] = d
                        parsed_d2k[d] = k
                        if "public_sanitize" in z and isinstance(z.get("public_sanitize"), bool):
                            is_pub = z["public_sanitize"]
                        else:
                            is_pub = d in {"20_dev", "40_env"} or k in {"dev", "env"}
                        if is_pub:
                            pub_dirs.append(d)
                    if parsed_k2d:
                        key_to_dir = parsed_k2d
                        dir_to_key = parsed_d2k
                        default_public_zones = pub_dirs if pub_dirs else list(FALLBACK_PUBLIC_ZONES)
            except Exception:
                pass

    return {
        "ws_root": ws_root,
        "hub_root": hub_root,
        "key_to_dir": key_to_dir,
        "dir_to_key": dir_to_key,
        "default_public_zones": default_public_zones,
    }


class LocalPatternsConfigError(Exception):
    """Raised when an existing ~/.config/git/local_patterns.json is malformed (Fail-Closed)."""


def _load_local_patterns(
    default_zones: list[str] | None = None,
) -> list[tuple[str, re.Pattern[str], list[str], bool]]:
    """Load optional untracked machine-local sensitive patterns from ~/.config/git/local_patterns.json.

    Missing file -> returns empty list.
    Existing file with invalid JSON, non-dict top-level, invalid schema, or regex error -> Fail-Closed.
    """
    if not LOCAL_PATTERNS_PATH.is_file():
        return []
    try:
        raw_text = LOCAL_PATTERNS_PATH.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise LocalPatternsConfigError(f"{LOCAL_PATTERNS_PATH}: cannot read file: {exc}") from exc
    try:
        data: Any = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise LocalPatternsConfigError(
            f"{LOCAL_PATTERNS_PATH}:{exc.lineno}:{exc.colno}: JSON syntax error: {exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise LocalPatternsConfigError(
            f"{LOCAL_PATTERNS_PATH}: top-level JSON value must be an object (got {type(data).__name__})"
        )

    fallback_z = [str(z).lower().strip("/") for z in (default_zones or FALLBACK_PUBLIC_ZONES) if str(z).strip()]
    compiled: list[tuple[str, re.Pattern[str], list[str], bool]] = []

    # Format 1: {"rules": [{"name": "...", "pattern": "...", "zones": ["20_dev", "40_env"], "exclude_hub": false}]}
    raw_rules = data.get("rules")
    if raw_rules is not None:
        if not isinstance(raw_rules, list):
            raise LocalPatternsConfigError(f"{LOCAL_PATTERNS_PATH}: 'rules' must be a JSON array")
        for idx, item in enumerate(raw_rules):
            if not isinstance(item, dict):
                raise LocalPatternsConfigError(
                    f"{LOCAL_PATTERNS_PATH}: rules[{idx}] must be a JSON object"
                )
            rule_label = str(item.get("name") or f"rules[{idx}]")
            pat = item.get("pattern")
            if not isinstance(pat, str) or not pat.strip():
                raise LocalPatternsConfigError(
                    f"{LOCAL_PATTERNS_PATH}: rule '{rule_label}' missing non-empty string 'pattern'"
                )
            raw_z = item.get("zones")
            if raw_z is not None and not isinstance(raw_z, list):
                raise LocalPatternsConfigError(
                    f"{LOCAL_PATTERNS_PATH}: rule '{rule_label}' field 'zones' must be an array"
                )
            exclude_hub = item.get("exclude_hub", False)
            if not isinstance(exclude_hub, bool):
                raise LocalPatternsConfigError(
                    f"{LOCAL_PATTERNS_PATH}: rule '{rule_label}' field 'exclude_hub' must be boolean"
                )
            try:
                rx = re.compile(pat, re.IGNORECASE)
            except re.error as exc:
                raise LocalPatternsConfigError(
                    f"{LOCAL_PATTERNS_PATH}: rule '{rule_label}' invalid regex: {exc}"
                ) from exc
            zones = [str(z).lower().strip("/") for z in (raw_z if raw_z is not None else fallback_z)]
            compiled.append((str(item.get("name") or "local sensitive pattern"), rx, zones, exclude_hub))

    # Format 2 shorthand: {"corp_table_patterns": ["..."], "apply_zones": ["20_dev", "40_env"]}
    raw_apply = data.get("apply_zones")
    if raw_apply is not None and not isinstance(raw_apply, list):
        raise LocalPatternsConfigError(f"{LOCAL_PATTERNS_PATH}: 'apply_zones' must be a JSON array")
    zones_default = [str(z).lower().strip("/") for z in (raw_apply if raw_apply is not None else fallback_z)]
    raw_corp = data.get("corp_table_patterns")
    if raw_corp is not None:
        if not isinstance(raw_corp, list):
            raise LocalPatternsConfigError(
                f"{LOCAL_PATTERNS_PATH}: 'corp_table_patterns' must be a JSON array"
            )
        for idx, pat in enumerate(raw_corp):
            if not isinstance(pat, str) or not pat.strip():
                raise LocalPatternsConfigError(
                    f"{LOCAL_PATTERNS_PATH}: corp_table_patterns[{idx}] must be a non-empty string"
                )
            try:
                rx = re.compile(pat, re.IGNORECASE)
            except re.error as exc:
                raise LocalPatternsConfigError(
                    f"{LOCAL_PATTERNS_PATH}: corp_table_patterns[{idx}] invalid regex: {exc}"
                ) from exc
            compiled.append(("local corp table pattern", rx, zones_default, False))
    return compiled


def _expand_zone_tokens(zones: list[str], ctx: dict[str, Any]) -> set[str]:
    k2d = ctx["key_to_dir"]
    d2k = ctx["dir_to_key"]
    tokens: set[str] = set()
    for z in zones:
        zl = str(z).lower().strip("/")
        if not zl:
            continue
        tokens.add(zl)
        if zl in k2d:
            tokens.add(k2d[zl])
        if zl in d2k:
            tokens.add(d2k[zl])
    return tokens


def _repo_matches_zones(
    repo_root: str,
    zones: list[str],
    ctx: dict[str, Any],
    exclude_hub: bool = False,
) -> bool:
    # B1 core rule: workspace_hub itself (in-workspace OR external) activates all private rules
    # unless a rule explicitly opts out via `"exclude_hub": true`
    hub_root: Path | None = ctx.get("hub_root")
    if hub_root is not None and repo_root:
        repo_norm = str(Path(repo_root).resolve(strict=False)).lower()
        hub_norm = str(hub_root.resolve(strict=False)).lower()
        if repo_norm == hub_norm:
            return not exclude_hub

    if not zones or "*" in zones:
        return True

    rule_tokens = _expand_zone_tokens(zones, ctx)

    if os.environ.get("GUARD_SIMULATE_20_DEV") == "1":
        sim_tokens: set[str] = {"20_dev", "dev"}
        k2d = ctx["key_to_dir"]
        d2k = ctx["dir_to_key"]
        if "dev" in k2d:
            sim_tokens.add(k2d["dev"])
        if "20_dev" in d2k:
            sim_tokens.add(d2k["20_dev"])
        for pub in ctx.get("default_public_zones") or []:
            sim_tokens.add(pub)
            if pub in d2k:
                sim_tokens.add(d2k[pub])
        if rule_tokens & sim_tokens:
            return True

    ws_root: Path | None = ctx.get("ws_root")
    if ws_root is not None and repo_root:
        try:
            rel = Path(repo_root).resolve(strict=False).relative_to(ws_root).as_posix().strip("/")
        except ValueError:
            # Outside WORKSPACE_ROOT (and not hub_root) -> never falsely match short zone names
            return False
        if not rel:
            return False
        first_seg = rel.split("/", 1)[0].lower()
        seg_tokens = {first_seg}
        if first_seg in ctx["dir_to_key"]:
            seg_tokens.add(ctx["dir_to_key"][first_seg])
        return bool(seg_tokens & rule_tokens)

    # Last-resort fallback only when workspace_root cannot be resolved at all
    if repo_root:
        parts = {p.lower() for p in Path(repo_root).parts if p}
        return bool(parts & rule_tokens)
    return False


def _get_staged_files() -> list[str]:
    res = _run_git(["diff", "--cached", "--name-only", "--no-renames", "--diff-filter=ACM", "-z"])
    if res.returncode != 0:
        return []
    raw_items = res.stdout.split(b"\x00")
    return [item.decode("utf-8", errors="replace") for item in raw_items if item]


def _get_staged_blob_size(rel_path: str) -> int | None:
    res = _run_git(["cat-file", "-s", f":{rel_path}"])
    if res.returncode != 0:
        return None
    try:
        return int(res.stdout.decode("ascii", errors="ignore").strip())
    except ValueError:
        return None


def _is_blocked_data_path(rel_path: str) -> bool:
    parts = [p.lower() for p in rel_path.replace("\\", "/").split("/") if p]
    if "data" not in parts:
        return False
    idx = parts.index("data")
    # File directly or nested inside a `data/` directory
    if idx < len(parts) - 1:
        # Explicitly allow `data/schema.md`
        if parts[idx + 1 :] == ["schema.md"]:
            return False
        return True
    return False


def _check_filename_and_size(rel_path: str, size: int | None) -> list[str]:
    violations: list[str] = []
    p = Path(rel_path)
    basename = p.name.lower()
    ext = p.suffix.lower()

    if size is not None and size > MAX_FILE_BYTES:
        mb = size / (1024 * 1024)
        violations.append(f"{rel_path}: staged file size {mb:.2f} MB exceeds 20 MB limit")

    if _is_blocked_data_path(rel_path):
        violations.append(f"{rel_path}: staged file under data/ is blocked (only data/schema.md is allowed)")

    if basename in FORBIDDEN_BASENAMES:
        violations.append(f"{rel_path}: forbidden credential filename '{p.name}'")
        return violations

    if (basename.startswith(".env.") or basename.startswith(".odps.")) and not basename.endswith(
        SAFE_TEMPLATE_SUFFIXES
    ):
        violations.append(f"{rel_path}: forbidden credential filename '{p.name}'")
        return violations

    if ext in FORBIDDEN_EXTS:
        if basename == "manifest.csv" and (size is None or size <= MANIFEST_CSV_MAX_BYTES):
            return violations
        violations.append(f"{rel_path}: forbidden file extension '{ext}'")

    return violations


def _scan_staged_diff(
    rel_path: str,
    active_local_rules: list[tuple[str, re.Pattern[str]]],
) -> list[str]:
    res = _run_git(["diff", "--cached", "-U0", "--no-color", "--no-renames", "--", rel_path])
    if res.returncode != 0 or not res.stdout:
        return []

    diff_text = res.stdout.decode("utf-8", errors="replace")
    violations: list[str] = []
    cur_line = 0

    for raw in diff_text.splitlines():
        hunk = HUNK_HEADER_RE.match(raw)
        if hunk:
            cur_line = int(hunk.group(1))
            continue

        if raw.startswith("+++") or raw.startswith("---"):
            continue

        if not raw.startswith("+"):
            continue

        line = raw[1:]
        lineno = cur_line
        cur_line += 1

        # 1) PEM private key header
        if PRIVKEY_RE.search(line):
            violations.append(f"{rel_path}:{lineno}: PEM private key header detected [REDACTED]")

        # 2) Known token prefixes
        for label, rx in TOKEN_PATTERNS:
            for m in rx.finditer(line):
                if not PLACEHOLDER_RE.search(m.group(0)):
                    violations.append(f"{rel_path}:{lineno}: {label} pattern detected [REDACTED]")
                    break

        # 3) Quoted or unquoted hardcoded secret assignments
        for m in SECRET_ASSIGN_RE.finditer(line):
            key_name = m.group(1)
            val = m.group(2) or m.group(3) or ""
            if _looks_like_secret_value(val):
                violations.append(
                    f"{rel_path}:{lineno}: hardcoded secret assignment '{key_name}' detected [REDACTED]"
                )
                break

        # 4) Machine-local sensitive patterns (from untracked ~/.config/git/local_patterns.json)
        if active_local_rules and "guard:allow-local-pattern" not in line:
            for rule_name, rx in active_local_rules:
                if rx.search(line):
                    violations.append(
                        f"{rel_path}:{lineno}: matched local sensitive rule '{rule_name}' [REDACTED]"
                    )
                    break

    return violations


def main() -> int:
    _configure_stdio()
    staged_files = _get_staged_files()
    if not staged_files:
        return 0

    repo_root = _get_canonical_repo_root()
    guard_ctx = _resolve_guard_context()
    try:
        local_rules_all = _load_local_patterns(guard_ctx["default_public_zones"])
    except LocalPatternsConfigError as exc:
        sys.stderr.write(
            "[BLOCKED] Global pre-commit guard (pre_commit_secret_guard.py) failed to load "
            "local_patterns.json (Fail-Closed):\n"
            f"  - {exc}\n"
            f"          Fix the JSON syntax or regex in {LOCAL_PATTERNS_PATH} and retry.\n"
            "          Emergency bypass (use with caution): git commit --no-verify\n"
        )
        return 1

    active_local_rules = [
        (name, rx)
        for name, rx, zones, exclude_hub in local_rules_all
        if _repo_matches_zones(repo_root, zones, guard_ctx, exclude_hub=exclude_hub)
    ]

    all_violations: list[str] = []
    for rel_path in staged_files:
        size = _get_staged_blob_size(rel_path)
        all_violations.extend(_check_filename_and_size(rel_path, size))
        if active_local_rules:
            for rule_name, rx in active_local_rules:
                if rx.search(rel_path):
                    all_violations.append(
                        f"{rel_path} (filename/path) -> [REDACTED] (matched local sensitive rule '{rule_name}')"
                    )
                    break
        if size is None or size <= MAX_FILE_BYTES:
            all_violations.extend(_scan_staged_diff(rel_path, active_local_rules))

    if all_violations:
        sys.stderr.write(
            "[BLOCKED] Global pre-commit guard (pre_commit_secret_guard.py) rejected staged changes:\n"
        )
        for item in all_violations:
            sys.stderr.write(f"  - {item}\n")
        sys.stderr.write(
            "          Secret values are intentionally withheld ([REDACTED]).\n"
            "          Load credentials from env vars or local untracked credential files.\n"
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
