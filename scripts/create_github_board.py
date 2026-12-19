"""Create the sprint milestones and issues on GitHub from docs/backlog.json (uses the gh CLI).

    python scripts/create_github_board.py OWNER/privacylens

Then create the board (Projects needs the gh CLI logged in with the 'project' scope):
    gh project create --owner OWNER --title "PrivacyLens"
and add the issues to it from the repo's Issues page, or with `gh project item-add`.
Columns: Backlog, Sprint, In progress, In review, Done.
"""

import json
import subprocess
import sys
from pathlib import Path


def gh(*args: str) -> dict:
    out = subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True).stdout
    return json.loads(out) if out.strip() else {}


def main(repo: str) -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "docs" / "backlog.json").read_text())
    existing = {m["title"]: m["number"] for m in gh(f"repos/{repo}/milestones?state=all&per_page=100")}
    numbers = []
    for m in data["milestones"]:
        if m["title"] not in existing:
            existing[m["title"]] = gh(f"repos/{repo}/milestones", "-f", f"title={m['title']}",
                                      "-f", f"description={m['description']}")["number"]
        numbers.append(existing[m["title"]])
    for issue in data["issues"]:
        body = f"**User story:** {issue['story']}\n\n**Acceptance criteria**\n" + "\n".join(
            f"- [{'x' if issue['done'] else ' '}] {a}" for a in issue["ac"])
        created = gh(f"repos/{repo}/issues", "-f", f"title={issue['title']}", "-f", f"body={body}",
                     "-F", f"milestone={numbers[issue['m']]}")
        if issue["done"]:
            gh("-X", "PATCH", f"repos/{repo}/issues/{created['number']}", "-f", "state=closed")
        print(f"#{created['number']} {issue['title']} ({'closed' if issue['done'] else 'open'})")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
