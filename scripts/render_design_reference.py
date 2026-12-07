"""Render an original, synthetic B-style reference board. No project input.

Run with this checkout installed: python scripts/render_design_reference.py
Writes SVG source and a browser-rendered PNG under docs/assets.
All numbers, component names and geometry are illustrative.
"""
from pathlib import Path
from html import escape
import json
from superebpro.render import _shoot

ROOT = Path(__file__).resolve().parents[1]
P = json.loads((ROOT / 'examples/hmi_b_tokens.json').read_text('utf-8'))['palette']
parts = []


def rect(x, y, w, h, fill, stroke='none', radius=8, extra=''):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{stroke}" {extra}/>')


def text(x, y, value, size=18, fill=None, weight=400, anchor='start'):
    parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill or P["text"]}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')


def line(x1, y1, x2, y2, stroke=None, extra=''):
    parts.append(f'<path d="M{x1},{y1} L{x2},{y2}" fill="none" stroke="{stroke or P["border"]}" stroke-width="1.5" {extra}/>')


def circle(x, y, radius, color):
    parts.append(f'<circle cx="{x}" cy="{y}" r="{radius}" fill="{color}"/>')


def card(x, y, w, h):
    rect(x, y + 2, w, h, '#E3E5E1')
    rect(x, y, w, h, P['surface'], P['border'])


def button(x, y, w, label, active=False, danger=False, h=48):
    color = P['danger'] if danger else P['primary']
    rect(x, y + 2, w, h, '#CED4D7')
    rect(x, y, w, h, color if active else '#F7F8F6', color if active else '#D5DCDE', 6)
    line(x + 8, y + 2, x + w - 8, y + 2, '#FFFFFF', 'opacity="0.3"')
    text(x + w / 2, y + h / 2 + 6, label, 17, '#FFFFFF' if active else color, 600, 'middle')


def chip(x, y, label, status='success', w=110):
    tint = {'success': '#E7F1E9', 'waiting': '#F7EEDD', 'inactive': '#EAEDEF'}[status]
    rect(x, y, w, 30, tint, radius=15)
    circle(x + 15, y + 15, 4, P[status])
    text(x + 28, y + 21, label, 14, P[status], 500)


def page(x, y, name, section):
    parts.append(f'<g transform="translate({x},{y})">')
    rect(0, 0, 1024, 600, P['canvas'], '#CDD5D8', 10)
    rect(1, 1, 1022, 55, P['surface'], radius=10)
    text(22, 35, 'DEMO', 18, P['primary'], 700)
    line(94, 16, 94, 40)
    text(114, 35, name, 21, weight=600)
    chip(765, 13, '手动模式', 'inactive')
    text(990, 34, '09:41', 16, P['muted'], anchor='end')
    line(0, 56, 1024, 56)
    rect(1, 544, 1022, 55, P['surface'], radius=0)
    line(0, 544, 1024, 544)
    names = ['首页', '生产', '调试', '参数', '设备功能']
    for i, n in enumerate(names):
        bx = 20 + i * 198
        if n == section: rect(bx, 550, 190, 42, '#E8EDF1', radius=6)
        # Compact line icon; text remains the navigation target.
        rect(bx + 32, 562, 15, 15, 'none', P['primary'] if n == section else P['muted'], 3)
        text(bx + 65, 578, n, 17, P['primary'] if n == section else P['muted'], 600 if n == section else 400)


def end():
    parts.append('</g>')


def cylinder():
    page(32, 108, '气缸控制', '调试')
    button(16, 72, 140, '执行区 A', True, h=42)
    button(168, 72, 140, '执行区 B', h=42)
    text(992, 98, '独立命令 · 独立到位确认', 14, P['muted'], anchor='end')
    for k, (name, status, label) in enumerate([('夹紧组件', 'success', '工作位确认'), ('横移组件', 'waiting', '等待输入'), ('顶升组件', 'success', '原位确认')]):
        y = 132 + k * 112
        card(16, y, 992, 100)
        text(36, y + 28, f'0{k + 1}  {name}', 18, weight=600)
        for off, lab, on in [(0, '原位', k == 2), (130, '工作位', k == 0)]:
            circle(42 + off, y + 57, 5, P['success'] if on else '#C1C9CE')
            text(54 + off, y + 62, lab, 14, P['muted'])
            text(36 + off, y + 85, 'I<字节>.<位>', 12, P['muted'])
        chip(316, y + 33, label, status, 146)
        button(514, y + 25, 218, '退回原位', k == 2)
        button(750, y + 25, 238, '前进工作位', k < 2)
    text(28, 502, '输出命令与输入确认分开显示；估算运动不代替实际到位。', 14, P['muted'])
    end()


