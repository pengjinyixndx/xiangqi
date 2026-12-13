"""开局库：前十几回合走常见定式。

为什么需要：评估函数只看子力和位置分，不懂"出子速度""阵型"这些棋理，
出了谱就会来回挪炮。与其把评估调到完美，不如让引擎在熟悉的开局里走人熟悉的棋。

维护方式：直接写整条棋谱线路，运行时自动展开成"前缀 → 候选着法"的表。
每条线路都必须过两道自检（见 tests/test_engine.py）：
  1. 合法性；
  2. 战术安全 —— 走完不能让对手白吃子。

特别注意一条棋理：「车一平二」要在「炮二」离开二路之后才走。
否则自家炮正好成了对方炮的炮架，会被"炮打底车"直接白丢一车。
"""
from __future__ import annotations

LINES: list[list[str]] = [
    # 中炮对屏风马：先炮二平五，再车一平二
    ["h2e2", "h9g7", "h0g2", "i9h9", "i0h0", "b9c7",
     "c3c4", "c6c5", "b0c2", "c9e7"],
    # 中炮对屏风马：红方先挺七兵
    ["h2e2", "h9g7", "h0g2", "i9h9", "c3c4", "c6c5",
     "b0c2", "b9c7"],
    # 中炮对顺手炮
    ["h2e2", "h7e7", "h0g2", "h9g7", "i0h0", "i9h9"],
    # 仙人指路：炮二不动，就先不车一平二
    ["c3c4", "g6g5", "b0c2", "h9g7", "h0g2", "c9e7"],
    # 飞相局
    ["g0e2", "g6g5", "h0g2", "h9g7", "b0c2", "b9c7",
     "c3c4", "c6c5"],
    # 起马局
    ["b0c2", "g6g5", "h0g2", "h9g7", "c3c4", "c6c5"],
    # 八路中炮：红炮八已走，黑方才敢车1平2
    ["b2e2", "b9c7", "b0c2", "a9b9", "h0g2", "h9g7",
     "c3c4", "c6c5"],
]


def _build() -> dict[str, list[str]]:
    table: dict[str, list[str]] = {}
    for line in LINES:
        for i, mv in enumerate(line):
            key = ",".join(line[:i])
            bucket = table.setdefault(key, [])
            if mv not in bucket:
                bucket.append(mv)
    return table


BOOK: dict[str, list[str]] = _build()


def book_moves(moves: list[str]) -> list[str]:
    """当前局面在谱中时，返回全部候选着法（用于收窄根节点）；否则空列表。"""
    return list(BOOK.get(",".join(moves), []))


def book_move(moves: list[str]) -> str | None:
    options = book_moves(moves)
    if not options:
        return None
    import random
    return random.choice(options)
