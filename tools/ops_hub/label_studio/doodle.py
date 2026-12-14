"""A small black-line doodle of a person with folded hands (namaskara / namaste).

It sits beside the Meesho note and says "please" without words. Pure vector
shapes: black on white only (thermal printers), no emoji glyphs, no stars.
"""

from __future__ import annotations

import pymupdf as fitz  # PyMuPDF

CANVAS_W, CANVAS_H = 100.0, 110.0
ASPECT = CANVAS_W / CANVAS_H  # width / height of the doodle's drawing area
BLACK, WHITE = (0, 0, 0), (1, 1, 1)


def doodle_width(height: float) -> float:
    return height * ASPECT


def draw_namaste(page: fitz.Page, rect: fitz.Rect) -> None:
    """Draw the doodle so that it fills `rect` (its height decides the scale)."""
    k = rect.height / CANVAS_H
    x_off = rect.x0 + (rect.width - CANVAS_W * k) / 2.0

    def P(x: float, y: float) -> fitz.Point:
        return fitz.Point(x_off + x * k, rect.y0 + y * k)

    line = max(0.6, 1.9 * k)

    # kurta / body
    page.draw_rect(fitz.Rect(P(27, 52), P(73, 107)), color=BLACK, fill=WHITE, width=line, radius=0.3)

    # arms: shoulder -> elbow (out and down) -> wrist (in, up to the hands)
    for sign in (-1, 1):
        page.draw_polyline([P(50 + sign * 19, 58), P(50 + sign * 29, 80), P(50 + sign * 7, 76)],
                           color=BLACK, width=line * 2.5, lineCap=1, lineJoin=1)

    # head, hair bun, hairline and bindi
    page.draw_circle(P(50, 26), 18 * k, color=BLACK, fill=WHITE, width=line)
    page.draw_circle(P(50, 6), 5.5 * k, color=BLACK, fill=BLACK, width=line * 0.5)
    page.draw_bezier(P(33, 20), P(40, 5), P(60, 5), P(67, 20), color=BLACK, width=line * 1.6)
    page.draw_circle(P(50, 15.5), 1.6 * k, color=BLACK, fill=BLACK, width=0)

    # closed, smiling eyes and a gentle smile
    for cx in (41, 59):
        page.draw_bezier(P(cx - 5, 27), P(cx - 3, 21), P(cx + 3, 21), P(cx + 5, 27), color=BLACK, width=line)
    page.draw_bezier(P(41, 35), P(46, 42), P(54, 42), P(59, 35), color=BLACK, width=line)

    # folded hands (anjali mudra): two palms pressed together, fingertips up
    hands = page.new_shape()
    hands.draw_bezier(P(50, 50), P(35, 58), P(38, 76), P(50, 83))
    hands.draw_bezier(P(50, 83), P(62, 76), P(65, 58), P(50, 50))
    hands.finish(color=BLACK, fill=WHITE, width=line * 1.2, closePath=False)
    hands.commit()
    page.draw_line(P(50, 55), P(50, 80), color=BLACK, width=line * 0.8)

    # a small heart: "with love"
    s = 6.0 * k
    c = P(86, 13)
    heart = page.new_shape()
    heart.draw_bezier(fitz.Point(c.x, c.y + s), fitz.Point(c.x - 1.2 * s, c.y + 0.1 * s),
                      fitz.Point(c.x - 0.8 * s, c.y - 0.9 * s), fitz.Point(c.x, c.y - 0.35 * s))
    heart.draw_bezier(fitz.Point(c.x, c.y - 0.35 * s), fitz.Point(c.x + 0.8 * s, c.y - 0.9 * s),
                      fitz.Point(c.x + 1.2 * s, c.y + 0.1 * s), fitz.Point(c.x, c.y + s))
    heart.finish(color=BLACK, fill=BLACK, width=0.3, closePath=False)
    heart.commit()
