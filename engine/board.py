"""中国象棋棋盘表示、走法生成与局面判定。

坐标约定：index = y * 9 + x，x ∈ [0, 8] 从左到右，y ∈ [0, 9] 从红方底线往上。
红方在下方（y 小），黑方在上方（y 大）。

棋子编码：正数红方、负数黑方，绝对值为兵种
    1 帅/将  2 仕/士  3 相/象  4 马  5 车  6 炮  7 兵/卒
"""
from __future__ import annotations

import random

SIDE_RED = 1
SIDE_BLACK = -1

KING, ADVISOR, ELEPHANT, HORSE, CHARIOT, CANNON, PAWN = 1, 2, 3, 4, 5, 6, 7

PIECE_CHARS = {
    "K": KING, "A": ADVISOR, "B": ELEPHANT, "N": HORSE,
    "R": CHARIOT, "C": CANNON, "P": PAWN,
}
CHAR_OF_PIECE = {v: k for k, v in PIECE_CHARS.items()}

START_FEN = "rnbakabnr/9/1c5c1/p1p1p1p1p/9/9/P1P1P1P1P/1C5C1/9/RNBAKABNR w - - 0 1"

# ---------------------------------------------------------------- Zobrist
_rng = random.Random(0x5EED_2024)
ZOBRIST = tuple(
    tuple(_rng.getrandbits(64) for _ in range(90)) for _ in range(15)
)
SIDE_KEY = _rng.getrandbits(64)


def zob_index(piece: int) -> int:
    """棋子编码 → 0..13 的表下标。"""
    return piece + 7


# ---------------------------------------------------------------- 走法编码
def encode(frm: int, to: int) -> int:
    return frm * 90 + to


def decode(move: int) -> tuple[int, int]:
    return divmod(move, 90)


def move_to_str(move: int) -> str:
    f, t = divmod(move, 90)
    return f"{chr(97 + f % 9)}{f // 9}{chr(97 + t % 9)}{t // 9}"


def str_to_move(s: str) -> int:
    s = s.strip().lower()
    if len(s) != 4:
        raise ValueError(f"非法着法: {s!r}")
    fx, fy = ord(s[0]) - 97, int(s[1])
    tx, ty = ord(s[2]) - 97, int(s[3])
    return encode(fy * 9 + fx, ty * 9 + tx)


def move_text(b: "Board", move: int) -> str:
    """给人类看的着法描述，如 “红 炮二平五（b2→b9 吃马）”。"""
    return f"{'红' if b.sq[divmod(move, 90)[0]] > 0 else '黑'} {move_chinese(b, move)}（{move_to_str(move)}）"


CN_DIGITS = "一二三四五六七八九"


