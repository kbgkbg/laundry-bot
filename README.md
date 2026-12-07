# laundry-bot · VLA로 수건을 개는 양팔 모바일 로봇

> SO-101 로봇팔 두 대와 이동형 베이스로 만든 양팔 로봇이, NVIDIA GR00T N1.7 하나로 수건을 **가져오고 · 펴고 · 접고 · 상자에 넣는** 4단계 작업을 수행합니다.

**인천대학교 산학 캡스톤 디자인 경진대회 금상** · 2025.03 ~ 2026.01 · 4인 팀 (팀장)

<p align="center">
  <img src="assets/demo.gif" width="80%" alt="수건을 떨어뜨린 뒤 스스로 복구해 이어가는 시연">
</p>
<p align="center"><sub>시연 영상 (1.5배속) · 접는 도중 수건이 빠져도 다시 집어 작업을 이어갑니다 · <a href="assets/demo.mp4">원본 속도 영상(mp4)</a></sub></p>

| 지표 | 결과 |
|---|---|
| 작업 성공률 | 규칙 기반 **10% → 64%** (VLA 모방학습 전환 후) |
| 시범 데이터 | 텔레오퍼레이션 **546회** (약 30만 프레임) |
| Long-horizon | 2분이 넘는 4단계 작업을 **하나의 정책**으로 끝까지 수행 |
| 위치 변경 대응 | 성공률 5% → **60%** 회복 (새 위치 데이터 100회 추가) |

---

## 로봇

<p align="center">
  <img src="assets/robot.jpg" width="39.5%" alt="양팔 모바일 로봇 전체">
  <img src="assets/folding.jpg" width="52.5%" alt="수건을 접는 중인 양팔 로봇">
</p>

| 구분 | 구성 |
|---|---|
| 팔 | SO-101 ×2 (팔당 5자유도 + 그리퍼), 서보모터 관절 제어 |
| 베이스 | 오픈소스 LeKiwi 기반 3륜 옴니휠 베이스 |
| 카메라 | 헤드 Intel RealSense 1대 + 손목 카메라 2대, 총 3시점 |
| 학습 | 클라우드 GPU (RunPod) |
| 추론 | RTX 4090 PC에서 GR00T 정책 실행 |

```mermaid
flowchart LR
    subgraph 인식
        H[헤드 카메라<br/>RealSense] 
        LW[왼손목 카메라]
        RW[오른손목 카메라]
        S[관절 상태 12개]
    end
    subgraph 판단["판단 · RTX 4090"]
        G[NVIDIA GR00T N1.7<br/>영상 + 지시문 + 상태 → 동작]
        P[단계 지시문<br/>0 가져오기 · 1 펴기 · 2 접기 · 3 넣기]
    end
    subgraph 구동
        A[SO-101 양팔<br/>관절 5×2 + 그리퍼 ×2]
    end
    H & LW & RW & S --> G
    P --> G
    G -->|16스텝 동작 묶음| A
    A -.->|3초간 거의 안 움직이면<br/>다음 단계로| P
```

---

## 문제를 찾고 고친 과정

### ① 규칙 기반 제어의 한계 → VLA 모방학습으로 전환

수건 모양이 매번 달라 규칙으로는 성공률이 10%를 넘지 못했습니다. 팀원들을 설득해 **NVIDIA의 VLA 모델인 GR00T를 활용한 모방학습**으로 전환했습니다. 사람이 리더암으로 로봇을 직접 조종하는 텔레오퍼레이션으로 시범 데이터 546회를 모아, 로봇이 이 시범을 따라 배우게 했습니다. 체크포인트별 MSE/MAE를 자동으로 뽑아 후보를 추린 뒤 실제 로봇에 올려 골랐습니다.

<p align="center">
  <img src="assets/teleop.jpg" width="70%" alt="리더암 텔레오퍼레이션으로 시범 데이터 수집">
</p>
<p align="center"><sub>뒤쪽 리더암 두 대를 사람이 움직이면 앞쪽 양팔이 그대로 따라 하고, 이때의 영상·관절 값이 시범 데이터로 저장됩니다.</sub></p>

| 학습 버전 | 내용 | 오픈루프 최저 MSE / 최저 MAE |
|---|---|---|
| v3 | 491회, batch 32 | 18.92 / 1.97 |
| v4 | v3에서 warm-start + 복구 시범 오버샘플링 | 19.50 / 1.98 |
| v5 | 546회 전체, 처음부터 학습, batch 64 | **17.92 / 1.88** |

<sub>체크포인트별 전체 값은 [`results/`](results) 참고. 오픈루프 오차는 후보를 추리는 데만 쓰고, 최종 선택은 실제 로봇 시연으로 했습니다.</sub>

### ② Long-horizon 작업 → 단계 분할 + 하나의 정책 + 자동 전환

수건 하나를 가져와 상자에 넣기까지 2분이 넘습니다. 이 전체를 지시문 하나로 학습시키면, 비슷해 보이는 장면에서 정책이 지금 어느 단계인지 헷갈리고 작은 오차가 뒤로 갈수록 쌓입니다. 그래서 세 가지로 나눠 풀었습니다.

**1. 단계 분할:** 작업을 4단계로 나누고, 시범 데이터도 단계별 에피소드로 녹화했습니다.

| 단계 | 지시문 |
|---:|:---|
| 0 | `bring a towel from the pile and place it on the table` |
| 1 | `arrange the towel on the table` |
| 2 | `fold the towel` |
| 3 | `place the folded towel into the box` |

