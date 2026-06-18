# SPDX-License-Identifier: Apache-2.0
"""GR00T N1.7 modality registration for the XLeRobot bimanual towel-fold dataset.

Embodiment overview
-------------------
- Bimanual SO-101 follower arms + 2 head motors + 2-wheel (lekiwi) base
- Dataset state/action vector is 17-DOF (see meta/modality.json):
    [0:5]    left_arm joints
    [5]      left_gripper
    [6:11]   right_arm joints
    [11]     right_gripper
    [12:14]  head motors
    [14:17]  base velocities (x.vel, y.vel, theta.vel)

What this config trains
-----------------------
- video : 3 cameras kept (head + left_wrist + right_wrist)
- state : 12 DOF — left_arm, left_gripper, right_arm, right_gripper
- action: same 12 DOF, 16-step prediction horizon
- language: annotation.human.task_description (4 cyclic phases)

Excluded from action prediction
-------------------------------
- head motors  (head camera viewpoint is still in observations)
- base velocities  (operator drives the base manually during inference)

ActionConfig choices (mirrors examples/SO100/so100_config.py)
-------------------------------------------------------------
- arms     : RELATIVE / NON_EEF — joint-space deltas, generalizes better
- grippers : ABSOLUTE / NON_EEF — target position, binary-ish behavior

Register this file via the launch_finetune.py ``--modality-config-path`` flag.
"""

from gr00t.configs.data.embodiment_configs import register_modality_config
from gr00t.data.embodiment_tags import EmbodimentTag
from gr00t.data.types import (
    ActionConfig,
    ActionFormat,
    ActionRepresentation,
    ActionType,
    ModalityConfig,
)


xle_config = {
    "video": ModalityConfig(
        delta_indices=[0],
        modality_keys=["head", "left_wrist", "right_wrist"],
    ),
    "state": ModalityConfig(
        delta_indices=[0],
        modality_keys=[
            "left_arm",
            "left_gripper",
            "right_arm",
            "right_gripper",
        ],
    ),
    "action": ModalityConfig(
        delta_indices=list(range(0, 16)),  # predict 16 future steps
        modality_keys=[
            "left_arm",
            "left_gripper",
            "right_arm",
            "right_gripper",
        ],
        action_configs=[
            # left arm — delta from current joint state
            ActionConfig(
                rep=ActionRepresentation.RELATIVE,
                type=ActionType.NON_EEF,
                format=ActionFormat.DEFAULT,
            ),
            # left gripper — absolute target position
            ActionConfig(
                rep=ActionRepresentation.ABSOLUTE,
                type=ActionType.NON_EEF,
                format=ActionFormat.DEFAULT,
            ),
            # right arm — delta from current joint state
            ActionConfig(
                rep=ActionRepresentation.RELATIVE,
                type=ActionType.NON_EEF,
                format=ActionFormat.DEFAULT,
            ),
            # right gripper — absolute target position
            ActionConfig(
                rep=ActionRepresentation.ABSOLUTE,
                type=ActionType.NON_EEF,
                format=ActionFormat.DEFAULT,
            ),
        ],
    ),
    "language": ModalityConfig(
        delta_indices=[0],
        modality_keys=["annotation.human.task_description"],
    ),
}


register_modality_config(xle_config, embodiment_tag=EmbodimentTag.NEW_EMBODIMENT)
