"""Generate 提交说明.docx from the project's screenshots and text.

Run with the bundled Python (needs python-docx + Pillow):
    <dsh-python> tools/make_submission.py
"""
from __future__ import annotations

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def set_cn(run, name="微软雅黑", size=10.5, bold=False, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.font.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def style_doc(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "微软雅黑"
    normal._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "微软雅黑")
    normal.font.size = Pt(10.5)
    for name, size in (("Heading 1", 16), ("Heading 2", 13)):
        st = doc.styles[name]
        st.font.name = "微软雅黑"
        st._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "微软雅黑")
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor(0x1f, 0x2d, 0x3d)


def para(doc, text, size=10.5, bold=False):
    p = doc.add_paragraph()
    set_cn(p.add_run(text), size=size, bold=bold)
    p.paragraph_format.space_after = Pt(4)
    return p


def bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    set_cn(p.add_run(text))
    return p


def heading(doc, text, level=1):
    h = doc.add_heading("", level=level)
    set_cn(h.add_run(text), size=16 if level == 1 else 13, bold=True,
           color=(0x1f, 0x2d, 0x3d))
    return h


def picture(doc, path, caption, width=6.3):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(os.path.join(ROOT, path), width=Inches(width))
    c = doc.add_paragraph()
    c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_cn(c.add_run(caption), size=9, color=(0x66, 0x66, 0x66))
    c.paragraph_format.space_after = Pt(10)


def table(doc, rows, widths=None):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Table Grid"
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            c = t.cell(i, j)
            c.text = ""
            p = c.paragraphs[0]
            set_cn(p.add_run(str(cell)), size=9.5, bold=(i == 0))
    doc.add_paragraph()
    return t


def mono(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.font.name = "Consolas"
    r._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "Consolas")
    r.font.size = Pt(8.5)
    p.paragraph_format.space_after = Pt(6)
    return p


