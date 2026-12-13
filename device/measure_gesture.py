# [추가] 실험 1: 제스처별 인식 성공률 측정 (서버 없이 웹캠만 사용)
#
# 화면 안내에 따라 제스처 6가지를 차례로 보여 준다.
#   준비 3초 (다음 제스처로 손을 바꾸는 시간) → 측정 5초, 이것을 6가지 × 3번 반복 (약 2분 반)
# hand_gesture.py 와 같은 판정 규칙(gesture_rules.py)으로 0.2초마다 라벨을 기록한다.
# 결과 CSV 는 experiments/results/ 에 저장되고, 분석은 experiments/analyze.py 로 한다.
#
# 실행 예
#   python measure_gesture.py --env mac                               (기본: 6가지 × 5초 × 3번)
#   python measure_gesture.py --env mac --gestures Open,TiltLeft,TiltRight   (기울기 기준 정하기용)
#   python measure_gesture.py --env mac --mode shaky                  (흔들리는 조건: 손을 움직이며, 준비 1초)
#   python measure_gesture.py --env rpi

import argparse
import csv
import os
import time

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python import vision

from gesture_rules import get_gesture, get_tilt

parser = argparse.ArgumentParser()
parser.add_argument('-c', '--camera', help='웹캠 번호 (기본 0)', type=int, default=0)
parser.add_argument('-r', '--rounds', help='전체 순서 반복 횟수 (기본 3)', type=int, default=3)
parser.add_argument('-s', '--seconds', help='제스처마다 측정 시간(초) (기본 5)', type=float, default=5)
parser.add_argument('-p', '--prepare', help='제스처를 바꾸는 준비 시간(초) (기본 3, shaky 는 1)', type=float, default=None)
parser.add_argument('--gestures', help='측정할 제스처만 쉼표로 (예: Open,TiltLeft,TiltRight)', default='')
parser.add_argument('--mode', help='normal: 손을 멈추고, shaky: 손을 움직이며 빠르게 바꾸기', default='normal')
parser.add_argument('--env', help='측정 환경 이름 (파일 이름에 들어감, 예: mac, rpi)', default='mac')
args = parser.parse_args()

if args.prepare is None:
    if args.mode == 'shaky':
        args.prepare = 1     # 흔들리는 조건: 제스처를 빨리 바꾼다
    else:
        args.prepare = 3

SAMPLE_INTERVAL = 0.2   # hand_gesture.py 의 전송 간격과 같게 0.2초마다 기록

# 측정할 제스처와 화면 안내 문구 (OpenCV 는 한글을 못 그려서 영어로 표시)
GESTURES = [
    ("Open",      "Open your palm"),
    ("Point",     "Index finger only"),
    ("Victory",   "V sign"),
    ("Fist",      "Make a fist"),
    ("TiltLeft",  "Open palm, tilt LEFT"),
    ("TiltRight", "Open palm, tilt RIGHT"),
]

# --gestures 로 일부만 고를 수 있다
if args.gestures != '':
    chosen = args.gestures.split(',')
    selected = []
    for g in GESTURES:
        if g[0] in chosen:
            selected.append(g)
    GESTURES = selected

# 흔들리는 조건이면 안내 앞에 "손을 움직이며" 를 붙인다
if args.mode == 'shaky':
    shaky = []
    for target, guide in GESTURES:
        shaky.append((target, "MOVE hand + " + guide))
    GESTURES = shaky

# ---------------- 손 인식 모델 준비 (hand_gesture.py 와 같음) ----------------
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models', 'hand_landmarker.task')
options = vision.HandLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODEL_PATH),
    running_mode=vision.RunningMode.VIDEO,
    num_hands=1)
landmarker = vision.HandLandmarker.create_from_options(options)

# ---------------- 측정 순서 만들기 ----------------
# (단계, 라운드, 목표 제스처, 안내 문구, 시간)
steps = []
for r in range(1, args.rounds + 1):
    for target, guide in GESTURES:
        steps.append(("ready", r, target, guide, args.prepare))
        steps.append(("measure", r, target, guide, args.seconds))

