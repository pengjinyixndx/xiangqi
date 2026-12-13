"""搜索：迭代加深 + alpha-beta + 置换表 + 静止搜索，并对外广播搜索事件。

搜索事件（trace）是可视化的数据源，每行一个 dict：
    {"t":"iter", "d": 3}                              开始第 d 层迭代
    {"t":"n", "i": id, "p": 父节点, "l": 层, "m": "c3e3",
     "a": alpha, "b": beta}                            进入一个节点
    {"t":"s", "i": id, "v": 分数, "m": 最佳着法}        节点搜索完成
    {"t":"c", "i": id, "n": 剪掉几个, "m": [...], "s": 分数}  发生剪枝
    {"t":"h", "i": id}                                 置换表命中
    {"t":"done", ...}                                  全部结束
"""
from __future__ import annotations

import time

from .board import Board, KING, move_to_str, move_chinese
from .evaluate import evaluate

MATE = 30000
MATE_BOUND = MATE - 1000
INF = 1 << 20

TT_EXACT, TT_LOWER, TT_UPPER = 0, 1, 2


class SearchTimeout(Exception):
    pass


def _is_mate(score: int) -> bool:
    return score > MATE_BOUND or score < -MATE_BOUND


class Searcher:
    def __init__(self, board: Board):
        self.board = board
        self.tt: dict[int, tuple] = {}
        self.killers = [[0, 0] for _ in range(64)]
        self.history: dict[tuple[int, int], int] = {}
        self.nodes = 0
        self.cutoffs = 0
        self.tt_hits = 0
        self.trace = None
        self.trace_limit = 16000
        self.traced = 0
        self.next_id = 1
        self.deadline = None
        self.use_alpha_beta = True
        self.use_quiescence = True
        self.root_moves: list[int] | None = None
        self.pv_table = [[0] * 64 for _ in range(64)]
        self.pv_len = [0] * 64

    # ---------------------------------------------------------- 对外入口
    def search(self, max_depth: int = 4, time_limit: float | None = None,
               on_event=None, trace_limit: int = 16000,
               root_moves: list[int] | None = None) -> dict:
        self.trace = on_event
        self.trace_limit = trace_limit
        self.root_moves = root_moves
        self.traced = 0
        self.nodes = 0
        self.cutoffs = 0
        self.tt_hits = 0
        self.next_id = 1
        started = time.perf_counter()
        self.deadline = started + time_limit if time_limit else None

        best_move, best_score, completed = None, 0, 0
        root_scores: list[tuple[int, int]] = []
        try:
            for depth in range(1, max_depth + 1):
                self.traced = 0          # 每一层迭代单独计算可视化配额
                self._emit({"t": "iter", "d": depth})
                score = self._root(depth)
                if self.pv_len[0]:
                    best_move = self.pv_table[0][0]
                    best_score = score
                completed = depth
                root_scores = self._root_scores
                self._emit({
                    "t": "iter_done", "d": depth, "v": score,
                    "m": move_to_str(best_move) if best_move is not None else None,
                    "pv": self._pv_moves(),
                    "n": self.nodes,
                })
                # 找到杀棋就不必再加深
                if _is_mate(score):
                    break
        except SearchTimeout:
            pass

        elapsed = max(time.perf_counter() - started, 1e-9)
        pv = self._pv_moves()
        result = {
            "best": best_move,
            "best_str": move_to_str(best_move) if best_move is not None else None,
            "score": best_score,
            "mate": _is_mate(best_score),
            "depth": completed,
            "pv": pv,
            "nodes": self.nodes,
            "nps": int(self.nodes / elapsed),
            "time": round(elapsed, 4),
            "cutoffs": self.cutoffs,
            "tt_hits": self.tt_hits,
            "root_scores": root_scores,
        }
        self._emit({"t": "done", **{k: v for k, v in result.items() if k != "root_scores"},
                    "root": [[move_to_str(m), s] for m, s in root_scores]})
        return result

    # ---------------------------------------------------------- 根节点
    _root_scores: list[tuple[int, int]] = []

    def _root(self, depth: int) -> int:
        board = self.board
        moves = board.legal_moves()
        if not moves:
            return -MATE
        if self.root_moves:
            narrowed = [m for m in moves if m in set(self.root_moves)]
            if narrowed:
                moves = narrowed
        moves = self._order(moves, depth, 0, 0)
        best = -INF
        alpha, beta = -INF, INF
        self.pv_len[0] = 0
        scores = []
        nid = self.next_id
        self.next_id += 1
        self._emit({"t": "n", "i": nid, "p": 0, "l": 0, "m": "", "cn": "", "a": alpha, "b": beta})
        for move in moves:
            cn = move_chinese(board, move) if self.trace is not None else ""
            cap = board.make(move)
            try:
                score = -self._negamax(depth - 1, -beta, -alpha if self.use_alpha_beta else -INF,
                                       1, nid, move, cn)
            finally:
                board.unmake(move, cap)
            scores.append((move, score))
            if score > best:
                best = score
                self.pv_table[0][0] = move
                self.pv_table[0][1:1 + self.pv_len[1]] = self.pv_table[1][:self.pv_len[1]]
                self.pv_len[0] = 1 + self.pv_len[1]
            if self.use_alpha_beta and best > alpha:
                alpha = best
        self._root_scores = sorted(scores, key=lambda x: -x[1])
        self._emit({"t": "s", "i": nid, "v": best,
                    "m": move_to_str(self.pv_table[0][0]) if self.pv_len[0] else ""})
        return best

    # ---------------------------------------------------------- 主搜索
    def _negamax(self, depth: int, alpha: int, beta: int, ply: int,
                 parent: int, move: int, move_cn: str = "") -> int:
        self.nodes += 1
        if self.deadline is not None and (self.nodes & 1023) == 0:
            if time.perf_counter() > self.deadline:
                raise SearchTimeout

        board = self.board
        side = board.side
        nid = self.next_id
        self.next_id += 1
        self.pv_len[ply] = 0
        tracing = self.trace is not None and self.traced < self.trace_limit
        if tracing:
            self.traced += 1
            self._emit({"t": "n", "i": nid, "p": parent, "l": ply,
                        "m": move_to_str(move), "cn": move_cn,
                        "a": alpha, "b": beta})

        alpha_orig = alpha

        # 置换表
        key = board.zobrist
        entry = self.tt.get(key)
        if entry is not None and self.use_alpha_beta:
            e_depth, e_flag, e_score, e_move = entry
            if e_depth >= depth:
                self.tt_hits += 1
                if tracing:
                    self._emit({"t": "h", "i": nid})
                score = self._from_tt(e_score, ply)
                if e_flag == TT_EXACT or e_flag == TT_LOWER and score >= beta \
                        or e_flag == TT_UPPER and score <= alpha:
                    self._emit_done(nid, score, e_move, tracing)
                    return score

        if depth <= 0:
            score = self._quiesce(alpha, beta, ply)
            self._emit_done(nid, score, move, tracing)
            return score

        moves = board.legal_moves()
        if not moves:                      # 将死或困毙，均判负
            score = -MATE + ply
            self._emit_done(nid, score, move, tracing)
            return score

        moves = self._order(moves, depth, ply, entry[3] if entry else 0)
        best = -INF
        best_move = 0
        self.pv_len[ply] = 0
        for idx, m in enumerate(moves):
            cn = move_chinese(board, m) if (tracing and ply + 1 <= 3) else ""
            cap = board.make(m)
            try:
                child_alpha = -beta
                child_beta = -alpha if self.use_alpha_beta else INF
                score = -self._negamax(depth - 1, child_alpha, child_beta, ply + 1, nid, m, cn)
            finally:
                board.unmake(m, cap)
            if score > best:
                best = score
                best_move = m
                self.pv_table[ply][0] = m
                self.pv_table[ply][1:1 + self.pv_len[ply + 1]] = self.pv_table[ply + 1][:self.pv_len[ply + 1]]
                self.pv_len[ply] = 1 + self.pv_len[ply + 1]
            if self.use_alpha_beta:
                if best > alpha:
                    alpha = best
                if alpha >= beta:
                    self.cutoffs += 1
                    self._remember_cutoff(m, ply, depth)
                    if tracing:
                        skipped = [move_to_str(x) for x in moves[idx + 1:idx + 13]]
                        self._emit({"t": "c", "i": nid, "n": len(moves) - idx - 1,
                                    "m": skipped, "s": best, "d": depth})
                    break

        flag = TT_EXACT
        if best <= alpha_orig:
            flag = TT_UPPER
        elif best >= beta:
            flag = TT_LOWER
        if self.use_alpha_beta:
            self._store(key, depth, best, flag, best_move, ply)
        self._emit_done(nid, best, best_move, tracing)
        return best

    # ---------------------------------------------------------- 静止搜索
    def _quiesce(self, alpha: int, beta: int, ply: int) -> int:
        self.nodes += 1
        board = self.board
        side = board.side
        if not self.use_quiescence:
            return side * evaluate(board)

        if board.in_check(side):
            # 被将军时不能“原地不动”，必须把应招算完
            moves = board.legal_moves()
            if not moves:
                return -MATE + ply
            moves.sort(key=lambda m: -self._capture_score(m))
        else:
            stand = side * evaluate(board)
            if stand >= beta:
                return stand
            if stand > alpha:
                alpha = stand
            moves = [m for m in board.legal_moves() if board.is_capture(m)]
            if not moves:
                return stand
            moves.sort(key=lambda m: -self._capture_score(m))

        for m in moves:
            cap = board.make(m)
            try:
                score = -self._quiesce(-beta, -alpha, ply + 1)
            finally:
                board.unmake(m, cap)
            if score >= beta:
                return score
            if score > alpha:
                alpha = score
        return alpha

    # ---------------------------------------------------------- 工具
    def _capture_score(self, move: int) -> int:
        f, t = divmod(move, 90)
        victim = self.board.sq[t]
        attacker = self.board.sq[f]
        v = abs(victim) if victim else 0
        a = abs(attacker)
        return v * 16 - a

    def _order(self, moves: list[int], depth: int, ply: int, tt_move: int) -> list[int]:
        board = self.board
        killers = self.killers[ply] if ply < 64 else (0, 0)
        side = board.side
        hist = self.history

        def score(m: int) -> int:
            if m == tt_move:
                return 1 << 24
            f, t = divmod(m, 90)
            victim = board.sq[t]
            if victim:
                return (1 << 20) + abs(victim) * 16 - abs(board.sq[f])
            if m == killers[0]:
                return 1 << 19
            if m == killers[1]:
                return 1 << 18
            return hist.get((side, m), 0)

        moves.sort(key=score, reverse=True)
        return moves

    def _remember_cutoff(self, move: int, ply: int, depth: int) -> None:
        if not self.board.is_capture(move) and ply < 64:
            ks = self.killers[ply]
            if ks[0] != move:
                self.killers[ply] = [move, ks[0]]
        self.history[(self.board.side, move)] = \
            self.history.get((self.board.side, move), 0) + depth * depth

    def _store(self, key: int, depth: int, score: int, flag: int, move: int, ply: int):
        old = self.tt.get(key)
        if old is not None and old[0] > depth:
            return
        self.tt[key] = (depth, flag, self._to_tt(score, ply), move)

    @staticmethod
    def _to_tt(score: int, ply: int) -> int:
        if score > MATE_BOUND:
            return score + ply
        if score < -MATE_BOUND:
            return score - ply
        return score

    @staticmethod
    def _from_tt(score: int, ply: int) -> int:
        if score > MATE_BOUND:
            return score - ply
        if score < -MATE_BOUND:
            return score + ply
        return score

    def _emit_done(self, nid: int, score: int, move: int, tracing: bool):
        if tracing:
            self._emit({"t": "s", "i": nid, "v": score,
                        "m": move_to_str(move) if move else ""})

    def _emit(self, event: dict):
        if self.trace is not None:
            self.trace(event)

    def _pv_moves(self) -> list[str]:
        out = []
        for i in range(self.pv_len[0]):
            out.append(move_to_str(self.pv_table[0][i]))
        return out