def move_chinese(b: "Board", move: int) -> str:
    """把着法转成中文记谱，例如 炮二平五、马8进7、前车进一。

    红方纵线从右往左数（一…九），黑方从左往右数（1…9），都用人熟悉的写法。
    """
    f, t = divmod(move, 90)
    p = b.sq[f]
    if not p:
        return move_to_str(move)
    side = 1 if p > 0 else -1
    a = abs(p)
    name = PIECE_NAMES[a] if side > 0 else PIECE_NAMES_BLACK[a]
    fx, fy = f % 9, f // 9
    tx, ty = t % 9, t // 9

    def file_no(x: int) -> str:
        return CN_DIGITS[8 - x] if side > 0 else str(x + 1)

    def step_no(n: int) -> str:
        return CN_DIGITS[n - 1] if side > 0 else str(n)

    prefix = ""
    if a != KING:
        same = [i for i in range(90) if b.sq[i] == p and i % 9 == fx]
        if len(same) >= 2:
            same.sort(key=lambda i: i // 9, reverse=(side > 0))
            idx = same.index(f)
            if len(same) == 2:
                prefix = "前" if idx == 0 else "后"
            else:
                prefix = ("前", "中", "后")[min(idx, 2)]

    if ty == fy:
        action, target = "平", file_no(tx)
    else:
        forward = (ty > fy) if side > 0 else (ty < fy)
        action = "进" if forward else "退"
        target = file_no(tx) if a in (HORSE, ELEPHANT, ADVISOR) else step_no(abs(ty - fy))
    return f"{prefix}{name}{action}{target}" if prefix else f"{name}{file_no(fx)}{action}{target}"


PIECE_NAMES = {1: "帅", 2: "仕", 3: "相", 4: "马", 5: "车", 6: "炮", 7: "兵"}
PIECE_NAMES_BLACK = {1: "将", 2: "士", 3: "象", 4: "马", 5: "车", 6: "炮", 7: "卒"}

DIRS_ORTHO = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIRS_DIAG = ((1, 1), (1, -1), (-1, 1), (-1, -1))
HORSE_DELTAS = ((1, 2), (1, -2), (-1, 2), (-1, -2),
                (2, 1), (2, -1), (-2, 1), (-2, -1))


def in_board(x: int, y: int) -> bool:
    return 0 <= x <= 8 and 0 <= y <= 9


def in_palace(x: int, y: int, side: int) -> bool:
    if not 3 <= x <= 5:
        return False
    return 0 <= y <= 2 if side > 0 else 7 <= y <= 9


def crossed_river(y: int, side: int) -> bool:
    """兵/卒是否已过河。"""
    return y >= 5 if side > 0 else y <= 4


class Board:
    """一个可增删改查的象棋局面。"""

    __slots__ = ("sq", "side", "kings", "zobrist")

    def __init__(self, fen: str | None = None):
        self.sq = [0] * 90
        self.side = SIDE_RED
        self.kings = {SIDE_RED: 4, SIDE_BLACK: 85}
        self.zobrist = 0
        self.set_fen(fen or START_FEN)

    # ---- FEN -----------------------------------------------------
    def set_fen(self, fen: str) -> "Board":
        parts = fen.strip().split()
        rows = parts[0].split("/")
        if len(rows) != 10:
            raise ValueError(f"FEN 应有 10 行，得到 {len(rows)}")
        self.sq = [0] * 90
        for i, row in enumerate(rows):
            y = 9 - i
            x = 0
            for ch in row:
                if ch.isdigit():
                    x += int(ch)
                    continue
                if ch.upper() not in PIECE_CHARS:
                    raise ValueError(f"未知棋子字符 {ch!r} 于 FEN {fen!r}")
                v = PIECE_CHARS[ch.upper()]
                sq = y * 9 + x
                self.sq[sq] = v if ch.isupper() else -v
                if abs(v) == KING:
                    self.kings[self.side_of_code(v)] = sq
                x += 1
        self.side = SIDE_RED if (len(parts) < 2 or parts[1] != "b") else SIDE_BLACK
        self.zobrist = self._compute_hash()
        return self

    def _compute_hash(self) -> int:
        h = 0
        for i, p in enumerate(self.sq):
            if p:
                h ^= ZOBRIST[zob_index(p)][i]
        if self.side == SIDE_BLACK:
            h ^= SIDE_KEY
        return h

    def fen(self) -> str:
        out = []
        for y in range(9, -1, -1):
            empty = 0
            row = []
            for x in range(9):
                p = self.sq[y * 9 + x]
                if not p:
                    empty += 1
                    continue
                if empty:
                    row.append(str(empty))
                    empty = 0
                ch = CHAR_OF_PIECE[abs(p)]
                row.append(ch if p > 0 else ch.lower())
            if empty:
                row.append(str(empty))
            out.append("".join(row))
        return "/".join(out) + (" w - - 0 1" if self.side > 0 else " b - - 0 1")

    def copy(self) -> "Board":
        b = Board.__new__(Board)
        b.sq = self.sq[:]
        b.side = self.side
        b.kings = dict(self.kings)
        b.zobrist = self.zobrist
        return b

    @staticmethod
    def side_of_code(p: int) -> int:
        return SIDE_RED if p > 0 else SIDE_BLACK

    # ---- 走法生成 -------------------------------------------------
    def gen_pseudo(self) -> list[int]:
        b = self.sq
        side = self.side
        out: list[int] = []
        add = out.append
        for i in range(90):
            p = b[i]
            if p == 0 or (p > 0) != (side > 0):
                continue
            x, y = i % 9, i // 9
            a = p if p > 0 else -p

            if a == KING:
                for dx, dy in DIRS_ORTHO:
                    nx, ny = x + dx, y + dy
                    if in_palace(nx, ny, side):
                        q = b[ny * 9 + nx]
                        if q * side <= 0:
                            add(i * 90 + ny * 9 + nx)
                # 飞将（对面笑）：同列且中间无子，可直接吃对方将
                dy = 1 if side > 0 else -1
                ny = y + dy
                while 0 <= ny <= 9:
                    q = b[ny * 9 + x]
                    if q:
                        if q == -side:
                            add(i * 90 + ny * 9 + x)
                        break
                    ny += dy

            elif a == ADVISOR:
                for dx, dy in DIRS_DIAG:
                    nx, ny = x + dx, y + dy
                    if in_palace(nx, ny, side):
                        q = b[ny * 9 + nx]
                        if q * side <= 0:
                            add(i * 90 + ny * 9 + nx)

            elif a == ELEPHANT:
                for dx, dy in DIRS_DIAG:
                    nx, ny = x + 2 * dx, y + 2 * dy
                    if not in_board(nx, ny):
                        continue
                    if side > 0 and ny > 4 or side < 0 and ny < 5:
                        continue  # 象不过河
                    if b[(y + dy) * 9 + (x + dx)]:
                        continue  # 塞象眼
                    q = b[ny * 9 + nx]
                    if q * side <= 0:
                        add(i * 90 + ny * 9 + nx)

            elif a == HORSE:
                for dx, dy in HORSE_DELTAS:
                    nx, ny = x + dx, y + dy
                    if not in_board(nx, ny):
                        continue
                    if abs(dx) == 2:
                        lx, ly = x + (1 if dx > 0 else -1), y
                    else:
                        lx, ly = x, y + (1 if dy > 0 else -1)
                    if b[ly * 9 + lx]:
                        continue  # 蹩马腿
                    q = b[ny * 9 + nx]
                    if q * side <= 0:
                        add(i * 90 + ny * 9 + nx)

            elif a == CHARIOT:
                for dx, dy in DIRS_ORTHO:
                    nx, ny = x + dx, y + dy
                    while 0 <= nx <= 8 and 0 <= ny <= 9:
                        j = ny * 9 + nx
                        q = b[j]
                        if q == 0:
                            add(i * 90 + j)
                        else:
                            if q * side < 0:
                                add(i * 90 + j)
                            break
                        nx += dx
                        ny += dy

            elif a == CANNON:
                for dx, dy in DIRS_ORTHO:
                    nx, ny = x + dx, y + dy
                    while in_board(nx, ny) and b[ny * 9 + nx] == 0:
                        add(i * 90 + ny * 9 + nx)
                        nx += dx
                        ny += dy
                    # 越过炮架
                    nx += dx
                    ny += dy
                    while in_board(nx, ny):
                        j = ny * 9 + nx
                        q = b[j]
                        if q:
                            if q * side < 0:
                                add(i * 90 + j)
                            break
                        nx += dx
                        ny += dy

            elif a == PAWN:
                dy = 1 if side > 0 else -1
                ny = y + dy
                if 0 <= ny <= 9:
                    q = b[ny * 9 + x]
                    if q * side <= 0:
                        add(i * 90 + ny * 9 + x)
                if crossed_river(y, side):
                    for dx in (-1, 1):
                        nx = x + dx
                        if 0 <= nx <= 8:
                            q = b[y * 9 + nx]
                            if q * side <= 0:
                                add(i * 90 + y * 9 + nx)
        return out

    def in_check(self, side: int | None = None) -> bool:
        """side 方的将/帅是否正被攻击（含飞将）。"""
        side = self.side if side is None else side
        b = self.sq
        ksq = self.kings[side]
        kx = ksq % 9
        ky = ksq // 9
        opp = -side

        # 兵/卒
        if opp > 0:  # 红兵向上攻击
            if ky >= 1 and b[ksq - 9] == 7:
                return True
            if ky >= 5:
                if kx >= 1 and b[ksq - 1] == 7:
                    return True
                if kx <= 7 and b[ksq + 1] == 7:
                    return True
        else:        # 黑卒向下攻击
            if ky <= 8 and b[ksq + 9] == -7:
                return True
            if ky <= 4:
                if kx >= 1 and b[ksq - 1] == -7:
                    return True
                if kx <= 7 and b[ksq + 1] == -7:
                    return True

        # 马
        target = opp * 4
        for dx, dy in HORSE_DELTAS:
            hx = kx + dx
            hy = ky + dy
            if hx < 0 or hx > 8 or hy < 0 or hy > 9:
                continue
            if b[hy * 9 + hx] != target:
                continue
            if dx == 2:
                lx, ly = kx + 1, hy
            elif dx == -2:
                lx, ly = kx - 1, hy
            elif dy == 2:
                lx, ly = hx, ky + 1
            else:
                lx, ly = hx, ky - 1
            if b[ly * 9 + lx] == 0:
                return True

        # 车 / 炮 / 对面笑
        chariot = opp * 5
        cannon = opp * 6
        for dx, dy in DIRS_ORTHO:
            x = kx + dx
            y = ky + dy
            p1 = 0
            while 0 <= x <= 8 and 0 <= y <= 9:
                p1 = b[y * 9 + x]
                if p1:
                    break
                x += dx
                y += dy
            if p1 == 0:
                continue
            if p1 == chariot or p1 == opp:
                return True
            x += dx
            y += dy
            while 0 <= x <= 8 and 0 <= y <= 9:
                p2 = b[y * 9 + x]
                if p2:
                    if p2 == cannon:
                        return True
                    break
                x += dx
                y += dy
        return False

    def safety_maps(self, side: int | None = None) -> tuple[set[int], set[int]]:
        """返回 (shield, danger) 两个格子集合，用于 O(1) 走法合法性筛选。

        shield：己方棋子所在格，动了就可能被车/炮/对面笑将。
                - 挡住身后对方车（或对方将）的那枚棋子；
                - 帅与炮之间恰好两枚棋子时，这两枚里的己方棋子
                  （动任意一枚都会让炮变成“隔一子打将”）。
        danger：空格。帅与对方炮之间没有棋子时，任何棋子走进这段空隙
                都会成为唯一炮架，同样导致自将。
        只要起点不在 shield、终点不在 danger、且不是将/帅移动，
        这一着就不可能送将，可以直接判为合法。
        """
        side = self.side if side is None else side
        b = self.sq
        ksq = self.kings[side]
        kx = ksq % 9
        ky = ksq // 9
        opp = -side
        shield: set[int] = set()
        danger: set[int] = set()
        for dx, dy in DIRS_ORTHO:
            x = kx + dx
            y = ky + dy
            empties: list[int] = []
            found: list[tuple[int, int]] = []
            while 0 <= x <= 8 and 0 <= y <= 9 and len(found) < 3:
                p = b[y * 9 + x]
                if p:
                    found.append((y * 9 + x, p))
                    if len(found) == 3:
                        break
                elif not found:
                    empties.append(y * 9 + x)
                x += dx
                y += dy
            if not found:
                continue
            sq0, p0 = found[0]
            if p0 == opp * 6:
                danger.update(empties)      # 炮的正前方空隙：走进去就是自将
            # 车/将：己方第 1 枚挡住了身后的对方车（或对面笑），它不能动
            if len(found) >= 2:
                p1 = found[1][1]
                if p0 * side > 0 and (p1 == opp * 5 or p1 == opp):
                    shield.add(sq0)
            # 炮：帅与炮之间恰好两枚棋子时，这两枚里的己方棋子都不能动
            if len(found) >= 3 and found[2][1] == opp * 6:
                for sq, p in found[:2]:
                    if p * side > 0:
                        shield.add(sq)
        return shield, danger

    def legal_moves(self) -> list[int]:
        side = self.side
        b = self.sq
        pseudo = self.gen_pseudo()
        if self.in_check(side):
            # 被将军：每一着都要验证是否能解将
            res = []
            for m in pseudo:
                f, t = divmod(m, 90)
                piece = b[f]
                cap = b[t]
                b[t] = piece
                b[f] = 0
                if abs(piece) == KING:
                    old = self.kings[side]
                    self.kings[side] = t
                    ok = not self.in_check(side)
                    self.kings[side] = old
                else:
                    ok = not self.in_check(side)
                b[f] = piece
                b[t] = cap
                if ok:
                    res.append(m)
            return res

        shield, danger = self.safety_maps(side)
        king_sq = self.kings[side]
        res = []
        for m in pseudo:
            f, t = divmod(m, 90)
            piece = b[f]
            if f != king_sq and f not in shield and t not in danger:
                res.append(m)          # 与将/帅安全无关，直接合法
                continue
            cap = b[t]
            b[t] = piece
            b[f] = 0
            if abs(piece) == KING:
                old = king_sq
                self.kings[side] = t
                ok = not self.in_check(side)
                self.kings[side] = old
            else:
                ok = not self.in_check(side)
            b[f] = piece
            b[t] = cap
            if ok:
                res.append(m)
        return res

    def is_capture(self, move: int) -> bool:
        return self.sq[move % 90] != 0

    # ---- 落子 ----------------------------------------------------
    def make(self, move: int):
        f, t = divmod(move, 90)
        b = self.sq
        piece = b[f]
        cap = b[t]
        b[t] = piece
        b[f] = 0
        h = self.zobrist ^ ZOBRIST[zob_index(piece)][f] ^ ZOBRIST[zob_index(piece)][t]
        if cap:
            h ^= ZOBRIST[zob_index(cap)][t]
        if abs(piece) == KING:
            self.kings[self.side] = t
        self.side = -self.side
        self.zobrist = h ^ SIDE_KEY
        return cap

    def unmake(self, move: int, cap: int):
        f, t = divmod(move, 90)
        b = self.sq
        piece = b[t]
        b[f] = piece
        b[t] = cap
        h = self.zobrist ^ SIDE_KEY
        h ^= ZOBRIST[zob_index(piece)][f] ^ ZOBRIST[zob_index(piece)][t]
        if cap:
            h ^= ZOBRIST[zob_index(cap)][t]
        self.zobrist = h
        if abs(piece) == KING:
            self.kings[-self.side] = f
        self.side = -self.side

    # ---- 判定 ----------------------------------------------------
    def result(self) -> str | None:
        """返回 'red' / 'black' / 'draw' / None。无着法即负（象棋困毙判负）。"""
        if not self.legal_moves():
            return "black" if self.side > 0 else "red"
        return None

    def perft(self, depth: int) -> int:
        if depth == 0:
            return 1
        if depth == 1:
            return len(self.legal_moves())
        n = 0
        for m in self.legal_moves():
            cap = self.make(m)
            n += self.perft(depth - 1)
            self.unmake(m, cap)
        return n
