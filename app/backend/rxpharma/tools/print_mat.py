"""Write the printable marker mat to a file.

    python -m rxpharma.tools.print_mat a4-6 mat-a4.pdf
    python -m rxpharma.tools.print_mat a3-20 mat-a3.pdf --dpi 300

Print it at 100% / "Actual size" (not "Fit to page"), then check the 100 mm bar
on the sheet with a ruler. The same files are served by the PC at
/station/mat-layouts/<name>.pdf and linked from Settings > Phones.
"""
from __future__ import annotations

import argparse
import sys

from ..contexts.receiving.mat import LAYOUTS, mat_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("layout", choices=sorted(LAYOUTS))
    parser.add_argument("output", help="file to write; .pdf or .png")
    parser.add_argument("--dpi", type=int, default=300)
    args = parser.parse_args(argv)
    fmt = "png" if args.output.lower().endswith(".png") else "pdf"
    with open(args.output, "wb") as f:
        f.write(mat_file(LAYOUTS[args.layout], fmt, args.dpi))
    layout = LAYOUTS[args.layout]
    print(f"Wrote {args.output}: {layout.label}, {layout.width_mm:.0f} x {layout.height_mm:.0f} mm. "
          "Print at 100% and check the 100 mm bar.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
