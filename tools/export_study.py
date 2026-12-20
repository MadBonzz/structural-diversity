"""Publish selected files from the recovered writing and code study.

Use --in-place for the initial import from the original project folder.
With no flags, stage a preview in a separate clone for manual review.
"""
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

DEST = Path(__file__).resolve().parents[1]
REMOTE = "https://github.com/MadBonzz/structural-diversity"
WRITING = "breadth_pilot/research/analyze_2026-12-20T02-05-48"
CALIBRATION = "analysis_exploration_360/calibration_author30_v2"
CODE = "code_repos/estimates"
# Retired patchers, debugging and one-off recovery tools are not entry points.
RETIRED = frozenset("""
archive_before_length_filter diagnose_mirror_stall dual_background
inspect_exploration_checkpoint inspect_rubric_failure patch_integrity
patch_pair_repair patch_protocol patch_worker_integration pilot_brief
pipeline_report preflight_v2_generation recover_disabled_tool_notice
recover_response_json recover_rubric_evidence report_progress resilient_watchdog
""".split())
ROOTS = (
    "scripts", "code_repos", "code_study", "code_expansion", "replay_lab",
    "github/milestone_audit", "github/rq4_rq5", "collection", "packaging",
)
REPORTS = {
    "docs/breadth_rq1_rq3.md": "Writing analysis protocol",
    f"{WRITING}/report.md": "Matched writing results",
    f"{CALIBRATION}/calibration_report.md": "Writing judge calibration",
    "code_study/design.md": "Code study design",
    f"{CODE}/code_study/REPORT.md": "Initial code study",
    f"{CODE}/code_repos/REPORT.md": "Expanded repository study",
}
SENSITIVE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gsk_|gh[pousr]_|sk-|github_pat_)[a-zA-Z0-9_-]{20,}"
    r"|(?:AKIA|ASIA)[0-9A-Z]{16}|https?://[^\s/]+:[^\s/]+@"
    r"|(?i:(?:api[_-]?key|secret|access[_-]?token|password|authorization)['\"]?\s*[:=]\s*['\"][^'\"]{12,}['\"])"
    r"|(?i:api[_-]?key|secret|access[_-]?token|password)\s*=\s*['\"]?[a-zA-Z0-9_.-]{24,}"
    r"|(?i:bearer\s+[a-z0-9_.-]{16,})"
)
PDF = "output/pdf/Writing_breadth_RQ1-RQ3.pdf"
PRIVATE_FIELDS = {"text", "body", "source_text", "human_text", "response", "raw", "prompt",
                  "messages", "commission", "authorization", "api_key", "access_token",
                  "full_text", "generated_text", "completion", "source_code", "raw_response"}


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(DEST), *args], encoding="utf-8").strip()


def selection(src: Path) -> list[Path]:
    files = {src / p for p in REPORTS}
    for folder in ROOTS:
        for ext in ("py", "cjs", "mjs"):
            files.update((src / folder).glob("*." + ext))
    files.update((src / "collection/blogs").glob("*/*.py"))
    files.update((src / WRITING / name) for name in (
        "diagnostics.py", "make_report.py", "language_model.py", "rq1_inference.py"
    ))
    files.add(src / "watch-pilot.cmd")
    files.update((src / "collection/blogs").glob("*.py"))
    for folder, names in {
        "docs": "rubric_codebook_draft.md rubric_exploration.md source_audit.md github_milestone_audit.md",
        "code_study": "README.md",
        "code_repos": "README.md design.md",
        "code_expansion": "README.md design.md",
        CALIBRATION: "policy.json protocol.md feature_reliability.json calibrated_rubric_v1.json",
        WRITING: "metrics.csv comparisons.csv language_model_metrics.csv language_model_contrasts.csv rq1_inference.json",
        f"{CODE}/code_study": "inference.json repositories.csv predictions.csv",
        f"{CODE}/code_repos": "inference.json repositories.csv predictions.csv",
    }.items():
        files.update(src / folder / name for name in names.split())
    files.discard(src / "code_study/example.py")  # keep individual implementation examples local
    for name in RETIRED:
        files.discard(src / "scripts" / (name + ".py"))
    return sorted(p for p in files if p.is_file() and not p.name.startswith("."))


