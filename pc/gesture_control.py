# -*- coding: utf-8 -*-
"""
Mobius MQTT 알림 → 손 제스처 판단 → Minecraft 캐릭터 조작 → 운동 기록 저장

수업 코드 "Section 5. 표정인식 AIoT 디바이스를 활용한 Minecraft 제어.py" 를 고쳐서 만들었다.
  [수업] 수업 코드 거의 그대로   [수정] 수업 코드를 고침   [추가] 새로 넣음

  [수업] Mobius/MQTT 설정, MQTT 알림 받기(on_message)        ← Section 5
  [수정] 구독 생성: 이미 있으면 지우고 다시 만들기             ← Section 5 + Section 4
  [수정] 감정 → 블록 표를 제스처 → 동작 표로 바꿈              ← Section 5
  [수정] 점프·이동(setPos), 채팅 명령 start                   ← Section 3 의 jump, come
  [수정] 블록 놓기(setBlock): 머리 위 대신 발 앞 바닥에         ← Section 5
  [추가] 판단 규칙 (최근 1초 중 70% 이상, 1초 재실행 제한)
  [추가] 운동 기록을 exercise_log 컨테이너에 저장

인지(라벨 수신) → 판단(judge) → 실행(run_action) → 피드백(채팅, save_log)
"""

import json
import math
import time
import requests
import paho.mqtt.client as mqtt
from mcpi.minecraft import Minecraft
from build_course import reset_course, GOAL_X1, GOAL_X2, GOAL_Z1, GOAL_Z2, WALK_Y

# ========= [수업] Mobius / MQTT 설정 =========
MOBIUS_HOST = "127.0.0.1"
HTTP_PORT   = 7579
CSE_BASE    = "Mobius"
CSE_ID      = "Mobius2"

MQTT_HOST   = "127.0.0.1"
MQTT_PORT   = 1883

AE_NAME     = "iungjae_demo"
AE_ID       = f"S{AE_NAME}"
CLIENT_ID   = "hand_gesture_control"

CNT_NAME    = "hand_gesture"    # 제스처 라벨이 들어오는 컨테이너
LOG_CNT     = "exercise_log"    # 운동 기록을 저장할 컨테이너
SUB_RN      = "sub_hand"

# ========= Minecraft 설정 =========
PLAYER_NAME  = "Iungjae"        # 게임에서 tab 키로 확인한 플레이어 이름
BRIDGE_BLOCK = 5                # 주먹으로 놓는 블록 (5 = 참나무 판자)
# 지나갈 수 있는 블록: 0 공기, 8·9 물, 6 묘목, 31 풀, 32 마른 덤불, 37·38 꽃, 78 눈 조각, 175 큰 꽃·큰 풀
PASS_BLOCKS  = [0, 8, 9, 6, 31, 32, 37, 38, 78, 175]

mc = Minecraft.create()  # 동일 PC면 기본값(=localhost,4711)

# ========= [추가] 움직임 설정 (한 번에 순간이동하지 않고 조금씩 나눠 움직인다) =========
TICK       = 0.05   # 0.05초마다 한 번씩 움직인다 (1초에 20번)
WALK_STEP  = 0.25   # 한 걸음 0.25칸 (서버 응답 포함 한 걸음 약 0.067초 → 1초에 약 3.7칸, 실제 걷기와 비슷)
TURN_STEPS = 10     # 90도 회전을 10번에 나눠서
LOOK_DOWN  = 50     # 블록을 놓을 때 내려다보는 각도 (0 = 정면, 90 = 바로 아래)
JUMP_HEIGHT = [0.5, 0.9, 1.2, 1.3, 1.3, 1.3, 1.3, 1.3, 1.3, 1.3]  # 점프 높이 (10번에 나눠 앞으로 2칸, 처음에 빨리 올라가 턱에 걸리지 않게)

# ========= [추가] 판단 규칙 설정 =========
WINDOW     = 1.0   # 최근 1초 동안의 라벨을 본다
RATIO      = 0.7   # 같은 제스처가 70% 이상이면 확정
MIN_COUNT  = 3     # 1초 동안 라벨이 3개 미만이면 판단하지 않음 (0.2초마다 오면 보통 5개)
COOLDOWN   = 1.0   # 같은 동작은 1초 안에 다시 실행하지 않음

