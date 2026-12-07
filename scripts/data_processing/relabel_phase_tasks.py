#!/usr/bin/env python
"""Relabel task_index per episode based on a cyclic phase pattern.

The bimanual towel-folding recording records 4 episodes per cycle inside a
single ``lerobot-record`` call, all sharing one placeholder ``--single_task``.
This script rewrites the per-episode task labelling so that

    episode_index % 4  ->  phase index 0..3

It updates:
    * meta/tasks.parquet          (4 phase strings, task_index 0..3)
    * data/chunk-*/file-*.parquet (rewrites task_index column)
    * meta/episodes/chunk-*/file-*.parquet
        - tasks field (list of one string)
        - stats/task_index/* fields (min/max/mean/std/q01/q10/q50/q90/q99)
    * meta/info.json              (total_tasks = 4)

Re-running is safe: the rewrites are deterministic from episode_index.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


PHASE_TASKS = [
    "bring a towel from the pile and place it on the table",
    "arrange the towel on the table",
    "fold the towel",
    "place the folded towel into the box",
]
N_PHASES = len(PHASE_TASKS)

TASK_STAT_KEYS = ("min", "max", "mean", "std", "q01", "q10", "q50", "q90", "q99")


def rewrite_tasks_parquet(meta_dir: Path) -> None:
    tasks_path = meta_dir / "tasks.parquet"
    df = pd.DataFrame({"task_index": list(range(N_PHASES))}, index=PHASE_TASKS)
    df.index.name = None
    df.to_parquet(tasks_path)
    print(f"[meta] wrote {tasks_path.name} with {N_PHASES} phase tasks")


def rewrite_data_parquets(data_dir: Path) -> int:
    """Rewrite task_index column in every per-episode data parquet."""
    total = 0
    for f in sorted(data_dir.glob("chunk-*/file-*.parquet")):
        df = pd.read_parquet(f)
        if "task_index" not in df.columns or "episode_index" not in df.columns:
            print(f"[skip] {f.relative_to(data_dir.parent)}: missing required columns")
            continue
        new_task_index = (df["episode_index"].astype(np.int64) % N_PHASES).astype(
            df["task_index"].dtype
        )
        df["task_index"] = new_task_index
        df.to_parquet(f, index=False)
        eps = sorted(df["episode_index"].unique().tolist())
        print(f"[data] {f.relative_to(data_dir.parent)}: eps={eps}  rows={len(df)}")
        total += len(df)
    return total


def rewrite_episodes_meta(episodes_dir: Path) -> int:
    """Rewrite tasks field and stats/task_index/* per episode."""
    total = 0
    for f in sorted(episodes_dir.glob("chunk-*/file-*.parquet")):
        df = pd.read_parquet(f)
        phases = (df["episode_index"].astype(np.int64) % N_PHASES).tolist()

        # Rebuild tasks column as object column of 1-element Python lists.
        df["tasks"] = pd.Series(
            [[PHASE_TASKS[p]] for p in phases], index=df.index, dtype=object
        )

        for key in TASK_STAT_KEYS:
            col = f"stats/task_index/{key}"
            if col not in df.columns:
                continue
            if key == "std":
                vals = [np.array([0.0]) for _ in phases]
            else:
                vals = [np.array([float(p)]) for p in phases]
            df[col] = pd.Series(vals, index=df.index, dtype=object)

        df.to_parquet(f, index=False)
        print(f"[meta] {f.relative_to(episodes_dir.parent.parent)} relabeled ({len(df)} eps)")
        total += len(df)
    return total


def update_info(meta_dir: Path, total_episodes: int) -> None:
    info_path = meta_dir / "info.json"
    info = json.loads(info_path.read_text())
    info["total_tasks"] = N_PHASES
    info_path.write_text(json.dumps(info, indent=4))
    print(f"[meta] info.json: total_tasks set to {N_PHASES}")


def verify(root: Path) -> None:
    print("\n=== verification ===")
    print("tasks.parquet:")
    tasks_df = pd.read_parquet(root / "meta/tasks.parquet")
    print(tasks_df.reset_index().to_string(index=False))

    print("\nper-episode mapping:")
    for f in sorted((root / "meta/episodes").glob("chunk-*/file-*.parquet")):
        df = pd.read_parquet(f)
        for _, row in df.iterrows():
            ep = int(row["episode_index"])
            text = row["tasks"][0] if len(row["tasks"]) > 0 else "<empty>"
            print(f"  ep {ep:>3d}: phase={ep % N_PHASES}  task={text!r}")


def relabel(root: Path) -> None:
    meta_dir = root / "meta"
    data_dir = root / "data"
    eps_dir = meta_dir / "episodes"
    for d in (meta_dir, data_dir, eps_dir):
        if not d.is_dir():
            raise SystemExit(f"missing directory: {d}")

    rewrite_tasks_parquet(meta_dir)
    n_data = rewrite_data_parquets(data_dir)
    n_meta = rewrite_episodes_meta(eps_dir)
    update_info(meta_dir, n_meta)
    print(f"\n[summary] relabeled {n_meta} episodes  ({n_data} frames total)")

    verify(root)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_root", type=str,
                        help="Path to the LeRobot v3.0 dataset root (contains meta/, data/, videos/)")
    args = parser.parse_args()
    relabel(Path(args.dataset_root))


if __name__ == "__main__":
    main()
