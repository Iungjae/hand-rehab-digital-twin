# -*- coding: utf-8 -*-
"""
[추가] 실험 결과 분석 (measure_gesture.py 가 만든 CSV 를 읽어 표로 정리한다)

1) 제스처별 인식 성공률: 측정 구간의 라벨 중 목표 제스처와 같은 비율
2) 판단 조건 전후 비교: 같은 라벨 기록을 세 규칙에 넣어 의도하지 않은 동작 수를 센다
     적용 전       = 라벨이 바뀔 때마다 바로 실행
     재실행 제한만 = 같은 동작은 1초 안에 다시 안 함
     적용 후       = gesture_control.py 의 judge() 와 같은 규칙 (1초 70% + 재실행 제한)
   준비 구간은 손을 바꾸는 중이라 이전 제스처와 다음 제스처를 둘 다 의도한 것으로 본다
3) 판단 지연: 목표 제스처가 처음 인식된 때부터 그 동작이 실행될 때까지 걸린 시간
4) 전체 지연: 판단 지연 + 전송 지연 + 마인크래프트 명령 시간
5) 기울기 값: 손바닥, 왼쪽, 오른쪽 기울이기의 실제 값 범위

실행: python3 experiments/analyze.py experiments/results/gesture_....csv [latency_....csv]
결과는 화면에 출력하고, 같은 폴더에 summary_....md 로도 저장한다.
"""

import csv
import statistics
import sys

# ---------------- gesture_control.py 와 같은 설정 ----------------
WINDOW    = 1.0
RATIO     = 0.7
MIN_COUNT = 3
COOLDOWN  = 1.0
GESTURE_ACTIONS = {
    "Open": "stop", "Point": "walk", "Victory": "jump", "Fist": "place",
    "TiltLeft": "turn_left", "TiltRight": "turn_right", "NoHand": "stop",
}
KOREAN = {"Open": "손바닥 펴기", "Point": "검지", "Victory": "브이", "Fist": "주먹",
          "TiltLeft": "손목 왼쪽", "TiltRight": "손목 오른쪽"}

lines = []   # 결과 문장을 모아 두는 목록 (화면 출력과 파일 저장에 같이 쓴다)


def read_rows(path):
    """CSV 를 읽고, 기록마다 그때 의도한 제스처(intended)를 붙인다."""
    rows = []
    before = ""   # 이전 목표
    target = ""   # 지금 목표
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r["time"] = float(r["time"])
            if r["target"] != target:
                before = target
                target = r["target"]
            if r["phase"] == "ready":
                r["intended"] = [before, target]
            else:
                r["intended"] = [target]
            rows.append(r)
    return rows


# ---------------- 세 가지 규칙: 실행된 동작의 기록만 모아 돌려준다 ----------------
def run_direct(rows):
    """적용 전: 라벨이 바뀔 때마다 바로 실행"""
    runs = []
    before = ""
    for r in rows:
        if r["label"] != before and r["label"] in GESTURE_ACTIONS:
            runs.append(r)
        before = r["label"]
    return runs


def is_enough(rows, i):
    """i번째 라벨이 최근 1초 라벨 중 70% 이상인지 확인 (judge 의 1~3번 규칙)"""
    total = 0
    same = 0
    for r in rows[:i + 1]:
        if r["time"] >= rows[i]["time"] - WINDOW:
            total = total + 1
            if r["label"] == rows[i]["label"]:
                same = same + 1
    return total >= MIN_COUNT and same / total >= RATIO


def run_judge(rows, use_ratio):
    """use_ratio 가 False 면 재실행 제한만, True 면 70% 규칙까지 적용"""
    runs = []
    last_run = {}
    last_action = ""
    for i in range(len(rows)):
        now = rows[i]["time"]
        label = rows[i]["label"]
        if label not in GESTURE_ACTIONS:
            continue
        if use_ratio and not is_enough(rows, i):
            continue
        action = GESTURE_ACTIONS[label]
        if action == last_action and action in ["stop", "walk"]:   # 이미 멈춤, 이미 걷는 중
            continue
        if now - last_run.get(action, 0) < COOLDOWN:
            continue
        last_run[action] = now
        last_action = action
        runs.append(rows[i])
    return runs


# ---------------- 표 만들기 ----------------
def show_success(rows):
    lines.append("## 1. 제스처별 인식 성공률 (측정 구간, 0.2초마다 기록)\n")
    lines.append("| 제스처 | 기록 수 | 맞음 | 성공률 | 가장 많이 틀린 라벨 |")
    lines.append("|---|---|---|---|---|")
    all_total = 0
    all_ok = 0
    for g in KOREAN:
        total = 0
        ok = 0
        wrong = {}   # 틀린 라벨별 개수
        for r in rows:
            if r["phase"] == "measure" and r["target"] == g:
                total = total + 1
                if r["label"] == g:
                    ok = ok + 1
                else:
                    wrong[r["label"]] = wrong.get(r["label"], 0) + 1
        if total == 0:   # 측정하지 않은 제스처
            continue
        worst = "-"
        most = 0
        for label in wrong:
            if wrong[label] > most:
                most = wrong[label]
                worst = f"{label} ({most})"
        lines.append(f"| {KOREAN[g]} ({g}) | {total} | {ok} | {ok / total * 100:.1f}% | {worst} |")
        all_total = all_total + total
        all_ok = all_ok + ok
    lines.append(f"| **전체** | {all_total} | {all_ok} | **{all_ok / all_total * 100:.1f}%** | |\n")