# ========= [수정] 제스처 → 동작 매핑 (Section 5 의 감정 → 블록 매핑) =========
GESTURE_ACTIONS = {
    "Open":      "stop",        # 손바닥 펴기 → 멈춤
    "Point":     "walk",        # 검지 하나 → 걷기 시작 (멈출 때까지 계속 걷는다)
    "Victory":   "jump",        # 브이 → 점프 (앞으로 2칸, 위로 1칸 남짓)
    "Fist":      "place",       # 주먹 → 발 앞 바닥에 블록 놓기
    "TiltLeft":  "turn_left",   # 손목 왼쪽 → 왼쪽으로 90도 회전
    "TiltRight": "turn_right",  # 손목 오른쪽 → 오른쪽으로 90도 회전
    "NoHand":    "stop",        # 손이 안 보이면 멈춤 (운동 기록은 안 함)
}

# 채팅에 보여줄 한글 이름
ACTION_NAMES = {
    "stop": "멈춤", "walk": "걷기", "jump": "점프",
    "place": "블록 놓기", "turn_left": "왼쪽 회전", "turn_right": "오른쪽 회전",
    "finish": "완주",
}

# ========= 판단·실행에 쓰는 변수 =========
recent = []          # 최근에 받은 (받은 시각, 라벨) 목록
last_run = {}        # 동작별 마지막 실행 시각
last_action = ""     # 마지막으로 확정한 동작
counts = {"stop": 0, "walk": 0, "jump": 0, "place": 0,
          "turn_left": 0, "turn_right": 0, "finish": 0}   # 동작별 누적 횟수 (이번 실행 동안)

walking = False      # 지금 걷는 중인지
walk_dx, walk_dz = 0, 1   # 걷는 방향 (걷기 시작·회전할 때만 정함)
checked_tile = None  # 지나가도 되는지 이미 확인한 앞 칸
last_finish = 0      # 마지막 완주 시간(초), 대시보드에 계속 보여 주려고 기록마다 넣는다
finished = False     # 이미 완주했는지 (start 를 입력할 때까지 완주를 다시 기록하지 않음)
course_start = None  # 코스 출발 시각 (완주 시간 계산용, 처음 걷기 시작할 때 잰다)
next_action = ""     # 메인 루프가 실행할 동작 (MQTT 알림에서 정해 줌)
next_msg = ""        # 메인 루프가 채팅에 띄울 문구


def get_player_id():
    """플레이어 이름으로 엔티티 ID 가져오기 (Section 3 방식)."""
    return mc.getPlayerEntityId(PLAYER_NAME)


def snap(yaw):
    """방향을 가장 가까운 동서남북 각도(0, 90, 180, 270 ...)로 맞춘다."""
    return round(yaw / 90) * 90


def get_front(yaw):
    """플레이어가 바라보는 방향을 x, z 이동량으로 바꾼다.
    Minecraft 방향: 0도 = 남(+z), 90도 = 서(-x), 180도 = 북(-z), 270도 = 동(+x)
    """
    yaw = yaw % 360
    if 45 <= yaw < 135:
        return -1, 0
    elif 135 <= yaw < 225:
        return 0, -1
    elif 225 <= yaw < 315:
        return 1, 0
    else:
        return 0, 1


# ========= [수정] 캐릭터 동작 (Section 3 의 setPos, setBlock 을 이용) =========
def turn(pid, angle):
    """현재 방향에서 angle 만큼 10번에 나눠 부드럽게 돈다. 끝 방향은 동서남북에 맞춘다."""
    start = mc.entity.getRotation(pid)
    target = snap(start) + angle
    for i in range(TURN_STEPS):
        mc.entity.setRotation(pid, start + (target - start) * (i + 1) / TURN_STEPS)
        time.sleep(TICK)
    return target


