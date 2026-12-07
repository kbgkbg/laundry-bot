"""Oversample phase-2 recovery episodes (491-504) by 3x.

Creates a copy of lbot_towel_fold_100_v2/ at lbot_towel_fold_100_v2_recovery3x/ with:
- All original 505 episodes (hardlinked to save space)
- 2 additional duplicates of episodes 491-504 (28 more eps)
- Total: 533 episodes

Original ep 491..504 stays at the same indices.
Copy #1: ep 505..518 (=duplicate of 491..504)
Copy #2: ep 519..532 (=duplicate of 491..504)
"""

from __future__ import annotations
import json
import os
import shutil
import subprocess
from pathlib import Path

import jsonlines
import pandas as pd

SRC = Path("/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2")
DST = Path("/home/ese/lbot_datasets/kbgkbg1/lbot_towel_fold_100_v2_recovery3x")

# Originals to duplicate
ORIG_EPS = list(range(491, 505))  # 14 episodes
NEW_RANGES = [(505, 519), (519, 533)]  # Two more copies → ep 505..518 and 519..532

VIDEO_KEYS = ["observation.images.head", "observation.images.left_wrist", "observation.images.right_wrist"]


def main() -> None:
    if DST.exists():
        raise SystemExit(f"Target already exists: {DST}. Remove first or pick different name.")

    # 1. Hardlink-copy entire src to dst (fast, low disk)
    print(f"[1/5] Hardlinking {SRC} → {DST} ...")
    subprocess.run(["cp", "-al", str(SRC), str(DST)], check=True)
    print(f"  done")

    # 2. Load original meta files
    with jsonlines.open(SRC / "meta/episodes.jsonl") as r:
        episodes = list(r)
    with jsonlines.open(SRC / "meta/episodes_stats.jsonl") as r:
        ep_stats = list(r)
    with open(SRC / "meta/info.json") as f:
        info = json.load(f)

    print(f"\n[2/5] Computing duplicate mappings ...")
    # Map ORIG_EPS to dict for quick lookup
    ep_lookup = {e["episode_index"]: e for e in episodes}
    stats_lookup = {s["episode_index"]: s for s in ep_stats}

    # New episodes to append
    new_episodes_entries = []
    new_stats_entries = []
    # Track new files to copy (parquet) and hardlink (videos)
    copy_jobs = []  # list of (src_ep, new_ep)

    # Calculate index offsets — frames append to existing total_frames
    next_index_start = info["total_frames"]
    cumulative_added_frames = 0

    for (start, end) in NEW_RANGES:
        for offset, new_ep in enumerate(range(start, end)):
            src_ep = ORIG_EPS[offset]
            src_entry = ep_lookup[src_ep]
            length = src_entry["length"]

            # New episode entry
            new_episodes_entries.append({
                "episode_index": new_ep,
                "tasks": src_entry["tasks"],
                "length": length,
            })
            # New stats entry (deep copy with new ep_index)
            new_stat = dict(stats_lookup[src_ep])
            new_stat["episode_index"] = new_ep
            new_stats_entries.append(new_stat)

            copy_jobs.append((src_ep, new_ep, next_index_start + cumulative_added_frames))
            cumulative_added_frames += length

    print(f"  new episodes to add: {len(copy_jobs)}")
    print(f"  total frames after: {info['total_frames'] + cumulative_added_frames}")

    # 3. Replace meta files in DST (since they were hardlinked = shared with src)
    print(f"\n[3/5] Writing new meta files ...")
    # Remove hardlinks first so we don't accidentally edit src
    for f in [DST / "meta/episodes.jsonl", DST / "meta/episodes_stats.jsonl", DST / "meta/info.json"]:
        os.remove(f)

    # Write new episodes.jsonl (original + new)
    with jsonlines.open(DST / "meta/episodes.jsonl", "w") as w:
        for e in episodes + new_episodes_entries:
            w.write(e)
    # Write new episodes_stats.jsonl
    with jsonlines.open(DST / "meta/episodes_stats.jsonl", "w") as w:
        for s in ep_stats + new_stats_entries:
            w.write(s)
    # Update info.json
    new_total_eps = len(episodes) + len(new_episodes_entries)
    new_total_frames = info["total_frames"] + cumulative_added_frames
    info["total_episodes"] = new_total_eps
    info["total_frames"] = new_total_frames
    info["total_videos"] = new_total_eps * len(VIDEO_KEYS)
    info["splits"] = {"train": f"0:{new_total_eps}"}
    with open(DST / "meta/info.json", "w") as f:
        json.dump(info, f, indent=4)
    print(f"  episodes.jsonl: {len(episodes)} → {len(episodes) + len(new_episodes_entries)} entries")
    print(f"  info.json: total_episodes={new_total_eps}, total_frames={new_total_frames}")

    # 4. Copy parquet files (with episode_index and index column update)
    print(f"\n[4/5] Copying {len(copy_jobs)} parquet files (with column rewrite) ...")
    for src_ep, new_ep, new_index_start in copy_jobs:
        src_pq = DST / f"data/chunk-000/episode_{src_ep:06d}.parquet"
        dst_pq = DST / f"data/chunk-000/episode_{new_ep:06d}.parquet"
        df = pd.read_parquet(src_pq)
        df["episode_index"] = new_ep
        # Re-index globally: new index = new_index_start + frame_index
        df["index"] = new_index_start + df["frame_index"].astype("int64")
        df.to_parquet(dst_pq, index=False)
    print(f"  done")

    # 5. Hardlink video files (no modification needed)
    print(f"\n[5/5] Hardlinking {len(copy_jobs) * len(VIDEO_KEYS)} video files ...")
    for src_ep, new_ep, _ in copy_jobs:
        for vk in VIDEO_KEYS:
            src_v = DST / f"videos/chunk-000/{vk}/episode_{src_ep:06d}.mp4"
            dst_v = DST / f"videos/chunk-000/{vk}/episode_{new_ep:06d}.mp4"
            os.link(src_v, dst_v)
    print(f"  done")

    print(f"\n✓ Oversampling complete: {DST}")
    print(f"  Total ep: {new_total_eps}")
    print(f"  Total frames: {new_total_frames}")
    print(f"  New ep range: {NEW_RANGES[0][0]}..{NEW_RANGES[-1][1] - 1}")


if __name__ == "__main__":
    main()
