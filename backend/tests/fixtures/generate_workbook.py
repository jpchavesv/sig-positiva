from __future__ import annotations

import argparse
from pathlib import Path

from tests.workbook_factory import synthetic_workbook


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_bytes(synthetic_workbook(include_missing_warnings=True))


if __name__ == "__main__":
    main()
