# 손 제스처 인식 기반 재활 운동 게임화 디지털 트윈

웹캠으로 손 제스처를 인식해 Minecraft 캐릭터를 움직이고, 수행한 동작을 IoT 서버(Mobius)에 운동 기록으로 저장하는 시스템입니다.
한신대학교 "자율지능 IoT 시스템" 기말 프로젝트이며, 수업 실습 코드를 고치고 발전시켜 만들었습니다.

**시연 영상 (2분):** https://youtu.be/fZgjfe3V2Tg

> 재활 운동에 흥미를 더하기 위한 프로토타입입니다. 의료 효과는 검증하지 않았습니다.

## 시스템 구성

```mermaid
flowchart LR
    subgraph RPi["Raspberry Pi 5 (AIoT 디바이스)"]
        A["웹캠 + MediaPipe<br/>hand_gesture.py"] -->|TAS 소켓 3105| B["nCube-Thyme"]
    end
    subgraph PC["PC (Mac)"]
        C["Mobius 서버<br/>hand_gesture, exercise_log"]
        D["판단·제어<br/>gesture_control.py"]
        E["Minecraft 서버"]
        F["리소스브라우저<br/>Freeboard"]
    end
    B -->|HTTP 7579| C
    C -->|MQTT 구독 알림| D
    D -->|mcpi| E
    D -->|운동 기록 저장| C
    C --> F
```

1. **인지**: 손 관절 21개 좌표로 제스처를 판정해 0.2초마다 `hand_gesture` 컨테이너에 저장
2. **판단**: 최근 1초 라벨 중 같은 제스처가 70% 이상이면 동작으로 확정, 같은 동작은 1초 안에 다시 실행하지 않음
3. **실행**: 확정된 동작으로 캐릭터를 움직임
4. **피드백**: 게임 채팅에 결과를 보여 주고 `exercise_log` 컨테이너에 횟수를 저장

## 제스처와 동작

| 손 모양 | 라벨 | 캐릭터 동작 |
|---|---|---|
| 손바닥 펴기 | `Open` | 멈춤 |
| 검지 하나 | `Point` | 걷기 |
| 브이 | `Victory` | 점프 |
| 주먹 | `Fist` | 발 앞에 블록 놓기 |
| 손목 왼쪽 기울이기 | `TiltLeft` | 왼쪽으로 90도 회전 |
| 손목 오른쪽 기울이기 | `TiltRight` | 오른쪽으로 90도 회전 |
| 손이 안 보임 | `NoHand` | 멈춤 (기록하지 않음) |

## 폴더

| 위치 | 내용 |
|---|---|
| `device/hand_gesture.py` | 손 제스처 인식과 전송 |
| `device/gesture_rules.py` | 관절 좌표로 제스처를 정하는 규칙 |
| `device/measure_gesture.py` | 인식 성공률 측정 |
| `device/ncube/` | nCube-Thyme 2.3.3 (KETI, BSD-3-Clause), `conf.js` 수정 |
| `pc/gesture_control.py` | 판단, 캐릭터 조작, 운동 기록 저장 |
| `pc/build_course.py` | 연습 코스 만들기 |
| `dashboard/` | Freeboard 대시보드 파일 |
| `experiments/` | 지연 측정, 결과 분석, 측정 기록 |

## 수업 코드에서 바꾼 점

| 이 프로젝트 | 바탕이 된 수업 코드 | 바꾼 점 |
|---|---|---|
| `hand_gesture.py` | `facial_recognition.py` | 표정 모델 → MediaPipe Hand Landmarker, 0.2초마다 전송 |
| `ncube/conf.js` | `conf.js` | 컨테이너를 `hand_gesture`, `exercise_log`로 변경 |
| `gesture_control.py` | Section 5 표정인식 Minecraft 제어 | 감정 → 블록 대신 제스처 → 캐릭터 동작, 판단 규칙과 운동 기록 추가 |
| 구독 다시 만들기, `loop_start` | Section 4 (MQTT) | 같은 방식 사용 |
| 이동, 점프, 채팅 명령 | Section 3 | 한 번에 옮기지 않고 조금씩 나눠 이동 |
| `build_course.py` | Section 3 `setBlocks` | 여러 번 사용해 코스 제작 |

코드 안에도 `[수업]`, `[수정]`, `[추가]`로 표시했습니다.

