# -*- coding: utf-8 -*-
"""
[추가] 실험 3-1: 전송 지연 측정 (손 인식 → TAS → nCube → Mobius → MQTT 구독 알림)

hand_gesture.py 처럼 TAS(3105)에 라벨을 보내고, 판단·제어 모듈이 받는 MQTT 토픽에서
그 라벨이 알림으로 돌아올 때까지 걸린 시간을 잰다. 보낸 시각과 받은 시각을 모두 이 PC 에서 재므로 시계가 같다.
보내는 라벨은 "LatencyTest-번호" 라서 gesture_control.py 는 무시한다 (매핑에 없음).
덤으로 마인크래프트 명령(getPos) 한 번에 걸리는 시간도 잰다.

준비: MySQL, Mosquitto, Mobius, nCube 실행 + gesture_control.py 를 한 번 이상 실행(구독 sub_hand 생성)
실행: python3 experiments/measure_latency.py          (nCube 가 같은 PC 에 있을 때, 50번)
      python3 experiments/measure_latency.py RPi주소   (nCube 가 RPi 에 있을 때)
"""

import csv
import json
import os
import socket
import statistics
import sys
import time
import paho.mqtt.client as mqtt

TAS_HOST = "127.0.0.1"      # nCube 가 있는 곳 (RPi 면 실행할 때 IP 를 적는다)
if len(sys.argv) >= 2:
    TAS_HOST = sys.argv[1]
TAS_PORT = 3105
MQTT_HOST, MQTT_PORT = "127.0.0.1", 1883
TOPIC = "/oneM2M/req/Mobius2/Siungjae_demo/json"   # gesture_control.py 와 같은 토픽
COUNT = 50          # 보내는 횟수
INTERVAL = 0.5      # 보내는 간격(초)

sent = {}       # 라벨 → 보낸 시각
received = {}   # 라벨 → 알림 받은 시각


def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        label = str(payload["pc"]["m2m:sgn"]["nev"]["rep"]["m2m:cin"]["con"])
        if label.startswith("LatencyTest-") and label not in received:
            received[label] = time.time()
    except Exception:
        pass


client = mqtt.Client(client_id="latency_test", clean_session=True)
client.on_message = on_message
client.connect(MQTT_HOST, MQTT_PORT, 60)
client.subscribe(TOPIC, qos=0)
client.loop_start()
time.sleep(1)

tas = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
tas.connect((TAS_HOST, TAS_PORT))

print(f"전송 지연 측정: {COUNT}번, {INTERVAL}초 간격")
for i in range(1, COUNT + 1):
    label = f"LatencyTest-{i}"
    sent[label] = time.time()
    tas.sendall((json.dumps({"ctname": "hand_gesture", "con": label}) + "<EOF>").encode("utf-8"))
    time.sleep(INTERVAL)
time.sleep(2)   # 마지막 알림을 기다림
tas.close()
client.loop_stop()

# ---------------- 결과 ----------------
delays = []
rows = []
for label in sent:
    if label in received:
        ms = (received[label] - sent[label]) * 1000
        delays.append(ms)
        rows.append([label, f"{ms:.1f}"])
    else:
        rows.append([label, "lost"])

RESULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
os.makedirs(RESULT_DIR, exist_ok=True)
out_path = os.path.join(RESULT_DIR, time.strftime("latency_%Y%m%d_%H%M%S.csv"))
with open(out_path, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["label", "delay_ms"])
    w.writerows(rows)

if len(delays) == 0:
    print("알림을 하나도 못 받았어요. gesture_control.py 를 한 번 실행해 구독(sub_hand)을 만들었는지 확인하세요.")
else:
    print(f"받은 알림 {len(delays)}/{COUNT}")
    print(f"전송 지연  평균 {statistics.mean(delays):.1f}ms  중앙값 {statistics.median(delays):.1f}ms  "
          f"최소 {min(delays):.1f}ms  최대 {max(delays):.1f}ms")

# ---------------- 마인크래프트 명령 시간 (서버가 켜져 있을 때만) ----------------
try:
    from mcpi.minecraft import Minecraft
    mc = Minecraft.create()
    pid = mc.getPlayerEntityId("Iungjae")
    times = []
    for i in range(20):
        t = time.time()
        mc.entity.getPos(pid)
        times.append((time.time() - t) * 1000)
    print(f"마인크래프트 명령(getPos) 평균 {statistics.mean(times):.1f}ms (20번)")
    with open(out_path, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(["mcpi_getPos_mean_ms", f"{statistics.mean(times):.1f}"])
except Exception as e:
    print(f"마인크래프트 명령 시간은 건너뜀 (서버 또는 플레이어 없음): {e}")

print(f"저장: {out_path}")
