"""象棋引擎的可视化服务：把搜索过程以 NDJSON 流实时推给浏览器。

启动： python app.py
然后浏览器打开 http://127.0.0.1:8619
"""
from __future__ import annotations

import json
import os
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from engine.board import Board, START_FEN, move_to_str, move_chinese, str_to_move
from engine.book import book_moves
from engine.evaluate import evaluate
from engine.search import Searcher

ROOT = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ROOT, "web")

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
}


# ------------------------------------------------------------------ 棋局
def replay(move_strs: list[str]):
    """按着法列表重建局面，返回 (board, 违规着法或 None)。"""
    board = Board()
    for s in move_strs:
        try:
            m = str_to_move(s)
        except Exception:
            return board, s
        if m not in board.legal_moves():
            return board, s
        board.make(m)
    return board, None


def game_status(board: Board, history: list[int]) -> dict:
    """判断当前局面状态：走子方、合法着法、是否结束。"""
    side = "red" if board.side > 0 else "black"
    legal = board.legal_moves()
    status = None
    if not legal:
        status = "将死" if board.in_check(board.side) else "困毙"
    repeats = history.count(board.zobrist)
    if status is None and repeats >= 3:
        status = "三次重复"
    return {
        "side": side,
        "legal": [move_to_str(m) for m in legal],
        "in_check": board.in_check(board.side),
        "status": status,
        "eval": evaluate(board),
        "fen": board.fen(),
        "ply": len(history) - 1 if history else 0,
    }


def parse_moves(qs) -> list[str]:
    raw = (qs.get("moves", [""])[0] or "").strip()
    if not raw:
        return []
    return [x for x in raw.split(",") if x]


def last_move_cn(move_strs: list[str]) -> str:
    """最后一手的中文记谱。"""
    if not move_strs:
        return ""
    board, bad = replay(move_strs[:-1])
    if bad is not None:
        return ""
    try:
        return move_chinese(board, str_to_move(move_strs[-1]))
    except Exception:
        return ""


def moves_with_cn(move_strs: list[str]) -> list[str]:
    """整个对局每一手的中文记谱。"""
    board = Board()
    out = []
    for s in move_strs:
        try:
            m = str_to_move(s)
        except Exception:
            break
        if m not in board.legal_moves():
            break
        out.append(move_chinese(board, m))
        board.make(m)
    return out


def pv_to_cn(move_strs: list[str], pv: list[str]) -> list[str]:
    """把主变转成中文记谱，方便直接展示。"""
    board, bad = replay(move_strs)
    if bad is not None:
        return []
    out = []
    for s in pv:
        try:
            m = str_to_move(s)
        except Exception:
            break
        if m not in board.legal_moves():
            break
        out.append(move_chinese(board, m))
        board.make(m)
    return out


