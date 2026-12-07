"""Run the four server-based analyses for the expanded pharmaceutical universe."""

from pathlib import Path
from shutil import copy2
from subprocess import PIPE, STDOUT, Popen
from sys import executable
from tempfile import mkdtemp

from analyze_pharma20_official_events import BASE, read


HERE = Path(__file__).resolve().parent


def main():
    calendar = HERE / "pharma_sector_calendar.csv"
    stocks = len({r["code"] for r in read(calendar)})
    folder = Path(mkdtemp(prefix="pharma_sector_research_", dir=BASE))
    extra = ["--expected-stocks", str(stocks)]
    jobs = [
        (1, "analyze_pharma_sector_margins.py", []),
        (2, "analyze_pharma20_official_events.py", extra),
        (3, "analyze_pharma20_forecasts.py", []),
        (4, "analyze_pharma20_debt.py", extra),
    ]
    failures = []
    for question, script, flags in jobs:
        print(f"Research {question} | {stocks} sector stocks", flush=True)
        command = [executable, "-B", str(HERE / script), "--calendar", str(calendar), *flags]
        last = ""
        with (folder / f"q{question}_log.txt").open("w", encoding="utf-8") as log:
            with Popen(command, stdout=PIPE, stderr=STDOUT, text=True, encoding="utf-8", errors="replace") as process:
                for line in process.stdout:
                    log.write(line)
                    print(line, end="", flush=True)
                    if line.strip():
                        last = line.strip()
                result = process.wait()
        if result or not last or not Path(last).is_dir():
            failures.append(question)
            continue
        target = folder / f"q{question}"
        target.mkdir()
        for artifact in Path(last).iterdir():
            if artifact.is_file() and artifact.suffix in {".html", ".csv"}:
                copy2(artifact, target / artifact.name)
    for name in ("pharma_sector_low_pbr_results.csv", "pharma_sector_low_pbr.html"):
        source = HERE / name
        if source.is_file():
            copy2(source, folder / name)
    print("Output:", folder)
    if failures:
        raise SystemExit("Failed questions (see logs): " + ", ".join(map(str, failures)))


if __name__ == "__main__":
    main()
