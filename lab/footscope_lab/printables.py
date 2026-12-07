"""Things to print: the calibration board, at true size, as a PDF."""

from __future__ import annotations

import io

from PIL import Image

from .calibration import BoardSpec, board_image

# Board sizes for common paper. Squares are as big as the paper allows, so phones see them from further away.
PRESETS = {
    "A4": BoardSpec(cols=5, rows=4, square_m=0.050, marker_m=0.038),
    "A3": BoardSpec(cols=5, rows=4, square_m=0.070, marker_m=0.053),
    "A2": BoardSpec(cols=5, rows=4, square_m=0.100, marker_m=0.075),
    "Letter": BoardSpec(cols=5, rows=4, square_m=0.048, marker_m=0.036),
}
PAPER_MM = {"A4": (297, 210), "A3": (420, 297), "A2": (594, 420), "Letter": (279.4, 215.9)}


def board_pdf(preset: str = "A3", dpi: int = 200) -> bytes:
    """One page, landscape, board centred, with a ruler line to check the printer did not shrink it."""
    from PIL import ImageDraw

    spec = PRESETS[preset]
    pw, ph = PAPER_MM[preset]
    px = lambda mm: int(round(mm / 25.4 * dpi))  # noqa: E731
    page = Image.new("L", (px(pw), px(ph)), 255)
    b = board_image(spec, dpi=dpi, margin_mm=0)
    bi = Image.fromarray(b)
    x0 = (page.width - bi.width) // 2
    y0 = px(14)
    page.paste(bi, (x0, y0))
    d = ImageDraw.Draw(page)
    y = y0 + bi.height + px(6)
    d.line([(x0, y), (x0 + px(100), y)], fill=0, width=max(2, px(0.6)))
    for k in range(11):
        d.line([(x0 + px(10 * k), y - px(2)), (x0 + px(10 * k), y + px(2))], fill=0, width=2)
    d.text((x0 + px(104), y - px(3)),
           f"This line must measure exactly 10 cm. Print at 100 % (no 'fit to page'). FootScope Lab board {preset}: "
           f"{spec.cols}x{spec.rows} squares of {spec.square_m * 1000:.0f} mm. Stand it upright facing the phones.", fill=0)
    buf = io.BytesIO()
    page.convert("RGB").save(buf, "PDF", resolution=dpi)
    return buf.getvalue()
