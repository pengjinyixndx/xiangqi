"""纯 Python 象棋走法生成 + perft 速度探针（仅用于评估可行性，非最终引擎）。"""
import time

CH = {'k': 1, 'a': 2, 'b': 3, 'n': 4, 'r': 5, 'c': 6, 'p': 7}
INIT_ROWS = ["rnbakabnr", "9", "1c5c1", "p1p1p1p1p", "9",
             "9", "P1P1P1P1P", "1C5C1", "9", "RNBAKABNR"]


def parse(rows):
    b = [0] * 90
    for i, row in enumerate(rows):
        y, x = 9 - i, 0
        for ch in row:
            if ch.isdigit():
                x += int(ch)
            else:
                v = CH[ch.lower()]
                b[y * 9 + x] = v if ch.isupper() else -v
                x += 1
    return b


def in_palace(x, y, side):
    return 3 <= x <= 5 and (0 <= y <= 2 if side > 0 else 7 <= y <= 9)


def gen(b, side):
    mv = []
    add = mv.append
    for i in range(90):
        p = b[i]
        if p == 0 or (p > 0) != (side > 0):
            continue
        x, y = i % 9, i // 9
        a = p if p > 0 else -p

        if a == 1:  # 帅/将
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if in_palace(nx, ny, side):
                    q = b[ny * 9 + nx]
                    if q * side <= 0:
                        add((i, ny * 9 + nx))
            # 飞将
            dy = 1 if side > 0 else -1
            ny = y + dy
            while 0 <= ny <= 9:
                q = b[ny * 9 + x]
                if q:
                    if q == -side:
                        add((i, ny * 9 + x))
                    break
                ny += dy

        elif a == 2:  # 士
            for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                nx, ny = x + dx, y + dy
                if in_palace(nx, ny, side):
                    q = b[ny * 9 + nx]
                    if q * side <= 0:
                        add((i, ny * 9 + nx))

        elif a == 3:  # 象
            for dx, dy in ((2, 2), (2, -2), (-2, 2), (-2, -2)):
                nx, ny = x + dx, y + dy
                if not (0 <= nx <= 8 and (0 <= ny <= 4 if side > 0 else 5 <= ny <= 9)):
                    continue
                if b[(y + dy // 2) * 9 + (x + dx // 2)]:
                    continue
                q = b[ny * 9 + nx]
                if q * side <= 0:
                    add((i, ny * 9 + nx))

        elif a == 4:  # 马
            for dx, dy in ((1, 2), (1, -2), (-1, 2), (-1, -2),
                           (2, 1), (2, -1), (-2, 1), (-2, -1)):
                nx, ny = x + dx, y + dy
                if not (0 <= nx <= 8 and 0 <= ny <= 9):
                    continue
                lx, ly = (x + (1 if dx > 0 else -1), y) if abs(dx) == 2 else (x, y + (1 if dy > 0 else -1))
                if b[ly * 9 + lx]:
                    continue
                q = b[ny * 9 + nx]
                if q * side <= 0:
                    add((i, ny * 9 + nx))

        elif a == 5:  # 车
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                while 0 <= nx <= 8 and 0 <= ny <= 9:
                    q = b[ny * 9 + nx]
                    if q == 0:
                        add((i, ny * 9 + nx))
                    else:
                        if q * side < 0:
                            add((i, ny * 9 + nx))
                        break
                    nx += dx
                    ny += dy

        elif a == 6:  # 炮
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                while 0 <= nx <= 8 and 0 <= ny <= 9 and b[ny * 9 + nx] == 0:
                    add((i, ny * 9 + nx))
                    nx += dx
                    ny += dy
                nx += dx
                ny += dy
                while 0 <= nx <= 8 and 0 <= ny <= 9:
                    q = b[ny * 9 + nx]
                    if q:
                        if q * side < 0:
                            add((i, ny * 9 + nx))
                        break
                    nx += dx
                    ny += dy

        elif a == 7:  # 兵/卒
            dy = 1 if side > 0 else -1
            ny = y + dy
            if 0 <= ny <= 9:
                q = b[ny * 9 + x]
                if q * side <= 0:
                    add((i, ny * 9 + x))
            crossed = (y >= 5) if side > 0 else (y <= 4)
            if crossed:
                for dx in (-1, 1):
                    nx = x + dx
                    if 0 <= nx <= 8:
                        q = b[y * 9 + nx]
                        if q * side <= 0:
                            add((i, y * 9 + nx))
    return mv


DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
KDIRS = ((1, 2), (1, -2), (-1, 2), (-1, -2), (2, 1), (2, -1), (-2, 1), (-2, -1))


def in_check(b, side):
    """side 方的帅/将是否被攻击（含飞将）。"""
    k = -1
    for i in range(90):
        if b[i] == side:
            k = i
            break
    if k < 0:
        return False
    kx, ky = k % 9, k // 9
    opp = -side
    fwd = 1 if opp > 0 else -1

    # 兵/卒
    fy = ky - fwd
    if 0 <= fy <= 9 and b[fy * 9 + kx] == opp * 7:
        return True
    crossed = (ky >= 5) if opp > 0 else (ky <= 4)
    if crossed:
        for dx in (-1, 1):
            nx = kx + dx
            if 0 <= nx <= 8 and b[ky * 9 + nx] == opp * 7:
                return True

    # 马
    for dx, dy in KDIRS:
        hx, hy = kx + dx, ky + dy
        if not (0 <= hx <= 8 and 0 <= hy <= 9) or b[hy * 9 + hx] != opp * 4:
            continue
        if abs(dx) == 2:
            lx, ly = hx - (1 if dx > 0 else -1), hy
        else:
            lx, ly = hx, hy - (1 if dy > 0 else -1)
        if b[ly * 9 + lx] == 0:
            return True

    # 车 / 炮 / 对面笑：沿射线取前两枚棋子
    for dx, dy in DIRS:
        x, y = kx + dx, ky + dy
        found = []
        while 0 <= x <= 8 and 0 <= y <= 9:
            p = b[y * 9 + x]
            if p:
                found.append(p)
                if len(found) == 2:
                    break
            x += dx
            y += dy
        if not found:
            continue
        if found[0] == opp * 5 or found[0] == opp:
            return True
        if len(found) == 2 and found[1] == opp * 6:  # 先炮架、后炮
            return True
    return False


def perft(b, side, depth):
    if depth == 0:
        return 1
    n = 0
    for f, t in gen(b, side):
        cap = b[t]
        b[t] = b[f]
        b[f] = 0
        if not in_check(b, side):
            n += perft(b, -side, depth - 1)
        b[f] = b[t]
        b[t] = cap
    return n


if __name__ == "__main__":
    b = parse(INIT_ROWS)
    expect = [44, 1920, 79666, 3290240]
    print("== 正确性 perft ==")
    for d in range(1, 5):
        t0 = time.perf_counter()
        n = perft(b[:], 1, d)
        dt = time.perf_counter() - t0
        ok = "OK" if n == expect[d - 1] else f"MISMATCH(expect {expect[d-1]})"
        print(f"perft({d}) = {n:>9}  {ok:>4}  {dt:8.3f}s  {n/dt/1e3:8.1f} knps")

    print("\n== perft(4) 重复测速 ==")
    best = 1e9
    for _ in range(3):
        t0 = time.perf_counter()
        perft(b[:], 1, 4)
        best = min(best, time.perf_counter() - t0)
    print(f"3290240 nodes in {best:.3f}s -> {3290240/best/1e3:.1f} knps")
