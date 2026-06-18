# laundry-bot

Towel-folding bimanual robot pipeline built on top of [NVIDIA Isaac-GR00T](https://github.com/NVIDIA/Isaac-GR00T)
and [LeRobot](https://github.com/huggingface/lerobot), targeting the XLeRobot dual-arm + lekiwi base platform.

The task is decomposed into four cyclic phases:

| Phase | Task text (used as language conditioning) |
|------:|:------------------------------------------|
| 0 | `bring a towel from the pile and place it on the table` |
| 1 | `arrange the towel on the table` |
| 2 | `fold the towel` |
| 3 | `place the folded towel in the basket` |

Datasets and trained checkpoints are hosted on Hugging Face (see [Artifacts](#artifacts)
below) — this repo only contains the pipeline scripts.

## Repo layout

```
laundry-bot/
├── eval_xle.py                       # main closed-loop inference on the real robot
├── capture_home_pose.py              # capture the robot's home pose to JSON
├── xle_home_pose.json                # captured home pose used at inference time
├── configs/
│   ├── xle_data_config.py            # GR00T modality / transforms config for XLeRobot
│   └── modality.json                 # dataset-side modality definition
├── scripts/
│   ├── teleop_xle.sh                 # leader/follower teleop entrypoint
│   ├── data_collection/              # leader-driven episode recording
│   ├── data_processing/              # task relabeling, phase oversampling
│   └── eval/                         # open-loop eval pipelines per training run
└── results/
    └── v{3,4,5}_open_loop_summary.txt   # MSE / MAE per checkpoint
```

## Closed-loop inference

`eval_xle.py` drives the real XLeRobot with a trained GR00T-N1.7 checkpoint. It cycles
through the four phases, supports gamepad / keyboard control, and auto-advances when
the robot becomes stationary (i.e. the model considers the phase done).

```bash
conda activate lerobot
python eval_xle.py \
  --model-path <path-to-checkpoint> \
  --home-pose-path xle_home_pose.json \
  --action-horizon 8
```

Optional TensorRT acceleration:

```bash
python eval_xle.py \
  --model-path <path-to-checkpoint> \
  --trt-engine-path <path-to-trt-engines>
```

Controls during execution:

| Input | Action |
|---|---|
| Joystick **X** button | Advance to next phase |
| Joystick **B** button | Retry current phase from home |
| `q` + Enter | Quit |
| (automatic) | Auto-advance after the robot stays still for a window |

## Data collection

Each `scripts/data_collection/record_xle_*.sh` records leader-driven episodes for one
phase (or the original 4-phase cyclic format). Episodes are pushed to the LeRobot v3
dataset format then converted to v2 for GR00T finetuning via
`scripts/data_processing/`.

## Training (external)

Training itself runs on a rented GPU pod and uses `examples/finetune.sh` from
Isaac-GR00T. The dataset / checkpoint repos on Hugging Face are listed below.

## Artifacts

| Artifact | Repo |
|---|---|
| Dataset (546 ep, v2 LeRobot format) | `kbgkbg1/xle_towel_fold_100_v2` |
| v3 checkpoints (491 ep, batch 32) | `kbgkbg1/xle_towel_v3` |
| v4 checkpoints (warm-start + recovery 3×) | `kbgkbg1/xle_towel_v4` |
| v5 checkpoints (546 ep, from scratch, batch 64) | `kbgkbg1/xle_towel_v5` |

## Acknowledgements

Built on NVIDIA Isaac-GR00T (`nvidia/GR00T-N1.7-3B`) and Hugging Face LeRobot.