def jump(pid):
    """10번에 나눠 앞으로 2칸 가면서 위로 올라간다. 내려오는 것은 게임의 중력이 처리."""
    pos = mc.entity.getPos(pid)
    dx, dz = get_front(mc.entity.getRotation(pid))
    for i in range(len(JUMP_HEIGHT)):
        move = 2 * (i + 1) / len(JUMP_HEIGHT)
        mc.entity.setPos(pid, pos.x + dx * move, pos.y + JUMP_HEIGHT[i], pos.z + dz * move)
        time.sleep(TICK)


def look(pid, pitch):
    """시선을 위아래로 부드럽게 바꾼다 (0 = 정면, 양수 = 아래)."""
    start = mc.entity.getPitch(pid)
    for i in range(TURN_STEPS):
        mc.entity.setPitch(pid, start + (pitch - start) * (i + 1) / TURN_STEPS)
        time.sleep(TICK)


def place(pid):
    """발 앞을 내려다보고, 한 칸 아래(바닥)에 블록 → 물길 위에 다리를 놓는다."""
    look(pid, LOOK_DOWN)
    pos = mc.entity.getTilePos(pid)
    dx, dz = get_front(mc.entity.getRotation(pid))
    mc.setBlock(pos.x + dx, pos.y - 1, pos.z + dz, BRIDGE_BLOCK)


def stop_walking(msg):
    """걷기를 멈추고 이유를 채팅에 보여 준다."""
    global walking
    walking = False
    mc.postToChat(msg)


def walk_step(pid):
    """걷는 중에 계속 불려서 한 걸음(0.25칸)씩 앞으로 간다."""
    global checked_tile

    # 1) 지금 위치에서 한 걸음 앞 좌표를 구한다
    pos = mc.entity.getPos(pid)
    next_x = pos.x + walk_dx * WALK_STEP
    next_z = pos.z + walk_dz * WALK_STEP

    # 2) 몸 앞(0.3칸)이 닿는 칸. math.floor 는 소수점을 버려 블록 좌표로 바꾼다
    x = math.floor(next_x + walk_dx * 0.3)
    y = math.floor(pos.y)
    z = math.floor(next_z + walk_dz * 0.3)

    # 3) 새로운 칸이면 바닥, 발, 머리 높이의 블록 3개를 확인한다
    if checked_tile != (x, y, z):
        ground, foot, head = mc.getBlocks(x, y - 1, z, x, y + 1, z)
        if foot not in PASS_BLOCKS or head not in PASS_BLOCKS:
            stop_walking("[hand] 앞이 막혀서 멈춤 (턱이면 브이, 모퉁이면 손목 기울이기)")
            return
        if ground == 8 or ground == 9:
            stop_walking("[hand] 앞에 물길! 주먹으로 다리를 놓고 검지로 건너기")
            return
        checked_tile = (x, y, z)

    # 4) 한 걸음 이동
    mc.entity.setPos(pid, next_x, pos.y, next_z)

    # 5) 도착 칸(금 블록)에 들어서면 완주
    x = math.floor(next_x)
    z = math.floor(next_z)
    if not finished and y == WALK_Y and GOAL_X1 <= x <= GOAL_X2 and GOAL_Z1 <= z <= GOAL_Z2:
        finish()


def finish():
    """완주: 걷기를 멈추고 걸린 시간을 채팅과 exercise_log 에 남긴다."""
    global walking, course_start, last_finish, finished
    walking = False
    finished = True
    seconds = int(time.time() - course_start)
    last_finish = seconds
    course_start = None   # 다음 도전은 다시 걷기 시작할 때부터 잰다
    counts["finish"] = counts["finish"] + 1
    mc.postToChat(f"[course] 완주! 걸린 시간 {seconds}초 (채팅에 start 를 입력하면 다시 시작)")
    print(f"[FINISH] {seconds}초")
    save_log("Goal", "finish", seconds)


def check_chat(pid):
    """채팅에 start 를 입력하면 출발점으로 이동 (Section 3 의 Chat 이벤트 방식)."""
    global walking, course_start, last_action, finished
    chatEvents = mc.events.pollChatPosts()
    for chatEvent in chatEvents:
        if chatEvent.message.lower() == "start":
            walking = False
            last_action = "stop"
            reset_course(mc, pid)
            course_start = None
            finished = False
            mc.postToChat("[course] 출발! 검지를 펴서 걷기 시작")


