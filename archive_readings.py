"""Archive valid station observations by month; enable only after permission."""

import argparse
import sys
from pathlib import Path

import pandas as pd

from data_sources import PT, STATIONS, combine_observations, hydro


def collect(root):
    """Replace each monthly file after a complete write and report failures by station."""
    failures = []
    for station in STATIONS:
        try:
            df = hydro(station).dropna(subset=["value"])
            df = df[df.time <= pd.Timestamp.now(tz=PT) + pd.Timedelta(minutes=5)]
            if df.empty:
                raise ValueError("No valid readings")
            for month, group in df.groupby(df.time.dt.strftime("%Y-%m")):
                path = root / station / (month + ".csv")
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists():
                    old = pd.read_csv(path)
                    old["time"] = pd.to_datetime(old.time, utc=True).dt.tz_convert(PT)
                    old["value"] = pd.to_numeric(old.value, errors="coerce")
                    group = combine_observations(old, group)
                group = group[["time", "value"]].sort_values("time")
                tmp = path.with_suffix(".tmp")
                group.to_csv(tmp, index=False)
                tmp.replace(path)
                print(f"{station} {month}: {len(group)} archived readings")
        # Keep successful files from the other stations and report a failing run.
        except Exception as exc:  # noqa: BLE001
            failures.append(station)
            print(f"{station}: {exc}", file=sys.stderr)
    return failures


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path("history"))
    p.add_argument("--permission-confirmed", action="store_true")
    args = p.parse_args()
    if not args.permission_confirmed:
        p.error("Confirm permission to archive and redistribute before running.")
    failures = collect(args.root)
    if failures:
        print("Failed stations: " + ", ".join(failures), file=sys.stderr)
        sys.exit(1)
