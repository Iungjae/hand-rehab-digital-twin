# 손 제스처 판정 규칙 (hand_gesture.py 와 실험용 measure_gesture.py 가 같이 쓴다)
# 손 관절 21개 좌표(hand)를 받아 제스처 라벨을 돌려준다.
#
# [추가] 수업에서는 표정 모델이 라벨을 바로 알려 줬다 (emotion_dict).
#        MediaPipe 는 관절 좌표만 주므로, 좌표를 if 문으로 비교해 라벨을 정한다.
#
# 관절 번호 (MediaPipe 공식 문서): 0 손목, 9 중지 시작
#   검지 6·8, 중지 10·12, 약지 14·16, 새끼 18·20 (앞이 둘째 마디, 뒤가 손끝)

TILT_RATIO = 0.2   # 손목 기울기 판정 기준 (가로 차이가 세로 길이의 20% 넘으면 기울임, 실측으로 0.6 → 0.2)


def dist2(a, b):
    # 두 관절 사이 거리의 제곱 (크기 비교만 하므로 제곱근은 생략)
    return (a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y)


def is_finger_open(hand, tip, middle):
    # 손끝(tip)이 둘째 마디(middle)보다 손목에서 더 멀면 펴진 손가락
    wrist = hand[0]
    return dist2(hand[tip], wrist) > dist2(hand[middle], wrist)


def get_tilt(hand):
    # 손목 기울기 값: 손목(0)과 중지 시작 관절(9)의 가로(x) 차이 ÷ 세로(y) 길이
    #   0 이면 똑바로, 양수면 오른쪽, 음수면 왼쪽으로 기울어짐 (실험에서 기준값을 정할 때도 쓴다)
    dx = hand[9].x - hand[0].x
    dy = hand[0].y - hand[9].y
    if dy <= 0.001:          # 손이 옆으로 누운 경우 (나누기 0 방지)
        return 0
    return dx / dy


def get_gesture(hand):
    index = is_finger_open(hand, 8, 6)
    middle = is_finger_open(hand, 12, 10)
    ring = is_finger_open(hand, 16, 14)
    pinky = is_finger_open(hand, 20, 18)

    if index and middle and ring and pinky:
        # 손바닥을 편 상태 → 손목 기울기 확인
        tilt = get_tilt(hand)
        if tilt > TILT_RATIO:
            return 'TiltRight'
        if tilt < -TILT_RATIO:
            return 'TiltLeft'
        return 'Open'
    if index and middle and not ring and not pinky:
        return 'Victory'
    if index and not middle and not ring and not pinky:
        return 'Point'
    if not index and not middle and not ring and not pinky:
        return 'Fist'
    return 'Unknown'
