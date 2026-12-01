"""Regenerate the checklist Count table from its item rows, without hand-entered totals."""
from pathlib import Path
import re


def regenerate(path: Path) -> str:
    text = path.read_text()
    groups = {}
    section = None
    for line in text.splitlines():
        heading = re.fullmatch(r"## ([A-Z])\. (.+)", line)
        if heading:
            section = heading.group(1)
            groups[section] = [heading.group(2), 0, 0, 0, 0, 0]
        if re.match(r"\| [A-Z]\d+ \|", line):
            cells = [c.strip() for c in line.strip("|").split("|")]
            state = cells[3]
            row = groups[section]
            row[1] += 1
            row[2 if state.startswith("Auto") else 3 if state.startswith("AI") else 4 if state.startswith(("Manual", "Switched off")) else 5] += 1
    lines = ["| Section | Checks | Auto now | AI (needs key) | Manual in tool | Not in tool, or only partly |",
             "|---|---|---|---|---|---|"]
    for key, (name, *numbers) in groups.items():
        lines.append(f"| {key} {name} | " + " | ".join(map(str, numbers)) + " |")
    total = [sum(row[n] for row in groups.values()) for n in range(1, 6)]
    lines.append("| **Total** | " + " | ".join(f"**{n}**" for n in total) + " |")
    start = text.index("| Section | Checks | Auto now |")
    end = text.index("\n\n", start)
    path.write_text(text[:start] + "\n".join(lines) + text[end:])
    return lines[-1]


if __name__ == "__main__":
    print(regenerate(Path(__file__).resolve().parents[1] / "docs/dpr-review-checklist.md"))
