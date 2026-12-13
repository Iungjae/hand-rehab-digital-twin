# -*- coding: utf-8 -*-
"""
손 재활 운동 코스 만들기
[수정] 수업 Section 3 의 mc.setBlocks 예제(블록 범위 채우기)를 여러 번 써서 길을 만든다

하늘 위 플랫폼에 유리벽으로 둘러싼 길을 만든다. 위에서 내려다본 모양:

    z
    0   [출발] 청금석
    |    검지로 걷기 (남쪽으로)
    8   ▀▀▀ 1칸 턱 → 브이로 점프
    |
   12~14 ── 오른쪽으로 회전(손목 오른쪽) → 서쪽으로
            ~~~ 물길 3칸 → 주먹으로 다리 놓기 (주먹 → 검지 반복)
            ── 왼쪽으로 회전(손목 왼쪽) → 남쪽으로
   22~24        [도착] 금 블록 → 완주

실행: python3 pc/build_course.py   (마인크래프트 서버를 켜고, 접속한 상태에서)
다시 처음부터 하려면 게임 채팅에 start 입력 (gesture_control.py 가 처리)
"""

from mcpi.minecraft import Minecraft

# ========= 코스 위치 (mcpi 좌표, RELATIVE) =========
BASE_X, BASE_Y, BASE_Z = 10, 30, -20   # 출발점 바닥 블록 좌표 (지면보다 약 30칸 위)
WALK_Y = BASE_Y + 1                    # 플레이어 발 높이

# ========= 블록 번호 =========
AIR, STONE, GLASS, WATER = 0, 1, 20, 9
STONE_BRICK, LAPIS, GOLD = 98, 22, 41

# ========= 코스 모양 (BASE 기준 x, z 범위) =========
# 각 구간은 (x1, x2, z1, z2): 그 안이 걸어 다니는 길
PATH_A = (-1, 1, 0, 14)       # 출발 → 남쪽 직선
PATH_B = (-16, 1, 12, 14)     # 서쪽 직선 (물길 포함)
PATH_C = (-16, -14, 12, 24)   # 남쪽 직선 → 도착
STEP   = (-1, 1, 8, 8)        # 1칸 턱
WATER_AREA = (-8, -6, 12, 14) # 물길 3칸
START_AREA = (-1, 1, 0, 1)    # 출발 표시 (청금석)
GOAL_AREA  = (-16, -14, 22, 24)  # 도착 (금 블록)
OUTER = (-17, 2, -1, 25)      # 코스 전체 (벽 포함)

# gesture_control.py 가 완주 판정에 쓰는 실제 좌표
GOAL_X1, GOAL_X2 = BASE_X + GOAL_AREA[0], BASE_X + GOAL_AREA[1]
GOAL_Z1, GOAL_Z2 = BASE_Z + GOAL_AREA[2], BASE_Z + GOAL_AREA[3]
START_POS = (BASE_X + 0.5, WALK_Y, BASE_Z + 0.5)   # 출발 위치 (블록 가운데)
START_YAW = 0                                       # 남쪽(+z)을 바라봄


def fill(mc, area, y1, y2, block_id):
    """BASE 기준 (x1, x2, z1, z2) 범위의 y1~y2 높이를 한 블록으로 채운다."""
    x1, x2, z1, z2 = area
    mc.setBlocks(BASE_X + x1, y1, BASE_Z + z1, BASE_X + x2, y2, BASE_Z + z2, block_id)


def reset_course(mc, pid):
    """물길을 다시 채우고 플레이어를 출발점으로 보낸다 (다시 시작할 때)."""
    fill(mc, WATER_AREA, BASE_Y, BASE_Y, WATER)
    mc.entity.setPos(pid, START_POS[0], START_POS[1], START_POS[2])
    mc.entity.setRotation(pid, START_YAW)


def build_course(mc):
    # 1) 코스 자리를 비운다 (다시 지을 때 남은 블록 정리)
    fill(mc, OUTER, BASE_Y - 1, BASE_Y + 5, AIR)
    # 2) 바닥 (돌) + 물길 아래 받침
    fill(mc, OUTER, BASE_Y - 1, BASE_Y - 1, STONE)
    fill(mc, OUTER, BASE_Y, BASE_Y, STONE)
    # 3) 벽: 전체를 유리로 채운 뒤 길 부분만 비운다 (높이 3칸)
    fill(mc, OUTER, WALK_Y, WALK_Y + 2, GLASS)
    fill(mc, PATH_A, WALK_Y, WALK_Y + 2, AIR)
    fill(mc, PATH_B, WALK_Y, WALK_Y + 2, AIR)
    fill(mc, PATH_C, WALK_Y, WALK_Y + 2, AIR)
    # 4) 구간 장치
    fill(mc, STEP, WALK_Y, WALK_Y, STONE_BRICK)        # 1칸 턱
    fill(mc, WATER_AREA, BASE_Y, BASE_Y, WATER)        # 물길
    fill(mc, START_AREA, BASE_Y, BASE_Y, LAPIS)        # 출발
    fill(mc, GOAL_AREA, BASE_Y, BASE_Y, GOLD)          # 도착


if __name__ == "__main__":
    mc = Minecraft.create()
    build_course(mc)
    print(f"코스 완성: 출발 {START_POS}, 도착 x {GOAL_X1}~{GOAL_X2}, z {GOAL_Z1}~{GOAL_Z2}")
    mc.postToChat("[course] 재활 코스 완성! 채팅에 start 를 입력하면 출발점으로 이동")
    try:
        ids = mc.getPlayerEntityIds()
        if ids:
            reset_course(mc, ids[0])
            print("플레이어를 출발점으로 이동")
    except Exception as e:
        print(f"플레이어 이동 실패 (접속 전?): {e}")
