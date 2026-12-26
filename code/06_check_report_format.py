"""Check the static GitHub report rules. Browser rendering is checked separately."""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "report" / "report.md"
text = REPORT.read_text(encoding="utf-8")
lines = text.splitlines()


def cells(line):
    return [x.strip() for x in re.split(r"(?<!\\)\|", line.strip()[1:-1])]


tables = []
for i, line in enumerate(lines[:-1]):
    if line.startswith("|") and re.fullmatch(r"\|[\s:\-|]+\|", lines[i+1]):
        header = cells(line)
        align = cells(lines[i+1])
        assert len(header) == len(align) <= 6, f"table columns at line {i+1}"
        prev = i - 1
        while prev >= 0 and not lines[prev].strip():
            prev -= 1
        match = re.match(r"\*\*표 (\d+)\.\*\* .+", lines[prev])
        assert match, f"missing table title at line {i+1}"
        tables.append(int(match.group(1)))
        j = i + 2
        while j < len(lines) and lines[j].startswith("|"):
            assert len(cells(lines[j])) == len(header), f"broken row at line {j+1}"
            j += 1

assert tables == list(range(1, len(tables)+1)), "table numbers out of order"
assert len(tables) >= 60
assert text.count("<details>") == text.count("</details>"), "unbalanced collapsible tables"

figures = []
for i, line in enumerate(lines):
    if not line.startswith("<img "):
        continue
    match = re.search(r'src="(\.\./figures/(fig\d+[a-zA-Z0-9_]*\.png))"', line)
    assert match and 'width="800"' in line and 'alt="' in line, f"figure markup at {i+1}"
    assert (REPORT.parent / match.group(1)).is_file(), match.group(2)
    j = i + 1
    while j < len(lines) and not lines[j].strip():
        j += 1
    assert re.match(r"\*\*그림 \d+(?:-\d+)?\.\*\* .+", lines[j]), f"figure caption at {j+1}"
    figures.append(match.group(2))
assert len(figures) == len(set(figures)) == 17

csv_links = re.findall(r"\]\((\.\./data/processed/report_tables/table_\d+\.csv)\)", text)
assert len(csv_links) == len(set(csv_links)) >= 10
for link in csv_links:
    file = REPORT.parent / link
    with file.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    assert len(rows) >= 2 and all(len(row) == len(rows[0]) for row in rows), str(file)

assert len(re.findall(r"^\$\$$", text, re.M)) % 2 == 0
assert "\\operatorname" not in text and "^*" not in text
assert not re.search(r"\\(?:lbrace|rbrace)[A-Za-z]", text)
non_block = re.sub(r"^\$\$\n.*?^\$\$$", "", text, flags=re.M | re.S)
# Inline formulas use GitHub's dollar-backtick form to avoid adjacent Korean text issues.
assert "$" not in re.sub(r"\$`[^`\n]+`\$", "", non_block)
print(f"PASS {len(tables)} sequential table captions, <=6 columns, valid rows")
print(f"PASS {len(figures)} relative PNG links/captions, {len(csv_links)} full table CSV links")
display_count = len(re.findall(r"^\$\$$", text, re.M)) // 2
print(f"PASS {display_count} display formulas; inline math delimiters; details tags")
