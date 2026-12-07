"""Tests for board.py. Run: python3 -m unittest discover -s scripts -v"""

import json
import unittest
from pathlib import Path

import board

CFG = board.load_config(Path(__file__).resolve().parent.parent / "board.json")
OWNER = CFG["owner"]

FORM_BODY = """### What

Run Keycloak behind Caddy.

### Done when

- [ ] login works

### Weight

3

### Sizing

Compose service plus realm import.

### Priority

P1

### Phase

1 shared services

### Blocked by

infra-terraform#3, #5
"""


def item(number, title="t", body="", labels=(), assignees=(), pr=False):
    out = {
        "number": number,
        "title": title,
        "body": body,
        "html_url": f"https://github.com/{OWNER}/x/issues/{number}",
        "user": {"login": "someone"},
        "labels": [{"name": n} for n in labels],
        "assignees": [{"login": a} for a in assignees],
    }
    if pr:
        out["pull_request"] = {}
    return out


def issue(number, repo="platform-shared-services", **kw):
    return board.issue_from_api(item(number, **kw), OWNER, repo, CFG)


SIZED = "Weight: 3\nSizing: one service"


class ParseTest(unittest.TestCase):
    def test_issue_form_body(self):
        i = issue(1, body=FORM_BODY)
        self.assertEqual(i.weight, 3)
        self.assertEqual(i.sizing, "Compose service plus realm import.")
        self.assertEqual(i.priority, "P1")
        self.assertEqual(i.phase, 1)
        self.assertEqual(
            i.blocked_by,
            [(OWNER.lower(), "infra-terraform", 3), (OWNER.lower(), "platform-shared-services", 5)],
        )

    def test_plain_lines(self):
        i = issue(2, body="- Weight: 5\n**Sizing:** big\nPhase: 2\nBlocked by: other/repo#9")
        self.assertEqual((i.weight, i.sizing, i.phase), (5, "big", 2))
        self.assertEqual(i.blocked_by, [("other", "repo", 9)])

    def test_labels_win_over_body(self):
        i = issue(3, body=FORM_BODY, labels=["weight: 5", "priority: P2", "phase: 4 jupyterhub"])
        self.assertEqual((i.weight, i.priority, i.phase), (5, "P2", 4))

    def test_weight_outside_scale_is_ignored(self):
        i = issue(4, body="Weight: 8\nSizing: x")
        self.assertIsNone(i.weight)
        self.assertEqual(i.weight_raw, "8")

    def test_no_response_sections_are_empty(self):
        i = issue(5, body="### Priority\n\n_No response_\n\n### Blocked by\n\n_No response_")
        self.assertIsNone(i.priority)
        self.assertEqual(i.blocked_by, [])

    def test_refs(self):
        refs = board.parse_refs(
            "see https://github.com/a/b/issues/7 and docs#2, a/c#3, #4; ### heading", "o", "r"
        )
        self.assertEqual(refs, [("a", "b", 7), ("o", "docs", 2), ("a", "c", 3), ("o", "r", 4)])

    def test_null_body(self):
        raw = item(6)
        raw["body"] = None
        self.assertIsNone(board.issue_from_api(raw, OWNER, "docs", CFG).weight)


class ClassifyTest(unittest.TestCase):
    REACH = {f"{OWNER}/platform-shared-services".lower(), f"{OWNER}/infra-terraform".lower()}

    def run_board(self, issues):
        return board.classify(issues, CFG, self.REACH, {})

    def numbers(self, col):
        return [e.issue.number for e in col]

    def test_columns(self):
        b = self.run_board(
            [
                issue(1, body=SIZED),
                issue(2, body=SIZED, labels=["needs triage"]),
                issue(3, body=SIZED, assignees=["me"]),
                issue(4, body="Weight: 3"),
                issue(5, body=SIZED + "\nBlocked by: #1"),
                issue(6, body=SIZED, labels=["status: blocked"]),
                issue(7, pr=True),
            ]
        )
        self.assertEqual(self.numbers(b.ready), [1])
        self.assertEqual(self.numbers(b.triage), [2])
        self.assertEqual(self.numbers(b.in_progress), [3])
        self.assertEqual(self.numbers(b.quarantine), [4])
        self.assertEqual(sorted(self.numbers(b.blocked)), [5, 6])
        self.assertEqual([i.number for i in b.pulls], [7])
        self.assertEqual(b.ready[0].unblocks, 1)
        self.assertEqual(b.quarantine[0].problems, ["no Sizing line"])

    def test_closed_blocker_does_not_block(self):
        # infra-terraform is reachable and #3 is not in the open set, so it is closed.
        b = self.run_board([issue(1, body=SIZED + "\nBlocked by: infra-terraform#3")])
        self.assertEqual(self.numbers(b.ready), [1])

    def test_unreachable_blocker_blocks(self):
        b = self.run_board([issue(1, body=SIZED + "\nBlocked by: docs#3")])
        self.assertEqual(b.blocked[0].blockers, ["docs#3 (cannot check)"])

    def test_ready_order(self):
        b = self.run_board(
            [
                issue(1, body=SIZED + "\nPriority: P3"),
                issue(2, body=SIZED + "\nPhase: 2"),
                issue(3, body=SIZED + "\nPriority: P1\nPhase: 5"),
                issue(4, body=SIZED + "\nPriority: P1\nPhase: 1"),
            ]
        )
        self.assertEqual(self.numbers(b.ready), [4, 3, 1, 2])


class RenderTest(unittest.TestCase):
    def test_render(self):
        b = board.classify([issue(1, body=SIZED + "\nPhase: 1")], CFG, set(), {"docs": "Not Found (HTTP 404)"})
        b.generated = "2026-01-01 00:00 UTC"
        text = board.render(b, CFG)
        self.assertIn("## Ready: triaged, sized, nothing open blocks it. Take from the top (1)", text)
        self.assertIn("| 1 shared services | 1 | 1 | 0 | 0 | 0 | 0 |", text)
        self.assertIn("- `docs`: Not Found (HTTP 404)", text)


class ConfigTest(unittest.TestCase):
    def test_labels(self):
        names = [x["name"] for x in board.wanted_labels(CFG)]
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("phase: 1 shared services", names)
        self.assertTrue(all(len(n) <= 50 for n in names))

    def test_issue_form_matches_config(self):
        form = (Path(__file__).resolve().parent.parent / ".github/ISSUE_TEMPLATE/task.yml").read_text()
        self.assertIn(f'labels: ["{CFG["labels"]["triage"]["name"]}"]', form)
        for ph in CFG["phases"]:
            self.assertIn(f"        - {ph['id']} {ph['name']}\n", form)
        self.assertIn("options: " + json.dumps([str(w) for w in CFG["weights"]]), form)
        self.assertIn("options: " + json.dumps(CFG["priorities"]), form)


if __name__ == "__main__":
    unittest.main()
