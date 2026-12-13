# 손 제스처 인식
#
# 수업 코드 facial_recognition.py 를 고쳐서 만들었다.
#   [수업] TAS 연결, send_cin, 웹캠 루프, 화면 글자, q 로 종료
#   [수정] 표정 모델(my_model.h5) → MediaPipe Hand Landmarker, 매 프레임 전송 → 0.2초마다 전송
#   [추가] 제스처 판정 (gesture_rules.py), 손 관절 점 표시
#
# 웹캠 → MediaPipe Hand Landmarker(손 21개 관절) → 제스처 라벨 → TAS(send_cin) → nCube → Mobius
#
# 제스처 라벨
#   Open      : 손바닥 펴기 (네 손가락 모두 펴짐)
#   Point     : 검지 하나만 펴기
#   Victory   : 검지 + 중지 펴기 (브이)
#   Fist      : 주먹 (네 손가락 모두 접힘)
#   TiltLeft  : 손바닥을 편 채 손목을 왼쪽으로 기울이기
#   TiltRight : 손바닥을 편 채 손목을 오른쪽으로 기울이기
#   Unknown   : 위에 해당하지 않는 모양
#   NoHand    : 화면에 손이 없음
#
# 실행 예
#   python hand_gesture.py -n     (서버 없이 화면으로만 확인)
#   python hand_gesture.py        (nCube 를 먼저 켠 뒤 실행, Mobius 로 전송)

import argparse
import json
import os
import socket
import time

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python import vision

from gesture_rules import get_gesture   # 제스처 판정 규칙 (실험 스크립트와 같이 쓰려고 따로 둠)

# input arg parsing
parser = argparse.ArgumentParser()
parser.add_argument('-n', '--no-send', help='nCube 없이 화면으로만 확인 (전송 안 함)', action='store_true')
parser.add_argument('-c', '--camera', help='웹캠 번호 (기본 0)', type=int, default=0)
parser.add_argument('-d', '--debug', help='인식 결과를 터미널에 출력', action='store_true')
args = parser.parse_args()

# ---------------- [수업] TAS 연결 ----------------
HOST = '127.0.0.1'
PORT = 3105
CONTAINER = 'hand_gesture'   # conf.js 에 추가할 컨테이너 이름
SEND_INTERVAL = 0.2          # 0.2초마다 한 번 전송 (1초에 5개)

upload_client = None
if not args.no_send:
    upload_client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    upload_client.connect((HOST, PORT))


def send_cin(con, msg):
    cin = {'ctname': con, 'con': msg}
    msg = (json.dumps(cin) + '<EOF>')
    upload_client.sendall(msg.encode('utf-8'))
    print(f"send {msg} to {con}")


# ---------------- [수정] 손 인식 모델 준비 (load_model('my_model.h5') 대신) ----------------
MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models', 'hand_landmarker.task')

options = vision.HandLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODEL_PATH),
    running_mode=vision.RunningMode.VIDEO,   # 웹캠 영상을 한 장씩 넣는 방식
    num_hands=1)                             # 한 손만 인식
landmarker = vision.HandLandmarker.create_from_options(options)

# ---------------- [수정] 웹캠 루프 ----------------
cap = cv2.VideoCapture(args.camera)
last_send = 0

while True:
    # time for fps
    start_time = time.time()

    ret, frame = cap.read()
    if not ret:
        break
    frame = cv2.flip(frame, 1)   # 거울처럼 좌우 반전 (수업 코드와 같음)

    # MediaPipe 는 RGB 이미지를 받는다
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = landmarker.detect_for_video(mp_image, int(time.time() * 1000))

    height, width, _ = frame.shape

    if len(result.hand_landmarks) > 0:
        hand = result.hand_landmarks[0]
        gesture_label = get_gesture(hand)

        # 관절 21개를 점으로 표시
        for point in hand:
            cv2.circle(frame, (int(point.x * width), int(point.y * height)), 4, (0, 255, 0), -1)
    else:
        gesture_label = 'NoHand'

    cv2.putText(frame, gesture_label, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3, cv2.LINE_AA)

    # 0.2초마다 한 번만 전송
    now = time.time()
    if now - last_send >= SEND_INTERVAL:
        last_send = now
        if upload_client is not None:
            send_cin(CONTAINER, gesture_label)
        elif args.debug:
            print(gesture_label)

    if args.debug:
        fps = 1 / (time.time() - start_time)
        cv2.putText(frame, f"FPS {fps:.1f}", (20, height - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2, cv2.LINE_AA)

    cv2.imshow("Frame", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()
