# .github

Organisation profile, shared issue form and the cross-repo board for AI Platform Lab.

| Path | What it is |
|---|---|
| `profile/README.md` | The org profile page on GitHub |
| `.github/ISSUE_TEMPLATE/task.yml` | The Task issue form. GitHub uses it in every org repo that has no issue templates of its own |
| `board.json` | Which repos are on the board, the build-order phases, weights, priorities and labels |
| `scripts/board.py` | Writes `board.md`, a snapshot of open issues across all repos, and syncs the labels |

## Board

Needs Python 3.9+ and the GitHub CLI (`gh`), logged in with read access to the repos.

```bash
python3 scripts/board.py snapshot          # writes board.md (git-ignored)
python3 scripts/board.py labels            # shows labels each repo is missing
python3 scripts/board.py labels --apply    # creates or updates them
```

`board.md` sorts every open issue into one column:

| Column | Rule |
|---|---|
| Triage | Has `needs triage`. New issues from the Task form start here. A person removes the label to accept the issue |
| In progress | Assigned, or labelled `status: in progress` |
| Sizing quarantine | No weight (2, 3 or 5) or no `Sizing:` line |
| Blocked | Labelled `status: blocked`, or its `Blocked by:` line names an open issue |
| Ready | Everything else. Sorted by priority, then phase, then how many issues it unblocks |

The weight, priority, phase and blockers come from labels (`weight: 3`, `priority: P1`, `phase: 2 cluster`) or from the issue body, either as Task form fields or as plain lines:

```text
Weight: 3
Sizing: one Compose service plus a realm import
Priority: P1
Phase: 1
Blocked by: infra-terraform#3, #5
```

`board.md` is not committed because this repo is public and the board lists issues from private repos.

## Licence

MIT
