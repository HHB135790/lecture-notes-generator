# -*- coding: utf-8 -*-
"""draw_fig.py — 讲义插图画图函数库（Pillow）。

用法示例见文件末尾 __main__。约定：
- 中文一律用中文字体（微软雅黑），代码字体（Consolas）不写中文；
- 画布紧凑，图宽 ≤ 10.5cm（Word 里控制）；
- 图注由 Word 侧生成，图内不写标题（除非必要）。
"""
from PIL import Image, ImageDraw, ImageFont

FONT = r'C:/Windows/Fonts/msyh.ttc'
MONO = r'C:/Windows/Fonts/consola.ttf'
NAVY = (31, 56, 100)
BRICK = (192, 80, 42)
BLUE = (46, 92, 138)
GREY = (110, 110, 110)
LIGHT = (232, 238, 243)
PAPER = (255, 255, 255)


def font(sz):
    return ImageFont.truetype(FONT, sz)


def mono(sz):
    return ImageFont.truetype(MONO, sz)


def new_canvas(w, h):
    img = Image.new('RGB', (w, h), PAPER)
    return img, ImageDraw.Draw(img)


def grid_cells(d, x0, y0, cw, ch, cells, fill_first=None, fill_all=LIGHT):
    """一排格子：cells 是字符串列表，元素里 '\\0' 用红字。返回每个格子中心 x 列表。"""
    xs = []
    for i, c in enumerate(cells):
        x = x0 + i * cw
        fill = fill_all if c else (248, 248, 248)
        d.rectangle([x, y0, x + cw - 4, y0 + ch], fill=fill, outline=(185, 195, 205), width=2)
        if c == '\\0':
            d.text((x + 12, y0 + 10), '\\0', font=mono(24), fill=BRICK)
        elif c:
            d.text((x + 22, y0 + 10), c, font=mono(26), fill=NAVY)
        xs.append(x + cw // 2)
    return xs


def box_with_arrow(d, x1, y1, x2, y2, text, arrow_from, arrow_to, color=BRICK):
    """画一个盒子 + 一个箭头（箭头指向被指向的对象）。"""
    d.rectangle([x1, y1, x2, y2], fill=(238, 245, 250), outline=BLUE, width=3)
    d.text((x1 + 12, y1 + 16), text, font=font(15), fill=NAVY)
    d.line([arrow_from, arrow_to], fill=color, width=5)
    import math
    ang = math.atan2(arrow_to[1] - arrow_from[1], arrow_to[0] - arrow_from[0])
    for da in (2.6, -2.6):
        d.line([arrow_to, (arrow_to[0] + 12 * math.cos(ang + da), arrow_to[1] + 12 * math.sin(ang + da))],
               fill=color, width=5)


def label_axis(d, cx, cy, s, axes):
    """等轴测坐标轴：axes 是 [(dx,dy,dz,label)]。"""
    def proj(p):
        x, y, z = p
        return (cx + (x - 0.55 * z) * s, cy - (y - 0.32 * z) * s)
    o = proj((0, 0, 0))
    for dx, dy, dz, name in axes:
        e = proj((dx, dy, dz))
        d.line([o, e], fill=(200, 205, 210), width=2)
        d.text((e[0] + 5, e[1] - 16), name, font=font(16), fill=GREY)
    return proj


if __name__ == '__main__':
    img, d = new_canvas(460, 300)
    grid_cells(d, 30, 120, 70, 70, ['H', 'e', 'l', 'l', 'o', '\\0'])
    d.text((30, 40), "例：grid_cells 画字符串内存", font=font(18), fill=NAVY)
    img.save('fig-example.png')
    print('wrote fig-example.png')
