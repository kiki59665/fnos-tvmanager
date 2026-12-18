#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成飞牛电视管家的 256 / 64 图标（纯标准库，不依赖 Pillow）。"""
import math
import os
import struct
import sys
import zlib

S = 4  # 超采样倍数


def inside_round_rect(x, y, x0, y0, x1, y1, r):
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def blend(buf, size, x, y, r, g, b, a=255):
    if x < 0 or y < 0 or x >= size or y >= size or a <= 0:
        return
    i = (y * size + x) * 4
    sa = a / 255.0
    da = buf[i + 3] / 255.0
    oa = sa + da * (1 - sa)
    if oa <= 0:
        return
    for k, v in enumerate((r, g, b)):
        buf[i + k] = int((v * sa + buf[i + k] * da * (1 - sa)) / oa + 0.5)
    buf[i + 3] = int(oa * 255 + 0.5)


def fill_round_rect(buf, size, x0, y0, x1, y1, rad, color):
    for y in range(max(0, int(y0)), min(size, int(y1) + 1)):
        for x in range(max(0, int(x0)), min(size, int(x1) + 1)):
            if inside_round_rect(x + 0.5, y + 0.5, x0, y0, x1, y1, rad):
                blend(buf, size, x, y, color[0], color[1], color[2], color[3] if len(color) > 3 else 255)


def fill_circle(buf, size, cx, cy, rad, color):
    for y in range(max(0, int(cy - rad)), min(size, int(cy + rad) + 1)):
        for x in range(max(0, int(cx - rad)), min(size, int(cx + rad) + 1)):
            if (x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 <= rad * rad:
                blend(buf, size, x, y, color[0], color[1], color[2], color[3] if len(color) > 3 else 255)


def draw_line(buf, size, x0, y0, x1, y1, width, color):
    rad = width / 2.0
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    steps = max(1, int(length))
    for i in range(steps + 1):
        t = i / steps
        fill_circle(buf, size, x0 + dx * t, y0 + dy * t, rad, color)


def make_icon(out_size, path):
    size = out_size * S
    buf = bytearray(size * size * 4)

    # 圆角方形背景 + 渐变
    rad = size * 0.22
    for y in range(size):
        for x in range(size):
            if not inside_round_rect(x + 0.5, y + 0.5, 0, 0, size, size, rad):
                continue
            t = (x / size * 0.55 + y / size * 0.45)
            r = int(11 + (14 - 11) * t)
            g = int(43 + (165 - 43) * t)
            b = int(122 + (233 - 122) * t)
            # 右上角柔光
            dx, dy = (x - size * 0.82) / (size * 0.42), (y - size * 0.12) / (size * 0.42)
            glow = max(0.0, 1.0 - math.hypot(dx, dy))
            r = int(r + (125 - r) * glow * 0.38)
            g = int(g + (211 - g) * glow * 0.38)
            b = int(b + (252 - b) * glow * 0.38)
            i = (y * size + x) * 4
            buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = r, g, b, 255

    def U(v):  # 以 256 为基准的坐标换算
        return v / 256.0 * size

    # 电视天线
    draw_line(buf, size, U(128), U(74), U(102), U(43), U(7), (255, 255, 255, 255))
    draw_line(buf, size, U(128), U(74), U(154), U(43), U(7), (255, 255, 255, 255))
    fill_circle(buf, size, U(102), U(43), U(7), (255, 255, 255, 255))
    fill_circle(buf, size, U(154), U(43), U(7), (255, 255, 255, 255))

    # 电视底座
    draw_line(buf, size, U(95), U(212), U(161), U(212), U(10), (235, 247, 255, 235))
    draw_line(buf, size, U(128), U(194), U(128), U(212), U(10), (235, 247, 255, 235))

    # 电视外框与屏幕
    fill_round_rect(buf, size, U(38), U(70), U(218), U(196), U(20), (255, 255, 255, 255))
    fill_round_rect(buf, size, U(50), U(82), U(206), U(184), U(13), (223, 244, 255, 255))
    fill_round_rect(buf, size, U(54), U(86), U(202), U(180), U(10), (210, 239, 255, 255))

    # 屏幕内的青蓝色脉搏线
    pulse = [(64, 138), (88, 138), (100, 112), (114, 156), (126, 126), (138, 138), (194, 138)]
    for (x0, y0), (x1, y1) in zip(pulse, pulse[1:]):
        draw_line(buf, size, U(x0), U(y0), U(x1), U(y1), U(9), (14, 165, 233, 255))

    # 右下角对勾徽章
    fill_circle(buf, size, U(192), U(178), U(32), (14, 165, 233, 255))
    fill_circle(buf, size, U(192), U(178), U(28), (34, 211, 238, 255))
    draw_line(buf, size, U(177), U(178), U(188), U(189), U(8), (255, 255, 255, 255))
    draw_line(buf, size, U(188), U(189), U(207), U(166), U(8), (255, 255, 255, 255))

    # 下采样
    out = bytearray(out_size * out_size * 4)
    for y in range(out_size):
        for x in range(out_size):
            r = g = b = a = 0
            for dy in range(S):
                for dx in range(S):
                    i = ((y * S + dy) * size + (x * S + dx)) * 4
                    aa = buf[i + 3]
                    r += buf[i] * aa
                    g += buf[i + 1] * aa
                    b += buf[i + 2] * aa
                    a += aa
            j = (y * out_size + x) * 4
            if a:
                out[j] = int(r / a + 0.5)
                out[j + 1] = int(g / a + 0.5)
                out[j + 2] = int(b / a + 0.5)
            out[j + 3] = int(a / (S * S) + 0.5)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

    raw = bytearray()
    for y in range(out_size):
        raw.append(0)
        raw.extend(out[y * out_size * 4:(y + 1) * out_size * 4])
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", out_size, out_size, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    print("generated", path)


def main():
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "assets"
    make_icon(256, os.path.join(out_dir, "icon-256.png"))
    make_icon(64, os.path.join(out_dir, "icon-64.png"))


if __name__ == "__main__":
    main()