# ------------------------------------------------------------------ 分块写
class ChunkWriter:
    def __init__(self, wfile):
        self.wfile = wfile
        self.buf = []
        self.size = 0
        self.dead = False

    def push(self, payload: dict):
        if self.dead:
            return
        try:
            self.buf.append(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
            self.size += 1
            if self.size >= 48:
                self.flush()
        except Exception:
            self.dead = True

    def flush(self):
        if self.dead or not self.buf:
            return
        data = ("\n".join(self.buf) + "\n").encode("utf-8")
        self.buf.clear()
        self.size = 0
        try:
            self.wfile.write(b"%X\r\n" % len(data) + data + b"\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            self.dead = True

    def close(self):
        self.flush()
        if not self.dead:
            try:
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "XQVisual/1.0"

    def log_message(self, fmt, *args):        # 静音访问日志
        pass

    # -------------------------------------------------- 路由
    def do_GET(self):
        url = urlparse(self.path)
        qs = parse_qs(url.query)
        try:
            if url.path == "/api/state":
                self.api_state(qs)
            elif url.path == "/api/analyze":
                self.api_analyze(qs)
            elif url.path == "/api/compare":
                self.api_compare(qs)
            elif url.path == "/" or url.path == "":
                self.serve_file("index.html")
            else:
                self.serve_file(url.path.lstrip("/"))
        except (BrokenPipeError, ConnectionResetError):
            pass

    # -------------------------------------------------- 静态文件
    def serve_file(self, rel: str):
        rel = rel.replace("\\", "/").lstrip("/")
        if ".." in rel:
            self.send_error(403)
            return
        path = os.path.join(WEB, *rel.split("/"))
        if not os.path.isfile(path):
            self.send_error(404)
            return
        with open(path, "rb") as f:
            body = f.read()
        ext = os.path.splitext(path)[1].lower()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, status: int = 200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    # -------------------------------------------------- 局面
    def api_state(self, qs):
        moves = parse_moves(qs)
        board, bad = replay(moves)
        if bad is not None:
            self.send_json({"error": f"非法着法 {bad}"}, 400)
            return
        # 重建历史哈希，用于重复局面判定
        hist = self.replay_hashes(moves)
        data = game_status(board, hist)
        data["moves"] = moves
        data["last_cn"] = last_move_cn(moves)
        data["moves_cn"] = moves_with_cn(moves)
        data["in_book"] = bool(book_moves(moves))
        self.send_json(data)

    @staticmethod
    def replay_hashes(move_strs: list[str]) -> list[int]:
        b = Board()
        hist = [b.zobrist]
        for s in move_strs:
            m = str_to_move(s)
            b.make(m)
            hist.append(b.zobrist)
        return hist

    # -------------------------------------------------- 分析（流式）
    def api_analyze(self, qs):
        moves = parse_moves(qs)
        board, bad = replay(moves)
        if bad is not None:
            self.send_json({"error": f"非法着法 {bad}"}, 400)
            return
        depth = max(1, min(int(qs.get("depth", ["4"])[0]), 7))
        prune = qs.get("prune", ["1"])[0] != "0"
        limit = int(qs.get("limit", ["12000"])[0])

        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Transfer-Encoding", "chunked")
        self.end_headers()

        writer = ChunkWriter(self.wfile)
        hist = self.replay_hashes(moves)
        status = game_status(board, hist)
        book = [m for m in book_moves(moves) if str_to_move(m) in board.legal_moves()]
        root_moves = None
        if book:
            # 谱着也要过一遍战术检查：走完之后如果对手立刻能赢子，就不走它
            safe = []
            for s in book:
                m = str_to_move(s)
                cap = board.make(m)
                try:
                    reply = Searcher(board).search(2)
                finally:
                    board.unmake(m, cap)
                if reply["score"] <= 150:
                    safe.append(m)
            if safe:
                root_moves = safe
        writer.push({
            "t": "start", "fen": board.fen(), "depth": depth, "prune": prune,
            "legal": status["legal"], "side": status["side"],
            "eval": status["eval"], "ply": len(moves),
            "book": [move_to_str(m) for m in root_moves] if root_moves else [],
            "last_cn": last_move_cn(moves),
            "in_check": status["in_check"],
        })

        searcher = Searcher(board)
        searcher.use_alpha_beta = prune
        def on_event(ev):
            if ev.get("t") == "iter_done":
                ev = dict(ev)
                ev["pv_cn"] = pv_to_cn(moves, ev.get("pv", []))
            writer.push(ev)

        try:
            result = searcher.search(depth, on_event=on_event, trace_limit=limit,
                                     root_moves=root_moves)
        except Exception as exc:                       # 兜底，避免流中断无提示
            writer.push({"t": "error", "msg": str(exc)})
            writer.close()
            return
        writer.push({"t": "final", "best": result["best_str"],
                     "best_cn": move_chinese(board, result["best"]) if result["best"] is not None else "",
                     "score": result["score"],
                     "pv": result["pv"], "pv_cn": pv_to_cn(moves, result["pv"]),
                     "nodes": result["nodes"], "nps": result["nps"],
                     "time": result["time"], "cutoffs": result["cutoffs"],
                     "tt_hits": result["tt_hits"], "depth": result["depth"],
                     "root": [[move_chinese(board, m), move_to_str(m), s]
                              for m, s in result["root_scores"]]})
        writer.close()

    # -------------------------------------------------- 剪枝对比
    def api_compare(self, qs):
        moves = parse_moves(qs)
        board, bad = replay(moves)
        if bad is not None:
            self.send_json({"error": f"非法着法 {bad}"}, 400)
            return
        depth = max(1, min(int(qs.get("depth", ["3"])[0]), 4))

        # 关掉静止搜索，让两边的“节点”定义一致：都是主搜索树上的局面
        searcher = Searcher(Board(board.fen()))
        searcher.use_quiescence = False
        t0 = time.perf_counter()
        pruned = searcher.search(depth)
        pruned_time = time.perf_counter() - t0
        full_nodes = Board(board.fen()).perft(depth)
        self.send_json({
            "depth": depth,
            "full": full_nodes,
            "pruned": pruned["nodes"],
            "pruned_time": round(pruned_time, 3),
            "cutoffs": pruned["cutoffs"],
            "best": pruned["best_str"],
            "ratio": round(1 - pruned["nodes"] / max(full_nodes, 1), 4),
        })


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8619
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    url = f"http://127.0.0.1:{port}"
    print(f"象棋观察室已启动：{url}")
    print("按 Ctrl+C 停止")
    if not os.environ.get("XQ_NO_BROWSER"):
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
