#!/usr/bin/env python3
"""Cross-repo issue board for the repos listed in board.json.

    python3 scripts/board.py snapshot          write board.md from open issues
    python3 scripts/board.py labels            show the labels each repo is missing
    python3 scripts/board.py labels --apply    create or update them

Needs the GitHub CLI (gh), logged in with read access to the repos. Uses only
the REST API and the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
NO_RESPONSE = "_No response_"

# repo#12, owner/repo#12 or #12 (same repo); not part of a path or a word.
REF_RE = re.compile(r"(?<![\w/.-])(?:([\w.-]+)/)?([\w.-]+)?#(\d+)\b")
URL_RE = re.compile(r"github\.com/([\w.-]+)/([\w.-]+)/(?:issues|pull)/(\d+)")
HEADING_RE = re.compile(r"^#{2,4}\s+(.+?)\s*$")

Ref = tuple  # (owner, repo, number); owner and repo lower-case


class GhError(RuntimeError):
    pass


# --- config -----------------------------------------------------------------


def load_config(path: Path) -> dict:
    try:
        cfg = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot read {path}: {exc}")
    for key in ("owner", "snapshot", "repos", "phases", "weights", "priorities", "labels"):
        if key not in cfg:
            raise SystemExit(f"{path}: missing key '{key}'")
    for key in ("triage", "in_progress", "blocked", "weight", "priority", "phase"):
        if key not in cfg["labels"]:
            raise SystemExit(f"{path}: labels: missing key '{key}'")
    cfg["_path"] = path
    return cfg


def wanted_labels(cfg: dict) -> list[dict]:
    """The full label set every repo on the board should have."""
    lab = cfg["labels"]

    def one(spec: dict, name: str) -> dict:
        return {"name": name, "color": spec["color"], "description": spec.get("description", "")}

    out = [one(lab[k], lab[k]["name"]) for k in ("triage", "in_progress", "blocked")]
    out += [one(lab["weight"], f"{lab['weight']['prefix']}{w}") for w in cfg["weights"]]
    out += [one(lab["priority"], f"{lab['priority']['prefix']}{p}") for p in cfg["priorities"]]
    out += [one(lab["phase"], f"{lab['phase']['prefix']}{ph['id']} {ph['name']}") for ph in cfg["phases"]]
    return out


# --- parsing one issue --------------------------------------------------------


def sections(body: str) -> dict[str, str]:
    """Issue-form sections: '### Heading' and the text under it, keyed lower-case."""
    out: dict[str, str] = {}
    current, buf = None, []
    for line in body.splitlines():
        m = HEADING_RE.match(line)
        if m:
            if current is not None:
                out[current] = "\n".join(buf).strip()
            current, buf = m.group(1).strip().lower(), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        out[current] = "\n".join(buf).strip()
    return {k: v for k, v in out.items() if v and v != NO_RESPONSE}


def field_lines(body: str, name: str) -> list[str]:
    """Values of 'Name: value' lines, also as '- Name: value' or '**Name:** value'."""
    pattern = rf"^\s*(?:[-*]\s+)?(?:\*\*)?{re.escape(name)}(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.+?)\s*$"
    return re.findall(pattern, body, re.IGNORECASE | re.MULTILINE)


def field_value(body: str, secs: dict[str, str], name: str) -> str | None:
    if secs.get(name.lower()):
        return secs[name.lower()]
    found = field_lines(body, name)
    return found[0] if found else None


def label_value(labels: list[str], prefix: str) -> str | None:
    for name in labels:
        if name.lower().startswith(prefix.lower()):
            return name[len(prefix):].strip()
    return None


def first_int(text: str | None) -> int | None:
    m = re.search(r"\d+", text or "")
    return int(m.group()) if m else None


def parse_refs(text: str, owner: str, repo: str) -> list[Ref]:
    refs: list[Ref] = []
    for o, r, n in URL_RE.findall(text):
        refs.append((o.lower(), r.lower(), int(n)))
    for o, r, n in REF_RE.findall(URL_RE.sub(" ", text)):
        refs.append(((o or owner).lower(), (r or repo).lower(), int(n)))
    return list(dict.fromkeys(refs))


@dataclass
class Issue:
    owner: str
    repo: str
    number: int
    title: str
    url: str
    author: str = ""
    labels: list[str] = field(default_factory=list)
    assignees: list[str] = field(default_factory=list)
    is_pr: bool = False
    draft: bool = False
    weight: int | None = None
    weight_raw: str | None = None
    sizing: str | None = None
    priority: str | None = None
    phase: int | None = None
    blocked_by: list[Ref] = field(default_factory=list)

    @property
    def key(self) -> Ref:
        return (self.owner.lower(), self.repo.lower(), self.number)

    def has_label(self, name: str) -> bool:
        return name.lower() in (n.lower() for n in self.labels)


def issue_from_api(item: dict, owner: str, repo: str, cfg: dict) -> Issue:
    lab = cfg["labels"]
    body = item.get("body") or ""
    secs = sections(body)
    labels = [x["name"] for x in item.get("labels", [])]

    weight_raw = label_value(labels, lab["weight"]["prefix"]) or field_value(body, secs, "Weight")
    weight = first_int(weight_raw)
    if weight not in cfg["weights"]:
        weight = None

    prio_raw = label_value(labels, lab["priority"]["prefix"]) or field_value(body, secs, "Priority") or ""
    m = re.search(r"\bP\d\b", prio_raw, re.IGNORECASE)
    priority = m.group().upper() if m and m.group().upper() in cfg["priorities"] else None

    phase = first_int(label_value(labels, lab["phase"]["prefix"]) or field_value(body, secs, "Phase"))

    blocked_text = "\n".join([secs.get("blocked by", "")] + field_lines(body, "Blocked by"))

    return Issue(
        owner=owner,
        repo=repo,
        number=item["number"],
        title=item.get("title", "").strip(),
        url=item.get("html_url", ""),
        author=(item.get("user") or {}).get("login", ""),
        labels=labels,
        assignees=[a["login"] for a in item.get("assignees") or []],
        is_pr="pull_request" in item,
        draft=bool(item.get("draft")),
        weight=weight,
        weight_raw=weight_raw,
        sizing=field_value(body, secs, "Sizing"),
        priority=priority,
        phase=phase,
        blocked_by=parse_refs(blocked_text, owner, repo),
    )


# --- the board ----------------------------------------------------------------


@dataclass
class Entry:
    issue: Issue
    blockers: list[str] = field(default_factory=list)
    unblocks: int = 0
    problems: list[str] = field(default_factory=list)


@dataclass
class Board:
    ready: list[Entry] = field(default_factory=list)
    in_progress: list[Entry] = field(default_factory=list)
    blocked: list[Entry] = field(default_factory=list)
    quarantine: list[Entry] = field(default_factory=list)
    triage: list[Entry] = field(default_factory=list)
    pulls: list[Issue] = field(default_factory=list)
    unreachable: dict[str, str] = field(default_factory=dict)
    generated: str = ""


def ref_text(ref: Ref, owner: str) -> str:
    o, r, n = ref
    return f"{r}#{n}" if o == owner.lower() else f"{o}/{r}#{n}"


def classify(issues: list[Issue], cfg: dict, reachable: set[str], unreachable: dict[str, str]) -> Board:
    """Sort open issues into board columns. `reachable` holds lower-case 'owner/repo' names."""
    lab = cfg["labels"]
    owner = cfg["owner"]
    board = Board(unreachable=dict(unreachable))
    tasks = [i for i in issues if not i.is_pr]
    board.pulls = [i for i in issues if i.is_pr]
    open_by_key = {i.key: i for i in tasks}

    open_blockers: dict[Ref, list[str]] = {}
    unblocks: dict[Ref, int] = {}
    for i in tasks:
        found = []
        for ref in i.blocked_by:
            if ref == i.key:
                continue
            if ref in open_by_key:
                found.append(ref_text(ref, owner))
                unblocks[ref] = unblocks.get(ref, 0) + 1
            elif f"{ref[0]}/{ref[1]}" not in reachable:
                found.append(ref_text(ref, owner) + " (cannot check)")
            # otherwise it is closed or does not exist: not blocking
        open_blockers[i.key] = found

    for i in tasks:
        e = Entry(i, blockers=open_blockers[i.key], unblocks=unblocks.get(i.key, 0))
        if i.weight is None:
            e.problems.append(f"weight '{i.weight_raw}' is not one of {cfg['weights']}" if i.weight_raw else "no weight")
        if not i.sizing:
            e.problems.append("no Sizing line")

        if i.has_label(lab["triage"]["name"]):
            board.triage.append(e)
        elif i.assignees or i.has_label(lab["in_progress"]["name"]):
            board.in_progress.append(e)
        elif e.problems:
            board.quarantine.append(e)
        elif e.blockers or i.has_label(lab["blocked"]["name"]):
            if not e.blockers:
                e.blockers = [f"label '{lab['blocked']['name']}'"]
            board.blocked.append(e)
        else:
            board.ready.append(e)

    order = {r["name"].lower(): n for n, r in enumerate(cfg["repos"])}
    prio = {p: n for n, p in enumerate(cfg["priorities"])}

    def sort_key(e: Entry):
        i = e.issue
        return (prio.get(i.priority, 99), i.phase or 99, -e.unblocks, order.get(i.repo.lower(), 99), i.number)

    for col in (board.ready, board.in_progress, board.blocked, board.quarantine, board.triage):
        col.sort(key=sort_key)
    board.pulls.sort(key=lambda i: (order.get(i.repo.lower(), 99), i.number))
    return board


# --- markdown -----------------------------------------------------------------


def link(i: Issue, owner: str) -> str:
    return f"[{ref_text(i.key, owner)}]({i.url})"


def facts(i: Issue) -> str:
    bits = []
    if i.weight:
        bits.append(f"w{i.weight}")
    if i.priority:
        bits.append(i.priority)
    if i.phase:
        bits.append(f"phase {i.phase}")
    return " ".join(bits)


def line(e: Entry, owner: str, extra: str = "") -> str:
    i = e.issue
    tail = " · ".join(x for x in (facts(i), extra) if x)
    return f"- {link(i, owner)} {i.title}" + (f" — {tail}" if tail else "")


def render(board: Board, cfg: dict) -> str:
    owner = cfg["owner"]
    tri = cfg["labels"]["triage"]["name"]
    out = [
        "# Board snapshot",
        "",
        f"> Generated by `python3 scripts/board.py snapshot` at **{board.generated}**. Never edit it by hand.",
        "",
        f"ready={len(board.ready)} in_progress={len(board.in_progress)} blocked={len(board.blocked)} "
        f"quarantine={len(board.quarantine)} triage={len(board.triage)} open_prs={len(board.pulls)} "
        f"unreachable={len(board.unreachable)}",
        "",
    ]

    def column(title: str, entries: list, fmt) -> None:
        out.extend([f"## {title} ({len(entries)})", ""])
        out.extend([fmt(x) for x in entries] or ["_(none)_"])
        out.append("")

    column(
        "Ready: triaged, sized, nothing open blocks it. Take from the top",
        board.ready,
        lambda e: line(e, owner, f"unblocks {e.unblocks}" if e.unblocks else ""),
    )
    column(
        "In progress: assigned or labelled",
        board.in_progress,
        lambda e: line(e, owner, ", ".join("@" + a for a in e.issue.assignees) or "no assignee"),
    )
    column(
        "Blocked",
        board.blocked,
        lambda e: line(e, owner, "blocked by " + ", ".join(e.blockers)),
    )
    column(
        "Sizing quarantine: add a weight (2, 3 or 5) and a Sizing line before working it",
        board.quarantine,
        lambda e: line(e, owner, "; ".join(e.problems)),
    )
    column(
        f"Triage: a person removes '{tri}' to put it on the board",
        board.triage,
        lambda e: line(e, owner),
    )
    column(
        "Open pull requests",
        board.pulls,
        lambda i: f"- {link(i, owner)} {i.title} — @{i.author}" + (" (draft)" if i.draft else ""),
    )

    names = {ph["id"]: ph["name"] for ph in cfg["phases"]}
    rows = []
    for pid in list(names) + [None]:
        counts = []
        for col in (board.ready, board.in_progress, board.blocked, board.quarantine, board.triage):
            counts.append(sum(1 for e in col if (e.issue.phase if e.issue.phase in names else None) == pid))
        if sum(counts):
            label = f"{pid} {names[pid]}" if pid in names else "no phase"
            rows.append(f"| {label} | {sum(counts)} | " + " | ".join(map(str, counts)) + " |")
    out += ["## By phase", ""]
    if rows:
        out += ["| Phase | Open | Ready | In progress | Blocked | Quarantine | Triage |", "|---|---|---|---|---|---|---|"]
        out += rows
    else:
        out.append("_(no open issues)_")
    out.append("")

    if board.unreachable:
        out += [f"## Not reachable ({len(board.unreachable)})", ""]
        out += [f"- `{name}`: {why}" for name, why in board.unreachable.items()]
        out += [
            "",
            "Each repo needs to exist, and `gh` needs read access to it. In a Claude cloud session, "
            "the Claude GitHub App must be installed on the repo and the repo attached to the session.",
            "",
        ]
    return "\n".join(out)


# --- GitHub -------------------------------------------------------------------


def gh(args: list[str]) -> object:
    try:
        proc = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise SystemExit("gh (the GitHub CLI) is not installed")
    if proc.returncode != 0:
        lines = [x.strip() for x in (proc.stderr or proc.stdout).splitlines() if x.strip()]
        msg = (lines[-1] if lines else f"gh exited {proc.returncode}").removeprefix("gh: ")
        code = re.search(r"\(HTTP \d+\)\s*$", msg)
        short = re.split(r"(?<=[.!?])\s", msg, maxsplit=1)[0].rstrip(".")
        if code and code.group().strip() not in short:
            short += " " + code.group().strip()
        raise GhError(short[:200])
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def paged(path: str) -> list[dict]:
    """GET every page. Pages by hand: `gh api --paginate` can stop after one."""
    sep = "&" if "?" in path else "?"
    items, page = [], 1
    while True:
        batch = gh([f"{path}{sep}per_page=100&page={page}"]) or []
        items.extend(batch)
        if len(batch) < 100:
            return items
        page += 1


def snapshot(cfg: dict) -> Board:
    owner = cfg["owner"]
    issues, reachable, unreachable = [], set(), {}
    for spec in cfg["repos"]:
        name = spec["name"]
        try:
            items = paged(f"repos/{owner}/{name}/issues?state=open")
        except GhError as exc:
            unreachable[name] = str(exc)
            continue
        reachable.add(f"{owner}/{name}".lower())
        issues += [issue_from_api(x, owner, name, cfg) for x in items]
    board = classify(issues, cfg, reachable, unreachable)
    board.generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return board


def sync_labels(cfg: dict, apply: bool) -> int:
    owner, want, failed = cfg["owner"], wanted_labels(cfg), 0
    for spec in cfg["repos"]:
        name = spec["name"]
        try:
            have = {x["name"].lower(): x for x in paged(f"repos/{owner}/{name}/labels")}
        except GhError as exc:
            print(f"{name}: not reachable: {exc}")
            continue
        changes = []
        for w in want:
            h = have.get(w["name"].lower())
            if h is None:
                changes.append(("create", w, None))
            elif h["color"].lower() != w["color"].lower() or (h.get("description") or "") != w["description"]:
                changes.append(("update", w, h["name"]))
        if not changes:
            print(f"{name}: labels up to date")
            continue
        for action, w, current in changes:
            print(f"{name}: {action} '{w['name']}'" + ("" if apply else "  (dry run)"))
            if not apply:
                continue
            fields = ["-f", f"color={w['color']}", "-f", f"description={w['description']}"]
            try:
                if action == "create":
                    gh(["-X", "POST", f"repos/{owner}/{name}/labels", "-f", f"name={w['name']}", *fields])
                else:
                    gh(["-X", "PATCH", f"repos/{owner}/{name}/labels/{quote(current, safe='')}", *fields])
            except GhError as exc:
                failed += 1
                print(f"{name}: failed: {exc}")
    if not apply:
        print("Dry run. Run again with --apply to make these changes.")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=ROOT / "board.json", help="default: board.json in the repo root")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("snapshot", help="write the board snapshot from open issues")
    lp = sub.add_parser("labels", help="check the board labels in every repo")
    lp.add_argument("--apply", action="store_true", help="create or update missing labels")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    if args.cmd == "labels":
        return sync_labels(cfg, args.apply)

    board = snapshot(cfg)
    target = args.config.parent / cfg["snapshot"]
    target.write_text(render(board, cfg))
    print(
        f"wrote {target}  (ready={len(board.ready)} in_progress={len(board.in_progress)} "
        f"blocked={len(board.blocked)} quarantine={len(board.quarantine)} triage={len(board.triage)} "
        f"open_prs={len(board.pulls)} unreachable={len(board.unreachable)})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
