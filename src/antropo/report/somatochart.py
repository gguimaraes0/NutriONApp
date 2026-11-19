"""Moldura da somatocarta (triângulo curvo de Heath & Carter), compartilhada pelos relatórios.

X = ectomorfia - endomorfia;  Y = 2 * mesomorfia - (endomorfia + ectomorfia).
Cantos: endomorfia embaixo à esquerda, mesomorfia no topo, ectomorfia embaixo à direita.
O contorno é uma aproximação: três lados que abaulam para fora, ligados pelos extremos 9-1-1, 1-9-1 e 1-1-9.
"""
from __future__ import annotations

from typing import Callable, List, Tuple

XMIN, XMAX, YMIN, YMAX = -9.0, 9.0, -12.0, 17.5
_VERTS = [(-8.0, -8.0), (0.0, 16.0), (8.0, -8.0)]          # endo, meso, ecto no máximo (9-1-1, 1-9-1, 1-1-9)
_CENTER = (0.0, 0.0)
_BULGE = 0.20                                               # quanto cada lado abaula para fora (fração do comprimento)


def _chaikin(pts: List[Tuple[float, float]], rounds: int = 2) -> List[Tuple[float, float]]:
    for _ in range(rounds):
        out = []
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        pts = out
    return pts


def outline_points(steps: int = 24) -> List[Tuple[float, float]]:
    """Pontos do contorno (em unidades da somatocarta), no sentido anti-horário a partir do canto endomórfico."""
    pts: List[Tuple[float, float]] = []
    for i in range(3):
        a, b = _VERTS[i], _VERTS[(i + 1) % 3]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dy = mx - _CENTER[0], my - _CENTER[1]
        norm = (dx * dx + dy * dy) ** 0.5 or 1.0
        length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        cx, cy = mx + dx / norm * _BULGE * length * 2, my + dy / norm * _BULGE * length * 2   # ponto de controle
        for k in range(steps):
            t = k / steps
            pts.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * cx + t * t * b[0],
                        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * cy + t * t * b[1]))
    return _chaikin(pts, 2)


def draw_frame(p, x: float, y: float, w: float, h: float) -> Tuple[Callable[[float], float], Callable[[float], float]]:
    """Desenha fundo, grade e o contorno curvo dentro do retângulo (x, y, w, h); devolve as funções X(v) e Y(v)."""
    c = p.c
    s = min(w / (XMAX - XMIN), h / (YMAX - YMIN))            # mesma escala nos dois eixos: o triângulo não deforma
    x0 = x + (w - s * (XMAX - XMIN)) / 2                      # centralizado na largura disponível
    X = lambda v: x0 + (min(max(v, XMIN), XMAX) - XMIN) * s
    Y = lambda v: y + (min(max(v, YMIN), YMAX) - YMIN) * s
    xl, xr, yt = X(XMIN), X(XMAX), Y(YMAX)
    pts = outline_points()

    def path():
        pth = c.beginPath()
        pth.moveTo(X(pts[0][0]), Y(pts[0][1]))
        for px, py in pts[1:]:
            pth.lineTo(X(px), Y(py))
        pth.close()
        return pth

    c.saveState()
    c.clipPath(path(), stroke=0, fill=0)
    c.setFillColor(p.col["accent_soft"]); c.rect(xl, y, xr - xl, yt - y, fill=1, stroke=0)
    c.setStrokeColor(p.col["border"]); c.setLineWidth(0.5)
    for gx in range(-8, 9, 4):
        c.line(X(gx), y, X(gx), yt)
    for gy in range(-8, 17, 4):
        c.line(xl, Y(gy), xr, Y(gy))
    c.setStrokeColor(p.col["muted"]); c.setLineWidth(0.7); c.setDash(3, 3)
    c.line(X(0), y, X(0), yt); c.line(xl, Y(0), xr, Y(0)); c.setDash()
    c.restoreState()
    c.setStrokeColor(p.col["muted"]); c.setLineWidth(1.1)
    c.drawPath(path(), fill=0, stroke=1)
    # nomes dos três cantos
    p.text(X(-8.8), Y(-8), "Endomorfia", 6.5, True, "muted", "r")
    p.text(X(8.8), Y(-8), "Ectomorfia", 6.5, True, "muted")
    p.text(X(0), Y(16) + 5, "Mesomorfia", 6.5, True, "muted", "c")
    return X, Y