**2. 하나의 정책:** 단계마다 정책을 따로 두지 않고, **하나의 GR00T 정책에 단계별 지시문(language instruction)만 바꿔 넣는 방식**으로 학습·추론했습니다. 같은 수건 장면이라도 지시문이 지금 할 일을 정해 주고, 단계마다 모델을 갈아 끼울 필요가 없습니다.

**3. 자동 전환:** 추론 중 로봇이 일정 시간 거의 움직이지 않으면, 정책이 그 단계를 끝냈다고 보고 다음 지시문으로 넘어갑니다(`eval_lbot.py`의 `StationaryDetector`). 단계를 판단하는 별도 상위 제어기 없이 4단계를 끝까지 이어 갑니다.

### ③ 실수해도 멈추지 않게 → 복구 시범 섞기

접는 도중 수건을 놓치는 실패가 잦았습니다. 수건을 떨어뜨린 뒤 다시 집어 이어 가는 복구 시범을 전체의 약 10% 섞어, **별도의 실패 감지 모듈(Supervisor) 없이도** 정책이 스스로 복구하도록 했습니다.

<p align="center">
  <img src="assets/recovery_frames.jpg" width="92%" alt="수건 drop 후 복구 장면">
</p>
<p align="center"><sub>② 그리퍼가 닫힌 채로 수건이 빠져 떨어짐 → 다시 집어 위치를 복구하고 작업을 재개</sub></p>

### ④ 위치 이동 후 성능 저하 → 바뀐 조건만 추가 학습

시연 직전 로봇 위치를 옮기자 성공률이 5%까지 떨어졌습니다. 바뀐 것은 카메라에 잡히는 배경이라고 판단해, 546회를 처음부터 다시 찍는 대신 **옮긴 위치에서 데이터셋을 100회만 추가 수집해 오버샘플링하고, 기존 체크포인트에서 학습률을 낮춘 채 warm-start**해 성공률을 60%로 회복했습니다.

### ⑤ 지시문을 손으로 고치던 작업 → 자동 라벨링

데이터를 찍을 때 단계가 바뀔 때마다 지시문을 손으로 고쳐야 했고, 잘못 붙은 데이터는 버려야 했습니다. 한 번의 녹화 안에서 키 입력으로 다음 단계로 넘기면, 에피소드 순서에 맞춰 단계 지시문이 자동으로 붙도록 만들었습니다(`record_lbot_towel_fold.sh` + `relabel_phase_tasks.py`).

---

## 학습 설정

| 항목 | 값 |
|---|---|
| 모델 | NVIDIA GR00T N1.7 (`nvidia/GR00T-N1.7-3B`) 파인튜닝 |
| 데이터 형식 | LeRobot v2 |
| 영상 | 헤드 · 왼손목 · 오른손목 3시점 |
| 상태 · 동작 | 양팔 관절 10 + 그리퍼 2 = 12차원, 16스텝 동작 예측 |
| 동작 표현 | 팔은 상대값(관절 변화량), 그리퍼는 절대값 |

설정 파일: [`configs/lbot_data_config.py`](configs/lbot_data_config.py), [`configs/modality.json`](configs/modality.json)

## 저장소 구조

```
laundry-bot/
├── eval_lbot.py                 # 실제 로봇에서 정책 실행 (단계 자동 전환 포함)
├── capture_home_pose.py         # 홈 자세 저장
├── robots/lbot/                 # 로봇 클래스 (양팔 + 헤드 + 베이스, 버스 2개)
├── configs/                     # GR00T 모달리티 설정
├── scripts/
│   ├── teleop_lbot.sh           # 리더/팔로워 텔레오퍼레이션
│   ├── data_collection/         # 단계별 녹화 스크립트
│   ├── data_processing/         # 지시문 재라벨링, 오버샘플링
│   └── eval/                    # 체크포인트별 오픈루프 평가
└── results/                     # 체크포인트별 MSE / MAE 요약
```

## 실행

```bash
conda activate lerobot

# 데이터 수집 (4단계 × 사이클)
bash scripts/data_collection/record_lbot_towel_fold.sh

# 실제 로봇에서 정책 실행
python eval_lbot.py \
  --model-path <체크포인트 경로> \
  --home-pose-path lbot_home_pose.json \
  --action-horizon 8
```

학습은 클라우드 GPU에서 Isaac-GR00T의 파인튜닝 스크립트로 진행했습니다.

## 데이터셋 · 체크포인트 (Hugging Face)

| 항목 | 저장소 |
|---|---|
| 데이터셋 (546회, LeRobot v2) | [`kbgkbg1/lbot_towel_fold_100_v2`](https://huggingface.co/datasets/kbgkbg1/lbot_towel_fold_100_v2) |
| v3 체크포인트 (491회, batch 32) | `kbgkbg1/lbot_towel_v3` |
| v4 체크포인트 (warm-start + 복구 시범 오버샘플링) | `kbgkbg1/lbot_towel_v4` |
| v5 체크포인트 (546회, 처음부터, batch 64) | `kbgkbg1/lbot_towel_v5` |

## 기술 스택

`NVIDIA GR00T N1.7` `LeRobot v2` `Python` `Intel RealSense` `RunPod`

## Acknowledgements

[NVIDIA Isaac-GR00T](https://github.com/NVIDIA/Isaac-GR00T) · [Hugging Face LeRobot](https://github.com/huggingface/lerobot)