def credential_values(src: Path) -> set[bytes]:
    """Compare locally, without copying or logging values."""
    env = src / ".env"
    values = set()
    if env.is_file() and env.resolve() == env:
        for line in env.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            name, _, raw = line.partition("=")
            if name.strip().startswith("#") or not re.search("key|token|secret|pass|auth", name, re.I):
                continue
            value = raw.strip().split(" #", 1)[0].strip().strip("'\"")
            if len(value) >= 8:
                values.add(value.encode())
    return values


def private_keys(record):
    if isinstance(record, dict):
        return any(k.lower() in PRIVATE_FIELDS or private_keys(v) for k, v in record.items())
    if isinstance(record, list):
        return any(private_keys(v) for v in record)
    return isinstance(record, str) and len(record) > 4096


def screen(path, data, secrets):
    if any(secret in data for secret in secrets):
        return "matches a local credential"
    if path == PDF:
        if not data.startswith(b"%PDF-") or b"/EmbeddedFile" in data or b"/JavaScript" in data:
            return "unexpected PDF format or attachments"
        # Only the explicitly reviewed, named report may pass as binary.
        return None
    text = data.decode("utf-8-sig")
    if "\0" in text or SENSITIVE.search(text):
        return "binary content or possible credential"
    if re.search(r"(?i)[A-Z]:[/\\]+Users[/\\]+(?!Public\b|Default\b)[\w.-]+[/\\]", text):
        return "local user path"
    if path.endswith(".py"):
        module = ast.parse(text, filename=path)
        dependencies = set()
        for node in ast.walk(module):
            if isinstance(node, ast.Import):
                dependencies.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                dependencies.add(node.module.split(".")[0])
        if dependencies & RETIRED:
            return "references a retired module, check dependencies"
    elif path.endswith(".json"):
        if private_keys(json.loads(text)):
            return "possible raw data field"
    elif path.endswith(".csv"):
        rows = csv.reader(io.StringIO(text))
        if PRIVATE_FIELDS.intersection(h.strip().lower() for h in next(rows, [])):
            return "possible raw data column"
        if any(len(cell) > 2048 for row in rows for cell in row):
            return "unexpected long field"
    return None


def prepare(src, include_pdf):
    selected = selection(src)
    if include_pdf:
        selected.append(src / PDF)
    snapshot = {}
    secrets = credential_values(src)
    held = []
    for item in selected:
        path = item.relative_to(src).as_posix()
        if not re.fullmatch(r"[a-zA-Z0-9_./ -]+", path) or item.resolve() != item:
            reason = "unexpected path or link"
        elif not item.is_file() or item.stat().st_size > 8_000_000:
            reason = "missing or oversized"
        else:
            try:
                data = item.read_bytes()
                reason = screen(path, data, secrets)
            except (ValueError, SyntaxError, UnicodeError, csv.Error) as exc:
                reason = "cannot validate " + type(exc).__name__
        if reason:
            held.append((path, reason))
        else:
            snapshot[path] = data
    for path, reason in held:
        print(f"SKIP  {path}  ({reason})")
    if held:
        print(f"{len(held)} files withheld. No withheld contents will be staged.")
    return snapshot


def staged_blobs():
    blobs = {}
    for record in git("ls-files", "-s", "-z").split("\0"):
        if not record:
            continue
        meta, name = record.split("\t", 1)
        mode, sha, stage = meta.split()
        if stage != "0" or mode != "100644":
            raise SystemExit("Unexpected index mode. Use a fresh clone.")
        blobs[name] = sha
    return blobs


