# [수정] Freeboard 프리셋 만들기 (수업 03강 대시보드 방식: JSON 데이터소스 + Text 위젯)
# 실행하면 exercise_dashboard.json 이 생긴다. Freeboard 화면에서 LOAD FREEBOARD 로 불러온다.
import json

HOST = "localhost"          # Freeboard 를 여는 PC(Mobius 서버)에서 보면 localhost
AE = "iungjae_demo"


def source(name, cnt):
    return {"name": name, "type": "JSON", "settings": {
        "url": f"http://{HOST}:7579/Mobius/{AE}/{cnt}/la",
        "use_thingproxy": False, "refresh": 1, "method": "GET",
        "headers": [{"name": "Accept", "value": "application/json"},
                    {"name": "X-M2M-RI", "value": "12345"},
                    {"name": "X-M2M-Origin", "value": "S" + AE}]}}


def text(title, value, size="regular", units="", sparkline=False):
    return {"type": "text_widget", "settings": {
        "title": title, "size": size, "value": value,
        "sparkline": sparkline, "animate": True, "units": units}}


HAND = 'datasources["hand gesture"]["m2m:cin"]["con"]'
LOG = 'datasources["exercise log"]["m2m:cin"]["con"]'

panes = [
    {"title": "손 인식 (실시간)", "col": {"3": 1}, "row": {"3": 1}, "col_width": 1, "widgets": [
        text("지금 인식된 제스처", HAND, "big"),
    ]},
    {"title": "최근 실행된 동작", "col": {"3": 1}, "row": {"3": 5}, "col_width": 1, "widgets": [
        text("동작", LOG + '["name"]', "big"),
        text("제스처", LOG + '["gesture"]'),
    ]},
    {"title": "운동 횟수 (이번 세션)", "col": {"3": 2}, "row": {"3": 1}, "col_width": 1, "widgets": [
        text("전체", LOG + '["total"]', "big", "회", True),
        text("걷기 (검지)", LOG + '["counts"]["walk"]', units="회"),
        text("점프 (브이)", LOG + '["counts"]["jump"]', units="회"),
        text("블록 놓기 (주먹)", LOG + '["counts"]["place"]', units="회"),
        text("왼쪽 회전 (손목 왼쪽)", LOG + '["counts"]["turn_left"]', units="회"),
        text("오른쪽 회전 (손목 오른쪽)", LOG + '["counts"]["turn_right"]', units="회"),
        text("멈춤 (손바닥)", LOG + '["counts"]["stop"]', units="회"),
    ]},
    {"title": "코스 기록", "col": {"3": 3}, "row": {"3": 1}, "col_width": 1, "widgets": [
        text("마지막 완주 시간", LOG + '["last_finish"]', "big", "초"),
        text("완주 횟수", LOG + '["counts"]["finish"]', units="회"),
    ]},
]

preset = {"version": 1, "allow_edit": True, "plugins": [], "columns": 3,
          "datasources": [source("hand gesture", "hand_gesture"), source("exercise log", "exercise_log")],
          "panes": panes}

with open("exercise_dashboard.json", "w", encoding="utf-8") as f:
    json.dump(preset, f, ensure_ascii=False, indent=2)
print("exercise_dashboard.json 생성")