def main():
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.9)
        section.right_margin = Inches(0.9)
    style_doc(doc)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_cn(title.add_run("Python 期末项目提交说明"), size=22, bold=True)
    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_cn(sub.add_run("棋弈 · 观察室 —— 一个会“思考”的中国象棋引擎"), size=12,
           color=(0x55, 0x55, 0x55))
    doc.add_paragraph()

    # ---------------- 1 ----------------
    heading(doc, "1. 项目名称及功能简介", 1)
    para(doc, "项目名称：棋弈 · 观察室（一个会“思考”的中国象棋引擎）")
    para(doc,
         "用纯 Python 从零实现的中国象棋引擎，并配套一个网页界面，把引擎“思考”的整个过程——"
         "搜索树怎么长、哪些着法被剪掉、最后为什么选这一步——实时画出来。")
    para(doc, "主要功能：", bold=True)
    for t in [
        "完整象棋规则：七种棋子的走法、蹩马腿、塞象眼、炮翻山、将帅照面、将军判定、困毙判负",
        "搜索引擎：alpha-beta 剪枝 + 迭代加深 + 置换表 + 静止搜索 + 着法排序 + 开局库",
        "对弈：玩家执红，点击棋子走棋，引擎自动回手",
        "思维可视化：搜索树实时生长；剪枝用红叉标出；节点按优劣上色；主变金色高亮；全中文记谱",
        "辅助功能：自动演示、剪枝对比、实时指标、棋谱列表、悔棋、翻转棋盘、评估条",
    ]:
        bullet(doc, t)

    para(doc, "技术点：", bold=True)
    table(doc, [
        ["模块", "做法"],
        ["棋盘表示", "90 格一维数组，红正黑负，Zobrist 哈希"],
        ["走法生成", "七种棋子分别展开；用“钉住/危险格分析”把合法性判断降到 O(1)"],
        ["评估函数", "子力价值（炮和马按局面阶段浮动）+ 位置分表 + 先手加成"],
        ["搜索", "negamax + alpha-beta + 迭代加深 + 置换表 + 静止搜索 + 杀手/历史启发"],
        ["开局库", "8 条定式线路，带合法性 + 战术安全自检"],
        ["可视化", "Python 端把搜索过程变成 NDJSON 事件流，HTTP 分块推送；前端 Canvas 实时渲染"],
    ])

    para(doc, "验证：", bold=True)
    for t in [
        "走法生成通过 perft 权威数据校验：深度 1–4 的节点数 44 / 1,920 / 79,666 / 3,290,240 全部精确命中",
        "随机差分测试：300 局 × 6 个局面，与独立参考实现逐局面比对合法着法集合，全部一致",
        "11 项引擎测试 + 前端冒烟测试，全部通过",
    ]:
        bullet(doc, t)

    # ---------------- 2 ----------------
    heading(doc, "2. 项目运行效果", 1)
    para(doc,
         "图 1：引擎思考中。中间是搜索树——根节点是候选着法，向下展开；红色小叉是被剪掉的着法；"
         "最底下一排是叶子局面。上方旁白实时解释“走了这步之后，剩下 N 种应对不用再算了”。"
         "右侧是指标、主变、剪枝记录、着法排名。")
    picture(doc, "docs/shot-tree.png", "图 1  引擎思考中（搜索树 + 剪枝 + 旁白）")

    para(doc, "图 2：开局界面。左侧棋盘，下方是棋谱区（每一手的中文记谱）；顶部提示“轮到你走”。")
    picture(doc, "docs/shot-idle.png", "图 2  开局界面")

    para(doc,
         "图 3：对局中。玩家走了“兵九进一”，引擎自动回手“炮2平3”，棋谱记录为“1. 兵九进一 炮2平3”。")
    picture(doc, "docs/shot-game.png", "图 3  对局中（走子 + 引擎自动回手 + 棋谱）")

    para(doc, "现场运行时可以看到：", bold=True)
    for t in [
        "首次打开有引导卡片，四步说明怎么玩",
        "点红子出现绿色落点，点落点落子",
        "引擎自动思考：搜索树逐层长出来，剪枝时弹出“× N 这些走法不用再算了”的卡片，旁白同步解释",
        "右侧实时刷新：推荐着法、评估分、主变、剪枝次数、节点/秒",
        "点“剪枝对比”：深度 3 时不剪枝要算 79,666 个局面，开了 alpha-beta 只算 12,620 个，省下 84%",
    ]:
        bullet(doc, t)

    # ---------------- 3 ----------------
    heading(doc, "3. 项目源代码", 1)
    para(doc, "GitHub 仓库：https://github.com/pengjinyixndx/xiangqi")
    mono(doc,
         "xiangqi/\n"
         "├── app.py          HTTP 服务：页面 + NDJSON 流式推送搜索事件\n"
         "├── engine/\n"
         "│   ├── board.py    棋盘、走法生成、将军判定、中文记谱、perft\n"
         "│   ├── evaluate.py 评估函数：分阶段子力 + 位置分表\n"
         "│   ├── search.py   迭代加深 + alpha-beta + 置换表 + 静止搜索 + 事件广播\n"
         "│   └── book.py     开局库（8 条定式线路，带战术自检）\n"
         "├── web/            前端：index.html / style.css / app.js\n"
         "├── tests/          11 项引擎测试 + 独立参考实现\n"
         "├── tools/          前端冒烟测试、无头浏览器截图工具\n"
         "├── docs/           界面截图\n"
         "├── 讲义.md         上台讲解稿（演示脚本、常见提问、踩坑记录）\n"
         "├── README.md / LICENSE / 启动.bat")

    # ---------------- 4 ----------------
    heading(doc, "4. 程序运行方法及所需环境、依赖库", 1)
    para(doc, "环境：", bold=True)
    for t in [
        "Python 3.9 及以上（开发测试用 Python 3.11）",
        "Windows / macOS / Linux 均可",
        "运行程序没有任何第三方依赖，只用 Python 标准库，不需要 pip install 任何东西",
        "（只有 tools/make_submission.py 这个生成 Word 文档的辅助脚本用到 python-docx，与运行程序无关）",
    ]:
        bullet(doc, t)

    para(doc, "运行步骤：", bold=True)
    para(doc, "方式一（Windows 最省事）：下载或 clone 仓库后，双击根目录的“启动.bat”，"
              "浏览器会自动打开 http://127.0.0.1:8619 。")
    para(doc, "方式二（命令行）：")
    mono(doc, "git clone https://github.com/pengjinyixndx/xiangqi.git\n"
              "cd xiangqi\n"
              "python app.py")
    para(doc, "然后浏览器访问 http://127.0.0.1:8619 。端口被占用可改：python app.py 9000 。")
    para(doc, "方式三（跳过引导页直接演示）：访问 http://127.0.0.1:8619/?intro=0 。")

    para(doc, "操作说明：", bold=True)
    table(doc, [
        ["操作", "说明"],
        ["点红子 → 点绿色圆点", "走棋；引擎随后自动回手"],
        ["引擎思考", "分析当前局面（轮到你时只给建议，轮到引擎时它会直接走）"],
        ["按建议走棋", "采纳右侧推荐着法"],
        ["自动演示", "引擎自己下自己，边下边讲解"],
        ["剪枝对比", "看同一局面开/关 alpha-beta 的搜索量差距"],
        ["算几层 / 播放速度", "搜索深度（2–6）和动画速度"],
        ["新局 / 悔棋 / 翻转", "常规操作"],
    ])

    para(doc, "跑测试（可选，验证环境）：", bold=True)
    mono(doc, "python tests/test_engine.py")
    para(doc, "期望看到 11 个 PASS 和“全部通过”。")

    para(doc, "常见问题：", bold=True)
    table(doc, [
        ["现象", "解决"],
        ["双击没反应 / 一闪而过", "确认装了 Python；在命令行跑 python app.py 看报错"],
        ["打开页面空白", "确认服务器窗口还在运行，地址是 8619 端口"],
        ["走棋没反应", "只有红方（你）能走；轮到引擎时点棋盘会提示“等一下”"],
        ["浏览器没自动打开", "手动访问 http://127.0.0.1:8619"],
    ])

    # ---------------- 5 ----------------
    heading(doc, "5. 总结", 1)
    para(doc,
         "做了什么：一个纯 Python 的中国象棋引擎，加一套把搜索过程可视化的网页界面。"
         "引擎部分从走法生成、评估函数到 alpha-beta 搜索全部自己实现；界面部分用纯 HTML/CSS/JS，"
         "通过 NDJSON 事件流实时呈现搜索树的生长和剪枝。")
    para(doc, "收获：", bold=True)
    for t in [
        "算法要能被验证：perft 确认走法生成完全正确；随机差分测试抓出了“炮的双炮架”“走进炮口自将”等规则陷阱",
        "剪枝是本项目最值钱的东西：深度 4 时完整博弈树有 329 万个节点，剪枝后只访问约 2.2 万个，省下 99.3%",
        "可视化比想象中难：只画节点外行看不懂，后来加了旁白、中文记谱、剪枝提示卡、图例才讲清楚",
        "用截图验证界面：用无头浏览器驱动真实点击并截图，发现并修掉了根节点被切掉、主变混坐标、指标算错等问题",
    ]:
        bullet(doc, t)
    para(doc, "不足与改进方向：", bold=True)
    for t in [
        "评估函数是手写的，棋力大约在业余中等水平；搜索深度受纯 Python 速度限制（约 1 万节点/秒），要更强需要 NNUE 或更深搜索",
        "未实现长将/长捉判负（只做三次重复判和）",
        "搜索是单线程的，没有把多核用起来",
        "后续可对接 UCI 协议调用 Pikafish，在同一界面里对比自研引擎和职业引擎",
    ]:
        bullet(doc, t)

    out = os.path.join(ROOT, "提交说明.docx")
    doc.save(out)
    print("saved", out)


if __name__ == "__main__":
    main()