def preview(src: Path, include_pdf: bool):
    if git("rev-parse", "HEAD") != git("rev-parse", "origin/main"):
        raise SystemExit("Use a fresh clone with no local commits.")
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("The clone already has changes. Review the existing preview before publishing.")
    before = staged_blobs()
    if "scripts/breadth_pilot.py" in before:
        raise SystemExit("The study has already been imported. Edit tracked files normally.")
    if not all((src / p).is_file() for p in (
        "scripts/breadth_pilot.py", "scripts/breadth_rqs.py", "code_repos/study.py"
    )):
        raise SystemExit("Run this from the recovered study folder.")
    payload = prepare(src, include_pdf)
    if not any(p.startswith("scripts/") and p.endswith(".py") for p in payload) or not any(
        p.startswith("code_repos/") and p.endswith(".py") for p in payload
    ):
        raise SystemExit("Missing research code. Check the skipped file list.")
    links = {**REPORTS, PDF: "Writing report (PDF)", "scripts/breadth_rqs.py": "RQ1–RQ3 analysis",
             "code_repos/study.py": "Repository study runner"}
    guide = (DEST / "README.md").read_text(encoding="utf-8").rstrip() + "\n\n## Files\n\n"
    guide += "".join(f"- [{title}]({name})\n" for name, title in links.items() if name in payload)
    payload["README.md"] = guide.encode("utf-8")
    to_write = {"README.md": payload["README.md"]} if src == DEST else payload
    for path in to_write:
        target = DEST / path
        if target.resolve() != target or (path != "README.md" and target.exists()):
            raise SystemExit(f"Refusing to replace an existing path in the clone: {path}")
    for path, data in to_write.items():
        target = DEST / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    paths = sorted(payload)
    # Explicit paths keep extra files out, even if other files appear during preview.
    for i in range(0, len(paths), 25):
        git("add", "-f", "--", *paths[i:i + 25])
    expected = dict(before)
    for path, data in payload.items():
        header = f"blob {len(data)}\0".encode("ascii")
        expected[path] = hashlib.sha1(header + data).hexdigest()
    if staged_blobs() != expected:
        raise SystemExit("Staged bytes differ from screened files. Nothing was pushed.")
    marker = {"base": git("rev-parse", "HEAD"), "tree": git("write-tree")}
    (DEST / ".study-preview.json").write_text(json.dumps(marker), encoding="utf-8")
    print(git("diff", "--cached", "--stat=100"))
    print(f"\nVerified {len(paths)} files, including README.")
    if src != DEST:
        print("Review the staged files in the clone before using --push.")


def publish():
    marker = DEST / ".study-preview.json"
    if not marker.is_file():
        raise SystemExit("Prepare and review the preview before using --push.")
    check = json.loads(marker.read_text(encoding="utf-8"))
    head = git("rev-parse", "HEAD")
    if git("write-tree") != check["tree"] or git("diff", "--name-only"):
        raise SystemExit("Preview changed. Refusing to publish a different set of files.")
    remote = git("ls-remote", "origin", "refs/heads/main").split()[0]
    if remote != check["base"] and remote != head:
        raise SystemExit("Remote main has changed. No force push will be attempted.")
    if head == check["base"]:
        git("-c", "user.name=MadBonzz", "-c", "user.email=125197983+MadBonzz@users.noreply.github.com",
            "commit", "-m", "Import screened writing and code studies, calibration and aggregate results")
        head = git("rev-parse", "HEAD")
    if git("rev-parse", "HEAD^{tree}") != check["tree"] or git("show", "-s", "--format=%P", "HEAD") != check["base"]:
        raise SystemExit("Commit does not match the preview. Nothing pushed.")
    git("push", "origin", f"{head}:refs/heads/main")
    if git("ls-remote", "origin", "refs/heads/main").split()[0] != head:
        raise SystemExit("Could not verify GitHub main.")
    print(f"Verified {REMOTE}/commit/{head}")


BOOTSTRAP = {".gitignore", ".gitattributes", "README.md", "tools/README.md", "tools/export_study.py"}


def check_origin():
    for flags in [(), ("--push",)]:
        if git("remote", "get-url", *flags, "--all", "origin").removesuffix(".git") != REMOTE:
            raise SystemExit("Expected the HTTPS origin for MadBonzz/structural-diversity.")