def run_action(pid, action):
    """MQTT 알림에서 확정된 동작을 메인 루프에서 실행한다."""
    global walking, walk_dx, walk_dz, checked_tile, course_start
    if action == "walk":
        # 걷기 시작할 때 방향을 동서남북에 맞추고 걷는 방향을 정해 둔다
        if course_start is None:
            course_start = time.time()   # 처음 걷기 시작할 때부터 완주 시간을 잰다
        yaw = snap(mc.entity.getRotation(pid))
        mc.entity.setRotation(pid, yaw)
        look(pid, 0)   # 다시 정면을 본다
        walk_dx, walk_dz = get_front(yaw)
        checked_tile = None
        walking = True
    elif action == "stop":
        walking = False
    elif action == "jump":
        jump(pid)
        checked_tile = None
    elif action == "place":
        place(pid)
    elif action == "turn_left":
        walk_dx, walk_dz = get_front(turn(pid, -90))
        checked_tile = None
    elif action == "turn_right":
        walk_dx, walk_dz = get_front(turn(pid, 90))
        checked_tile = None


# ========= [추가] 운동 기록 저장 (Section 4 의 requests 방식으로 exercise_log 에 cin 생성) =========
def save_log(gesture, action, seconds=None):
    url = f"http://{MOBIUS_HOST}:{HTTP_PORT}/{CSE_BASE}/{AE_NAME}/{LOG_CNT}"
    headers = {
        "Accept": "application/json",
        "X-M2M-RI": "ri-log",
        "X-M2M-Origin": AE_ID,
        "Content-Type": "application/vnd.onem2m-res+json; ty=4",
    }
    # Freeboard 는 마지막 기록 하나만 읽으므로 동작별 누적 횟수(counts)도 매번 같이 넣는다
    con = {
        "gesture": gesture,
        "action": action,
        "name": ACTION_NAMES[action],
        "count": counts[action],
        "counts": counts,
        "total": sum(counts.values()) - counts["finish"],   # 완주는 동작 횟수에서 뺀다
        "last_finish": last_finish,
    }
    if seconds is not None:
        con["seconds"] = seconds   # 완주 기록에만 걸린 시간을 넣는다
    payload = {"m2m:cin": {"con": con}}
    try:
        res = requests.post(url, headers=headers, json=payload, timeout=5)
        print(f"[LOG] {con} → {res.status_code}")
    except Exception as e:
        print(f"[LOG-ERROR] {e}")


# ========= [추가] 판단 =========
def judge(label):
    """최근 1초 라벨 중 같은 제스처가 70% 이상이면 동작을 확정한다.
    실제 캐릭터 조작은 메인 루프가 next_action 을 보고 실행한다."""
    global last_action, next_action, next_msg
    now = time.time()

    # 1) 새 라벨을 넣고 1초보다 오래된 라벨은 버린다
    recent.append((now, label))
    while recent[0][0] < now - WINDOW:
        recent.pop(0)

    # 2) 라벨이 너무 적으면 판단하지 않음
    if len(recent) < MIN_COUNT:
        return

    # 3) 방금 받은 라벨이 최근 1초에서 몇 % 인지 계산
    same = 0
    for t, l in recent:
        if l == label:
            same = same + 1
    if same / len(recent) < RATIO:
        return

    # 4) 매핑에 없는 라벨(Unknown)은 실행하지 않음
    if label not in GESTURE_ACTIONS:
        return
    action = GESTURE_ACTIONS[label]

    # 5) 이미 같은 상태면 다시 하지 않음 (멈춘 상태에서 멈춤, 걷는 중에 걷기)
    #    벽에 막혀 멈춘 뒤 검지를 계속 들고 있어도 다시 걷지 않는다 (다른 동작을 한 뒤 검지)
    if action == "stop" and last_action == "stop":
        return
    if action == "walk" and (walking or last_action == "walk"):
        return

    # 6) 같은 동작은 1초 안에 다시 실행하지 않음
    if now - last_run.get(action, 0) < COOLDOWN:
        return
    last_run[action] = now
    last_action = action

    # 7) 메인 루프에 실행을 맡기고 운동 기록 저장
    if label == "NoHand":
        next_msg = "[hand] 손이 보이지 않아 멈춤"
        next_action = action
        print("[ACT] NoHand → stop")
        return

    counts[action] = counts[action] + 1
    next_msg = f"[hand] {label} → {ACTION_NAMES[action]} ({counts[action]}회)"
    next_action = action
    print(f"[ACT] {label} → {action} ({counts[action]})")
    save_log(label, action)