## 실행 환경

| 장비 | 프로그램 |
|---|---|
| Raspberry Pi 5 | Debian 13, Python 3.11.9, Node.js 24, MediaPipe 1.2.3, USB 웹캠 |
| PC (Mac) | Mobius 2.4.36, MySQL 8.0, Mosquitto 2.1.2, Python 3.13 |
| Minecraft | Spigot 26.3 + RaspberryJuice 1.12.1 (포트 4711) |

## 설치

Raspberry Pi에서 `device` 폴더로 이동한 뒤 실행합니다.

```bash
python3.11 -m venv env_hand
./env_hand/bin/pip install -r requirements.txt
cd ncube && npm install
```

`device/ncube/conf.js`의 `cse.host`를 Mobius 서버 PC의 IP로 바꿉니다.

PC에서는 다음을 설치합니다.

```bash
pip install -r pc/requirements.txt
```

`pc/gesture_control.py`와 `experiments/measure_latency.py`에 있는 플레이어 이름(`Iungjae`)을 자신의 Minecraft 이름으로 바꿉니다.

## 실행 순서

1. PC: MySQL, Mosquitto, Mobius, Minecraft 서버를 켜고 게임에 접속
2. Raspberry Pi: `device/ncube`에서 `node thyme.js`
3. PC: `python3 pc/build_course.py` (코스는 처음 한 번만 만들면 됨. 공중의 정해진 자리를 비우고 짓기 때문에 월드를 먼저 백업)
4. PC: `python3 pc/gesture_control.py`
5. Raspberry Pi: `device`에서 `./env_hand/bin/python hand_gesture.py`
6. PC: oneM2M Resource Browser에 `http://127.0.0.1:7579`, `/Mobius/iungjae_demo`를 입력하고 Start
7. 게임 채팅에 `start`를 입력하면 출발점에서 시작

서버 없이 손 인식만 확인하려면 `hand_gesture.py -n -d`로 실행합니다.

## 실험 결과 (Raspberry Pi 5, 한 사람이 측정)

| 항목 | 손을 멈춘 조건 | 손을 흔드는 조건 |
|---|---|---|
| 처리 속도 | 27.7 FPS | 26.5 FPS |
| 제스처 인식 성공률 | 100% (419/419) | 63.1% (263/417) |
| 의도하지 않은 동작: 판단 조건 없음 | 4번 | 84번 |
| 의도하지 않은 동작: 1초 재실행 제한만 | 4번 | 61번 |
| 의도하지 않은 동작: 70% 규칙까지 적용 | 1번 | 5번 |

손을 멈춘 조건에서 손동작부터 캐릭터 반응까지 약 720ms로 추정했습니다(판단 646ms, 전송 24ms, Minecraft 명령 50ms의 합).

손목 기울기 기준값은 Mac에서 먼저 측정해 0.6에서 0.2로 정했고, 위 표는 그 기준으로 Raspberry Pi에서 다시 측정한 값입니다.

```bash
python3 experiments/analyze.py experiments/results/gesture_rpi_normal_20261213_171400.csv experiments/results/latency_20261213_170736.csv
```

## 한계

- 한 사람이 측정한 결과라 다른 사용자에게 같은 성능을 보장하지 않습니다.
- 한 손만 인식하며, 손을 빠르게 움직이면 검지 인식률이 23.2%까지 떨어졌습니다.
- 1초를 지켜보고 판단하므로 반응이 바로 나타나지 않습니다.

## AI 도구 사용

코드 작성과 수정, 실험 설계 제안, 측정 결과 분석, 이 문서 작성에 Claude Code를 사용했습니다.
프로젝트 방향과 제안받은 선택지(동작 방식, 기준값 등)는 직접 결정했고, 손 제스처 측정과 실제 동작 확인도 직접 했습니다.

## 사용한 오픈소스

- [MediaPipe Hand Landmarker](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker) (`device/models/hand_landmarker.task`)
- [Mobius](https://github.com/IoTKETI/Mobius), [nCube-Thyme-Nodejs](https://github.com/IoTKETI/nCube-Thyme-Nodejs)
- [RaspberryJuice](https://github.com/zhuowei/RaspberryJuice)
- [Freeboard](https://github.com/Freeboard/freeboard)