def attach_workspace():
    """Attach an uncommitted workspace to the public project without checking out over data."""
    if not all((DEST / name).is_file() for name in (
        "scripts/breadth_pilot.py", "scripts/breadth_rqs.py", "code_repos/study.py"
    )):
        raise SystemExit("Run this from the recovered study folder.")
    if not (DEST / ".git").exists():
        git("init", "-b", "main")
    if Path(git("rev-parse", "--show-toplevel")).resolve() != DEST:
        raise SystemExit("Git is pointing to a different working directory.")
    if "origin" not in git("remote").splitlines():
        git("remote", "add", "origin", REMOTE + ".git")
    check_origin()
    if (DEST / ".study-preview.json").is_file():
        if git("branch", "--show-current") != "main":
            raise SystemExit("The staged preview belongs on main.")
        publish()
        return

    git("fetch", "--no-tags", "origin", "refs/heads/main:refs/remotes/origin/main")
    base = git("rev-parse", "origin/main")
    names = set(git("ls-tree", "-r", "--name-only", base).splitlines())
    if names != BOOTSTRAP:
        raise SystemExit("The remote already contains other files. No workspace files were changed.")
    refs = git("for-each-ref", "--format=%(refname) %(objectname)", "refs/heads").splitlines()
    if refs:
        if refs != ["refs/heads/main " + base] or git("branch", "--show-current") != "main":
            raise SystemExit("Existing local history detected. No local branch will be replaced.")
        if git("status", "--porcelain", "--untracked-files=no"):
            raise SystemExit("Preserving existing local changes. No files were replaced.")
    else:
        if git("ls-files", "-z"):
            raise SystemExit("There are already staged files. The index has been left intact.")
        incoming = {
            name: subprocess.check_output(["git", "-C", str(DEST), "show", f"{base}:{name}"])
            for name in names
        }
        if incoming["tools/export_study.py"] != Path(__file__).read_bytes():
            raise SystemExit("The remote exporter changed. Download the current version.")
        for name, data in incoming.items():
            dest = DEST / name
            if dest.resolve() != dest or dest.is_symlink():
                raise SystemExit(f"Cannot update a linked path: {name}")
            if name != "README.md" and dest.exists() and dest.read_bytes() != data:
                raise SystemExit(f"Preserving the existing {name}. No workspace files were changed.")
        readme = DEST / "README.md"
        if readme.exists() and readme.read_bytes() != incoming["README.md"]:
            content = readme.read_bytes()
            backup = DEST / "archives" / ("README-before-import-" + hashlib.sha256(content).hexdigest()[:16] + ".md")
            if backup.resolve() != backup:
                raise SystemExit("The README backup directory is a link.")
            backup.parent.mkdir(exist_ok=True)
            if not backup.exists():
                with backup.open("xb") as stream:
                    stream.write(content)
            if backup.read_bytes() != content:
                raise SystemExit("Could not verify the README backup.")
            print("Original README saved in", backup)
        for name, data in incoming.items():
            dest = DEST / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists() or dest.read_bytes() != data:
                dest.write_bytes(data)
        git("symbolic-ref", "HEAD", "refs/heads/main")
        git("read-tree", base)
        git("update-ref", "refs/heads/main", base, "0" * 40)
    git("branch", "--set-upstream-to=origin/main", "main")
    preview(DEST, False)
    publish()


def main():
    global DEST
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--push", action="store_true", help="publish the previously staged preview")
    group.add_argument("--include-pdf", action="store_true", help="include the manually reviewed writing report")
    group.add_argument("--in-place", action="store_true", help="prepare this workspace, commit and push to main")
    args = parser.parse_args()
    if args.in_place:
        DEST = Path.cwd().resolve()
        attach_workspace()
        return
    if DEST == Path.cwd().resolve():
        raise SystemExit("Use --in-place to publish directly from the recovered folder.")
    if Path(git("rev-parse", "--show-toplevel")).resolve() != DEST or git("branch", "--show-current") != "main":
        raise SystemExit("Use a separate clone on main.")
    check_origin()
    if args.push:
        publish()
    else:
        preview(Path.cwd().resolve(), args.include_pdf)


if __name__ == "__main__":
    main()