# ========= [수정] Mobius 구독 생성 (Section 5 코드 + Section 4 처럼 이미 있으면 지우고 다시 만듦) =========
def ensure_subscription():
    url = f"http://{MOBIUS_HOST}:{HTTP_PORT}/{CSE_BASE}/{AE_NAME}/{CNT_NAME}"
    headers = {
        "Accept": "application/json",
        "X-M2M-RI": "ri-sub",
        "X-M2M-Origin": AE_ID,
        "Content-Type": "application/vnd.onem2m-res+json; ty=23",
    }
    payload = {
        "m2m:sub": {
            "rn": SUB_RN,
            "enc": {"net": [3]},  # CIN create 알림
            "nu": [f"mqtt://{MQTT_HOST}/{AE_ID}?ct=json"],
            "exc": 0,
        }
    }
    res = requests.post(url, headers=headers, json=payload, timeout=5)
    if res.status_code == 409:
        print("[SUB] already exists → delete and create again")
        requests.delete(url + "/" + SUB_RN, headers=headers, timeout=5)
        res = requests.post(url, headers=headers, json=payload, timeout=5)
    if res.status_code == 201:
        print("[SUB] created")
    else:
        print(f"[SUB-ERROR] {res.status_code} {res.text}")


# ========= [수업] MQTT 콜백 =========
def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())
        cin = payload["pc"]["m2m:sgn"]["nev"]["rep"]["m2m:cin"]
        label = str(cin["con"]).strip()
        print(f"[NOTI] Gesture = {label}")
        if label:
            judge(label)
    except Exception as e:
        print("[PARSE-ERROR]", e)


# ========= [수정] 실행 (loop_forever 대신 Section 4 의 loop_start + while 루프) =========
if __name__ == "__main__":
    ensure_subscription()

    client = mqtt.Client(client_id=CLIENT_ID, clean_session=True)
    client.on_message = on_message
    client.connect(MQTT_HOST, MQTT_PORT, 60)

    topic = f"/oneM2M/req/{CSE_ID}/{AE_ID}/json"
    client.subscribe(topic, qos=0)
    print(f"[MQTT] Subscribed : {topic}")
    client.loop_start()  # 알림 수신은 백그라운드에서 (Section 4 와 같음)

    mc.postToChat("[hand] 손 제스처 조작 시작")

    # 플레이어 ID 는 처음에 한 번만 가져온다 (접속할 때까지 기다림)
    pid = None
    while pid is None:
        try:
            pid = get_player_id()
        except Exception:
            print(f"[MC] {PLAYER_NAME} 접속을 기다리는 중...")
            time.sleep(3)

    # 메인 루프: 확정된 동작을 실행하고, 걷는 중이면 조금씩 앞으로
    while True:
        try:
            if next_action != "":
                action = next_action
                next_action = ""
                mc.postToChat(next_msg)
                run_action(pid, action)
            if walking:
                walk_step(pid)   # getPos 가 약 0.05초 걸려서 따로 쉬지 않는다
            else:
                check_chat(pid)  # 멈춰 있을 때만 채팅 확인 (이것도 약 0.05초 걸림)
        except Exception as e:
            print(f"[MC-ERROR] {e}")
            time.sleep(1)
            try:
                pid = get_player_id()   # 다시 접속했으면 ID 가 바뀌었을 수 있음
            except Exception:
                pass