def servo():
    page(1080, 108, '伺服调试', '调试')
    for k, name in enumerate(['横移轴', '升降轴', '定位轴']):
        y = 72 + k * 88
        rect(16, y, 208, 76, P['primary'] if k == 0 else P['surface'], P['border'])
        text(34, y + 29, f'{k + 1:02}  {name}', 18, '#FFFFFF' if k == 0 else P['text'], 600)
        text(34, y + 56, '已使能 · 无报警', 13, '#D9E5EC' if k == 0 else P['muted'])
    card(240, 72, 768, 90)
    for k, (label, value) in enumerate([('实际位置', '128.40 mm'), ('实际速度', '0.00 mm/s'), ('轴状态', '定位完成')]):
        x = 262 + k * 249
        text(x, 101, label, 14, P['muted'])
        text(x, 137, value, 25 if k < 2 else 21, weight=600)
    button(240, 178, 184, '轴模式', True, h=44)
    button(436, 178, 184, '工位模式', h=44)
    card(240, 238, 768, 264)
    text(262, 271, '定位与点动', 18, weight=600)
    text(262, 310, '目标位置', 14, P['muted'])
    rect(358, 284, 226, 44, '#F2F4F2', P['border'], 5)
    text(566, 313, '150.00  mm', 22, anchor='end')
    button(624, 284, 358, '执行定位', True, h=44)
    line(262, 350, 982, 350)
    text(262, 382, '点动速度  20.0 mm/s', 15, P['muted'])
    button(262, 411, 224, '−  负向点动')
    button(498, 411, 224, '＋  正向点动')
    button(734, 411, 248, '停止', danger=True)
    end()


