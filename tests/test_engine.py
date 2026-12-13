"""引擎正确性测试：走法生成、将军判定、搜索行为。

运行： python -m pytest tests -q      或      python tests/test_engine.py
"""
from __future__ import annotations

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine.board import Board, move_to_str, str_to_move
from engine.evaluate import evaluate
from engine.search import MATE, Searcher

import reference_movegen as ref


# ---------------------------------------------------------------- perft
PERFT = {1: 44, 2: 1920, 3: 79666, 4: 3290240}


def test_perft_start():
    b = Board()
    for depth, expect in PERFT.items():
        assert b.perft(depth) == expect, f"perft({depth}) 应为 {expect}"


# ---------------------------------------------------------------- 差分测试
def _reference_legal(sq: list[int], side: int):
    out = []
    for f, t in ref.gen(sq, side):
        cap = sq[t]
        sq[t] = sq[f]
        sq[f] = 0
        ok = not ref.in_check(sq, side)
        sq[f] = sq[t]
        sq[t] = cap
        if ok:
            out.append((f, t))
    return set(out)


def test_movegen_matches_reference():
    """随机走 300 局 × 6 层，逐个局面与独立参考实现比对合法着法集合。"""
    random.seed(20240607)
    checked = 0
    for _ in range(300):
        board = Board()
        for _ply in range(6):
            mine = {divmod(m, 90) for m in board.legal_moves()}
            theirs = _reference_legal(board.sq[:], board.side)
            assert mine == theirs, f"局面不一致: {board.fen()}"
            checked += 1
            if not mine:
                break
            f, t = random.choice(sorted(mine))
            board.make(f * 90 + t)
    assert checked > 1200


# ---------------------------------------------------------------- 将军判定
def test_check_detection():
    # 黑车正对红帅
    assert Board("4k4/9/9/9/9/4r4/9/9/9/4K4 w - - 0 1").in_check(1)
    # 黑炮 + 红兵作炮架
    assert Board("4k4/9/9/9/4c4/9/9/4P4/9/4K4 w - - 0 1").in_check(1)
    # 炮没有炮架不是将军
    assert not Board("4k4/9/9/9/4c4/9/9/9/9/4K4 w - - 0 1").in_check(1)
    # 对面笑
    assert Board("4k4/9/9/9/9/9/9/9/9/4K4 w - - 0 1").in_check(1)


def test_illegal_move_rejected():
    b = Board()
    # 开局不能把帅走出九宫
    assert str_to_move("e0e2") not in b.legal_moves()
    # 马被蹩腿
    assert str_to_move("b0d1") not in b.legal_moves()


# ---------------------------------------------------------------- 搜索
def test_mate_in_one():
    """红方一步杀：三路车封锁，四路车照将。"""
    b = Board("4k4/9/9/9/R8/9/9/9/9/3RKR3 w - - 0 1")
    result = Searcher(b).search(3)
    assert result["mate"], f"应找到杀棋，实际评分 {result['score']}"
    assert result["score"] > MATE - 100
    mv = str_to_move(result["best_str"])
    b.make(mv)
    assert not b.legal_moves(), "走完后对方应无子可动"
    assert b.in_check(b.side)


def test_prefers_winning_capture():
    """a 线上有一辆无保护的黑车，红车应直接吃掉。"""
    b = Board("4k4/r8/9/4p4/9/9/9/9/R8/3AKA3 w - - 0 1")
    result = Searcher(b).search(3)
    assert result["best_str"] == "a1a8", result["best_str"]
    assert result["score"] > 500


def test_search_depth_increases_nodes():
    nodes = []
    for d in (2, 3):
        r = Searcher(Board()).search(d)
        nodes.append(r["nodes"])
    assert nodes[1] > nodes[0]


def test_alpha_beta_prunes():
    """开剪枝的节点数应显著少于完整博弈树。"""
    b = Board()
    full = b.perft(3)
    s = Searcher(Board())
    s.use_quiescence = False
    pruned = s.search(3)["nodes"]
    assert pruned < full / 2, f"剪枝效果不足: {pruned} vs {full}"


def test_eval_symmetry():
    """初始局面红方有先手小优，且镜像局面分数应相反。"""
    b = Board()
    score = evaluate(b)
    assert -60 < score < 60
    mirror = Board(b.fen().replace(" w ", " b "))
    assert abs(evaluate(mirror) + score) <= 20


# ---------------------------------------------------------------- 开局库
def test_book_legal():
    """开局库里每一条线路都必须是合法着法。"""
    from engine.book import LINES
    for line in LINES:
        b = Board()
        for s in line:
            m = str_to_move(s)
            assert m in b.legal_moves(), f"开局库非法着法 {s} @ {b.fen()}"
            b.make(m)


def test_book_no_hanging_piece():
    """谱着不能白送子：走完之后，对手用两层搜索也占不到 150 分以上的便宜。

    注意不能只看"能不能吃"，因为吃完可能被反吃（比如炮打马、车吃炮）。
    所以用深度 2 的搜索来判断净收益。
    """
    from engine.book import BOOK

    def replay(prefix):
        b = Board()
        for s in prefix:
            b.make(str_to_move(s))
        return b

    for key, cands in BOOK.items():
        prefix = [s for s in key.split(",") if s]
        for c in cands:
            b = replay(prefix)
            m = str_to_move(c)
            if m not in b.legal_moves():
                continue
            cap = b.make(m)
            try:
                reply = Searcher(b).search(2)
            finally:
                b.unmake(m, cap)
            assert reply["score"] <= 150, (
                f"谱着 {key or '(开局)'} → {c} 之后对手能占 {reply['score']:.0f} 分便宜")


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"  PASS  {name}")
            except AssertionError as exc:
                failed += 1
                print(f"  FAIL  {name}: {exc}")
            except Exception as exc:                     # noqa: BLE001
                failed += 1
                print(f"  ERROR {name}: {type(exc).__name__}: {exc}")
    print("\n全部通过" if not failed else f"\n{failed} 项失败")
    sys.exit(1 if failed else 0)