def show_rule(name, runs):
    bad = 0
    for r in runs:
        if r["label"] not in r["intended"]:
            bad = bad + 1
    percent = 0
    if len(runs) > 0:
        percent = bad / len(runs) * 100
    lines.append(f"| {name} | {len(runs)} | {bad} | {percent:.1f}% |")


def get_delays(rows, runs):
    """라운드와 제스처마다 (처음 실행된 시각 - 처음 인식된 시각)을 구한다."""
    seen = {}       # (라운드, 제스처) → 처음 인식된 시각
    executed = {}   # (라운드, 제스처) → 처음 실행된 시각
    steps = []      # 측정한 (라운드, 제스처) 목록
    for r in rows:
        key = (r["round"], r["target"])
        if key not in steps:
            steps.append(key)
        if r["label"] == r["target"] and key not in seen:
            seen[key] = r["time"]
    for r in runs:
        key = (r["round"], r["target"])
        if r["label"] == r["target"] and key not in executed:
            executed[key] = r["time"]
    delays = []
    for key in executed:
        delays.append((executed[key] - seen[key]) * 1000)
    return delays, len(steps)


def show_total_delay(path, judge_ms):
    sends = []
    mc_ms = 0
    with open(path, encoding="utf-8") as f:
        for r in csv.reader(f):
            if r[0].startswith("LatencyTest-") and r[1] != "lost":
                sends.append(float(r[1]))
            if r[0] == "mcpi_getPos_mean_ms":
                mc_ms = float(r[1])
    send_ms = statistics.mean(sends)
    lines.append("## 4. 손동작 → 캐릭터 반응 전체 지연 (평균 합)\n")
    lines.append("| 구간 | 평균 |")
    lines.append("|---|---|")
    lines.append(f"| 판단 지연 (1초 70% 규칙) | {judge_ms:.0f}ms |")
    lines.append(f"| 전송 지연 (TAS → nCube → Mobius → MQTT) | {send_ms:.0f}ms |")
    lines.append(f"| 마인크래프트 명령 1번 | {mc_ms:.0f}ms |")
    lines.append(f"| **합계** | **{judge_ms + send_ms + mc_ms:.0f}ms** |\n")
    lines.append("판단 지연에는 라벨 기록 간격(0.2초)이 포함되어 있다.\n")


def show_tilt(rows):
    lines.append("## 5. 손목 기울기 값 (손바닥을 편 상태로 인식된 기록만)\n")
    lines.append("기울기 값 = 손목과 중지 시작 관절의 가로 차이 ÷ 세로 길이 (양수 오른쪽, 음수 왼쪽)\n")
    lines.append("| 목표 | 기록 수 | 최소 | 평균 | 최대 |")
    lines.append("|---|---|---|---|---|")
    palm = ["Open", "TiltLeft", "TiltRight"]
    for g in palm:
        values = []
        for r in rows:
            if r["phase"] == "measure" and r["target"] == g and r["label"] in palm:
                values.append(float(r["tilt"]))
        if len(values) > 0:
            lines.append(f"| {KOREAN[g]} ({g}) | {len(values)} | {min(values):.2f} | "
                         f"{statistics.mean(values):.2f} | {max(values):.2f} |")


# ---------------- 실행 ----------------
if len(sys.argv) < 2:
    print("사용법: python3 experiments/analyze.py <gesture_....csv> [latency_....csv]")
    sys.exit()

path = sys.argv[1]
rows = read_rows(path)
lines.append(f"# 실험 결과 ({path.split('/')[-1]})\n")

show_success(rows)

judged = run_judge(rows, True)
lines.append("## 2. 판단 조건(최근 1초 70%) 적용 전후 비교 (같은 라벨 기록 사용)\n")
lines.append(f"입력 라벨 {len(rows)}개 (약 {rows[-1]['time'] - rows[0]['time']:.0f}초)\n")
lines.append("| 규칙 | 실행된 동작 | 의도하지 않은 동작 | 비율 |")
lines.append("|---|---|---|---|")
show_rule("적용 전 (라벨이 바뀔 때마다 실행)", run_direct(rows))
show_rule("재실행 제한만 (1초)", run_judge(rows, False))
show_rule("적용 후 (1초 70% + 1초 재실행 제한)", judged)
lines.append("\n같은 제스처를 계속 들고 있으면 1초마다 다시 실행하므로 적용 후의 동작 수가 더 많을 수 있다.\n")

delays, step_count = get_delays(rows, judged)
lines.append("## 3. 판단 지연 (목표 제스처가 처음 인식된 때 → 동작 실행)\n")
lines.append(f"- 측정 구간 {step_count}개 중 실행됨 {len(delays)}개, 실행 안 됨 {step_count - len(delays)}개")
lines.append("  (이미 멈춘 상태에서 손바닥을 편 경우처럼 같은 상태라 실행을 생략한 것도 실행 안 됨에 들어간다)")
if len(delays) > 0:
    lines.append(f"- 판단 지연 평균 {statistics.mean(delays):.0f}ms, 중앙값 {statistics.median(delays):.0f}ms, "
                 f"최소 {min(delays):.0f}ms, 최대 {max(delays):.0f}ms\n")
    if len(sys.argv) >= 3:
        show_total_delay(sys.argv[2], statistics.mean(delays))

if "tilt" in rows[0]:   # 예전 기록에는 tilt 열이 없다
    show_tilt(rows)

text = "\n".join(lines)
print(text)
out_path = path.replace("gesture_", "summary_").replace(".csv", ".md")
with open(out_path, "w", encoding="utf-8") as f:
    f.write(text + "\n")
print(f"\n저장: {out_path}")