# ---------------- 결과 파일 ----------------
RESULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'experiments', 'results')
os.makedirs(RESULT_DIR, exist_ok=True)
file_name = time.strftime(f"gesture_{args.env}_{args.mode}_%Y%m%d_%H%M%S.csv")
out_path = os.path.join(RESULT_DIR, file_name)
out_file = open(out_path, 'w', newline='', encoding='utf-8')
writer = csv.writer(out_file)
writer.writerow(["time", "round", "phase", "target", "label", "tilt", "mode"])

# ---------------- 웹캠 루프 ----------------
cap = cv2.VideoCapture(args.camera)
step_index = 0
step_start = time.time()
last_sample = 0
frame_count = 0
loop_start = time.time()

print(f"측정 시작: 제스처 {len(GESTURES)}가지 × {args.rounds}번, 측정 {args.seconds}초, 준비 {args.prepare}초")

while step_index < len(steps):
    ret, frame = cap.read()
    if not ret:
        break
    frame = cv2.flip(frame, 1)
    frame_count = frame_count + 1

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = landmarker.detect_for_video(mp_image, int(time.time() * 1000))

    height, width, _ = frame.shape
    if len(result.hand_landmarks) > 0:
        hand = result.hand_landmarks[0]
        label = get_gesture(hand)
        tilt = f"{get_tilt(hand):.3f}"   # 기울기 값 (기울기 기준을 정할 때 쓴다)
        for point in hand:
            cv2.circle(frame, (int(point.x * width), int(point.y * height)), 4, (0, 255, 0), -1)
    else:
        label = 'NoHand'
        tilt = ''

    phase, round_no, target, guide, duration = steps[step_index]
    now = time.time()

    # 0.2초마다 한 줄 기록 (준비 단계도 기록: 제스처를 바꾸는 동안의 흔들림을 전후 비교에 쓴다)
    if now - last_sample >= SAMPLE_INTERVAL:
        last_sample = now
        writer.writerow([f"{now:.3f}", round_no, phase, target, label, tilt, args.mode])

    # 화면 안내
    left = duration - (now - step_start)
    if phase == "ready":
        color = (0, 200, 255)
        cv2.putText(frame, f"NEXT: {guide}", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.1, color, 3, cv2.LINE_AA)
    else:
        color = (0, 255, 0)
        cv2.putText(frame, f"HOLD: {guide}", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.1, color, 3, cv2.LINE_AA)
        cv2.rectangle(frame, (0, 0), (width - 1, height - 1), color, 8)
    cv2.putText(frame, f"{left:.1f}s  round {round_no}/{args.rounds}", (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2, cv2.LINE_AA)
    cv2.putText(frame, f"now: {label}  tilt {tilt}", (20, height - 25), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.imshow("Measure", frame)

    # 다음 단계로
    if now - step_start >= duration:
        step_index = step_index + 1
        step_start = now
        if step_index < len(steps):
            print(f"[{steps[step_index][0]}] round {steps[step_index][1]} {steps[step_index][2]}")

    if cv2.waitKey(1) & 0xFF == ord('q'):
        print("중간에 멈춤 (여기까지 기록은 저장됨)")
        break

fps = frame_count / (time.time() - loop_start)
out_file.close()
cap.release()
cv2.destroyAllWindows()

print(f"평균 FPS: {fps:.1f}")
print(f"저장: {out_path}")
# 평균 FPS 는 보고서에 쓰도록 옆에 따로 남긴다
with open(out_path.replace('.csv', '_fps.txt'), 'w', encoding='utf-8') as f:
    f.write(f"env={args.env} mode={args.mode} fps={fps:.1f} frames={frame_count}\n")
print("분석: python experiments/analyze.py " + os.path.join('experiments', 'results', file_name))