def parameters():
    page(32, 756, '工艺参数', '参数')
    for k, n in enumerate(['定位参数', '动作时间', '产品规格']):
        button(16, 72 + 64 * k, 204, n, k == 0, h=52)
    fields = [('接近位置', '120.00', 'mm'), ('工作位置', '150.00', 'mm'), ('运动速度', '20.0', 'mm/s'), ('加速时间', '0.30', 's')]
    for k, (label, value, unit) in enumerate(fields):
        x, y = 240 + (k % 2) * 390, 72 + (k // 2) * 144
        card(x, y, 378, 128)
        text(x + 20, y + 30, label, 17, weight=600)
        text(x + 20, y + 79, value, 32, weight=600)
        text(x + 180, y + 79, unit, 15, P['muted'])
        text(x + 20, y + 108, '示例值 · 编辑需权限', 13, P['muted'])
        rect(x + 300, y + 22, 56, 36, '#F1F4F5', P['border'], 5)
        text(x + 328, y + 46, '编辑', 14, P['primary'], anchor='middle')
    text(242, 390, '参数保持正常大小，页面下方保留留白。', 14, P['muted'])
    button(240, 436, 188, '保存参数', True)
    button(440, 436, 188, '恢复显示值')
    end()


def polygon(points, color, opacity=1):
    parts.append(f'<polygon points="{points}" fill="{color}" opacity="{opacity}" stroke="#8B9CA5" stroke-width="1"/>')


def prism(x, y, w, d, h, color='#A7B6BF'):
    polygon(f'{x},{y} {x+w},{y} {x+w+d},{y-d/2} {x+d},{y-d/2}', '#D4DEE2')
    polygon(f'{x},{y} {x+w},{y} {x+w},{y+h} {x},{y+h}', color)
    polygon(f'{x+w},{y} {x+w+d},{y-d/2} {x+w+d},{y+h-d/2} {x+w},{y+h}', '#81939F')


def equipment():
    page(1080, 756, '设备视图', '设备功能')
    card(16, 72, 656, 366)
    text(36, 103, '执行区总览', 18, weight=600)
    for k, n in enumerate(['总览', '执行区', '滑轨']): button(370 + k * 96, 84, 84, n, k == 0, h=34)
    parts.append('<ellipse cx="350" cy="356" rx="235" ry="32" fill="#263645" opacity="0.08"/>')
    # Original schematic geometry, not a model of any production equipment.
    polygon('94,330 480,330 590,250 204,250', '#C8D2D5', .35)
    for a, b, c, d in [(120, 338, 120, 214), (525, 292, 525, 160), (224, 264, 224, 144)]:
        line(a, b, c, d, '#C6CED1', 'stroke-opacity="0.45" stroke-width="9"')
    prism(155, 308, 320, 60, 13, '#A4B5BE')
    prism(186, 270, 320, 12, 8, '#BECBD2')
    prism(304, 285, 74, 48, 34, '#445866')
    prism(138, 237, 88, 34, 48)
    prism(458, 237, 88, 34, 48)
    rect(226, 251, 62, 12, '#D7DFE3', '#9AAAB4', 2)
    rect(396, 251, 62, 12, '#D7DFE3', '#9AAAB4', 2)
    rect(284, 240, 14, 45, P['primary'], radius=2)
    rect(388, 240, 14, 45, P['primary'], radius=2)
    circle(294, 233, 7, P['success'])
    circle(392, 233, 7, P['waiting'])
    line(294, 226, 246, 170, P['success'])
    text(153, 160, 'A · 输入已确认', 15, P['success'], 600)
    line(392, 226, 432, 170, P['waiting'])
    text(399, 160, 'B · 等待到位', 15, P['waiting'], 600)
    text(36, 406, '虚构几何示意 / 非实际模型 / 无实时信号', 13, P['muted'])
    card(688, 72, 320, 366)
    text(708, 105, 'B · 横移执行件', 19, weight=600)
    chip(708, 124, '等待输入确认', 'waiting', 164)
    for k, (label, value) in enumerate([('输出方向', '向产品侧'), ('原位输入', '0'), ('工作位输入', '0'), ('等待时长', '0.8 s')]):
        y = 190 + k * 42
        text(708, y, label, 15, P['muted'])
        text(986, y, value, 17, weight=500, anchor='end')
        line(708, y + 12, 986, y + 12)
    text(708, 374, '估算行程', 14, P['muted'])
    rect(708, 388, 278, 7, '#E2E7E6', radius=3)
    rect(708, 388, 215, 7, P['waiting'], radius=3)
    text(708, 421, '输入确认前，不判定到位。', 14, P['waiting'])
    for k, (name, note, state) in enumerate([('左分支', '夹紧已确认 · 等待下步', 'success'), ('右分支', '横移中 · 等待工作位', 'waiting')]):
        x = 16 + k * 334
        card(x, 452, 322, 76)
        circle(x + 21, 477, 5, P[state])
        text(x + 36, 483, name, 17, weight=600)
        text(x + 18, 512, note, 14, P['muted'])
    card(688, 452, 320, 76)
    text(708, 481, '产品滑轨', 17, weight=600)
    text(708, 511, '产品存在 · 定位等待', 14, P['muted'])
    end()


def main():
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="2136" height="1408" viewBox="0 0 2136 1408" font-family="Microsoft YaHei, sans-serif">')
    rect(0, 0, 2136, 1408, '#E8ECEB', radius=0)
    text(32, 43, 'B STYLE  /  原生 HMI 布局参考', 30, weight=700)
    text(32, 77, '暖白底 · 石板蓝 · 克制层次 · 固定导航 · 清楚反馈', 18, P['muted'])
    text(2104, 52, '原创通用示意 · 非实机截图', 18, P['muted'], anchor='end')
    cylinder(); servo(); parameters(); equipment()
    text(32, 1390, '参考画布 1024 × 600  |  所有名称、数值与模型均为虚构  |  实际绑定与效果需在自己的工程中验证', 15, P['muted'])
    parts.append('</svg>')
    svg = '\n'.join(parts)
    out = ROOT / 'docs/assets'; out.mkdir(parents=True, exist_ok=True)
    (out / 'hmi-b-reference.svg').write_text(svg, encoding='utf-8')
    _shoot('<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0">' + svg + '</body></html>',
           2136, 1408, out / 'hmi-b-reference.png')
    print('Rendered synthetic SVG/PNG reference board')


if __name__ == '__main__':
    main()
