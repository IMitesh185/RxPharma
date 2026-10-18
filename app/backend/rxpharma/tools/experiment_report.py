"""Print the strip-capture experiment report - run on the shop PC.

    python -m rxpharma.tools.experiment_report [--min-judged 100] [--csv out.csv]

Every way of capturing (phone and settings, strips per photo, light, the PC webcam,
the camera gun later) side by side, with the verdict against the bar a scanner has to
clear: right batch >= 99%, nothing wrong accepted without a person, a second aim on
under 10% of strips. Needs strips judged on the capture page first.
"""
from __future__ import annotations

import argparse
import csv
import os
import sys

from ..contexts.receiving.trials import StripTrialService
from ..kernel.db import Database

_COLUMNS = (
    ("source", "source"), ("deviceModel", "phone"), ("strategy", "strat"), ("torch", "torch"),
    ("stripsPerPhoto", "strips/photo"), ("lighting", "light"), ("strips", "n"), ("judged", "judged"),
    ("rightBatch", "right"), ("silentWrong", "silent wrong"), ("secondAim", "2nd aim"),
    ("medianMs", "median ms"), ("p90Ms", "p90 ms"), ("gate", "gate"),
)


def _cell(key: str, value) -> str:  # noqa: ANN001
    if key in ("rightBatch", "secondAim"):
        return f"{value * 100:.1f}%"
    return str(value if value not in ("", None) else "-")


def render(report: dict) -> str:
    rows = [[title for _, title in _COLUMNS]] + [[_cell(k, g[k]) for k, _ in _COLUMNS] for g in report["groups"]]
    widths = [max(len(r[i]) for r in rows) for i in range(len(_COLUMNS))]
    lines = ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows]
    lines.insert(1, "  ".join("-" * w for w in widths))
    bar = report["bar"]
    lines.append("")
    lines.append(f"Bar: right batch >= {bar['rightBatch']:.0%}, wrong accepted unseen = {bar['silentWrong']}, "
                 f"second aim < {bar['secondAim']:.0%}; needs {report['minJudged']}+ judged strips per way of capturing.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--min-judged", type=int, default=100)
    parser.add_argument("--csv", help="also write the report to this CSV file")
    args = parser.parse_args(argv)
    db = Database(os.environ.get("RXPHARMA_DB", "sqlite:///rxpharma.db"))
    db.create_all()
    report = StripTrialService(db, None).experiment(args.min_judged)
    if not report["groups"]:
        print("No strips with capture details yet. Scan in trial mode and judge them on the capture page.")
        return 1
    print(render(report))
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([key for key, _ in _COLUMNS])
            writer.writerows([[g[key] for key, _ in _COLUMNS] for g in report["groups"]])
    return 0


if __name__ == "__main__":
    sys.exit(main())
