"""Writes runtime/native/b200customevents/b200moreevents_data.inc from src/vf2_more_events.py (More Events' 40 events
as Custom Events' own structures, every text marked TRN for the patch-strings list).

    python runtime/tools/gen_vf2_more_events.py           says whether the file is up to date (exit 1 when not)
    python runtime/tools/gen_vf2_more_events.py --write   writes it
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
import vf2_more_events as me  # noqa: E402

OUT = ROOT / me.NATIVE_INC


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    text = me.native_table()
    if args.write:
        OUT.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {OUT}: {len(me.events_for())} events")
        return 0
    same = OUT.is_file() and OUT.read_text(encoding="utf-8") == text
    print("up to date" if same else "OUT OF DATE")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
