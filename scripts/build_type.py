"""Draw the original Helio Arc family. Run with fontTools, Brotli and skia-pathops."""

from math import cos, pi, sin
from pathlib import Path
from unicodedata import normalize

import pathops
from fontTools import agl
from fontTools.feaLib.builder import addOpenTypeFeaturesFromString
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.svgLib.path import parse_path

# The strokes below run along the spine of each letter. The origins are
# local to the drawing, before side bearings and optical adjustments.
OUT = Path(__file__).resolve().parents[1] / "frontend/src/assets/type"
BUTT, ROUND = pathops.LineCap.BUTT_CAP, pathops.LineCap.ROUND_CAP
SOFT = pathops.LineJoin.ROUND_JOIN
UNION = pathops.PathOp.UNION


def shape(data):
    path = pathops.Path()
    parse_path(data, path.getPen())
    return path


def merge(*parts):
    outline = parts[0]
    for part in parts[1:]:
        outline = pathops.op(outline, part, UNION)
    return outline


def outline(path, width, cap=ROUND, join=SOFT):
    p = pathops.Path()
    p.addPath(path)
    p.stroke(width, cap, join, 3)
    p.convertConicsToQuads(0.4)
    return p


def round_edges(path, radius):
    return merge(path, outline(path, 2 * radius))


def oval(x, y, rx, ry, k=0.552):
    a, b = k * rx, k * ry
    p = pathops.Path()
    p.moveTo(x - rx, y)
    p.cubicTo(x - rx, y + b, x - a, y + ry, x, y + ry)
    p.cubicTo(x + a, y + ry, x + rx, y + b, x + rx, y)
    p.cubicTo(x + rx, y - b, x + a, y - ry, x, y - ry)
    p.cubicTo(x - a, y - ry, x - rx, y - b, x - rx, y)
    p.close()
    return p


def draw(display, weight):
    # Text has wider apertures, rounder bowls, less ornament and more space.
    width = {400: 85, 550: 96, 650: 109, 720: 126}[weight]
    radius = 18 if display else 10
    soft = 0.674 if display else 0.598
    b = radius
    t = 700 - b
    x = 516 - b
    lo = round(width / 2 - 10)
    hi = 516 - lo
    top = 700 - lo
    letters = {}

    def put(char, *parts, space=(49, 49)):
        letters[char] = (merge(*parts), space)

    def stroke(data, factor=1, corner=SOFT, end=BUTT):
        s = shape(data) if isinstance(data, str) else data
        stroked = outline(s, width * factor - 2 * radius, end, corner)
        return round_edges(pathops.simplify(stroked), radius)

    def line(x0, y0, x1, y1, factor=1):
        return stroke(f"M{x0} {y0} L{x1} {y1}", factor)

    def dot(cx, cy, r):
        return oval(cx, cy, r, r, soft)

    def sun(cx, cy):
        if not display:
            return dot(cx, cy, width * 0.64)
        # A small, four-pointed glint over the i and j.
        star = shape("M0 77 Q19 19 77 0 Q19 -19 0 -77 Q-19 -19 -77 0 Q-19 19 0 77 Z")
        return round_edges(star, 12).transform(translateX=cx, translateY=cy)

    base = line(0, b, 0, t)
    asc = line(0, b, 0, 744 - b)
    short = line(0, b, 0, x)
    bowl = stroke(oval(200, 258, 200, 258 - lo, soft))
    capital = stroke(oval(267, 350, 267, 350 - lo, soft))
    put("O", capital, space=(41, 41))
    put("Q", capital, stroke("M330 178 L586 -65", 0.91), space=(41, 6))
    put(
        "A",
        stroke(f"M0 {b - 2} L245 {top - 11} Q260 {top + 18} 275 {top - 11} L520 {b - 2}"),
        line(64, 189, 461, 189, 0.91),
        space=(14, 14),
    )
    put(
        "B",
        base,
        stroke(
            f"M0 {700 - width / 2} H235 Q432 {700 - width / 2} 432 505 Q432 361 244 361 H0 "
            f"M232 361 Q471 361 471 203 Q471 {width / 2} 246 {width / 2} H0"
        ),
        space=(65, 40),
    )
    arc = (
        f"M514 499 C489 {top - 9} 376 {top} 259 {top} C64 {top} 0 561 0 350 C0 140 64 {lo} 259 {lo}"
    )
    put("C", stroke(arc + f" C376 {lo} 489 {lo + 9} 514 201"), space=(41, 41))
    put(
        "D",
        stroke(
            f"M0 {width / 2} V{700 - width / 2} H196 C419 {700 - width / 2} 508 578 508 350 "
            f"C508 122 419 {width / 2} 196 {width / 2} Z"
        ),
        space=(65, 41),
    )
    put(
        "E",
        stroke(f"M438 {700 - width / 2} H0 V{width / 2} H451"),
        line(0, 358, 366, 358, 0.92),
        space=(65, 41),
    )
    put(
        "F", stroke(f"M448 {700 - width / 2} H0 V{b}"), line(0, 335, 370, 335, 0.93), space=(65, 24)
    )
    put("G", stroke(arc + f" C447 {lo} 529 128 529 296 V330 H281"), space=(41, 53))
    put("H", base, line(0, 359, 483, 359, 0.96), line(483, b, 483, t), space=(65, 65))
    put("I", base, space=(78, 78))
    put("J", stroke(f"M0 212 C0 98 62 {lo} 195 {lo} Q405 {lo} 405 264 V{t}"), space=(25, 59))
    put(
        "K",
        base,
        stroke(f"M-10 240 L445 {t}", 0.98),
        stroke(f"M180 413 L478 {b}", 1.01),
        space=(65, 13),
    )
    put("L", stroke(f"M0 {t} V{width / 2} H425"), space=(65, 21))
    put(
        "M",
        stroke(f"M0 {b} V{top - 2} L294 215 Q307 192 320 215 L614 {top - 2} V{b}", 0.97),
        space=(65, 65),
    )
    put("N", stroke(f"M0 {b} V{top - 3} L491 {lo + 3} V{t}"), space=(65, 65))
    p = stroke(f"M0 {b} V{700 - width / 2} H228 Q465 {700 - width / 2} 465 461 Q465 259 230 259 H0")
    put("P", p, space=(65, 35))
    put("R", p, stroke(f"M245 270 L482 {b}"), space=(65, 21))
    put(
        "S",
        stroke(
            f"M460 518 C436 {top - 8} 326 {top} 230 {top} C111 {top} 8 {top - 35} 8 507 "
            f"C8 282 466 427 466 204 C466 83 374 {lo} 235 {lo} Q26 {lo} -5 194"
        ),
        space=(42, 42),
    )
    put(
        "T",
        line(0, b, 0, 674),
        line(-262, 700 - width / 2, 262, 700 - width / 2, 0.98),
        space=(23, 23),
    )
    put("U", stroke(f"M0 {t} V270 Q0 {lo} 242 {lo} Q484 {lo} 484 270 V{t}"), space=(60, 60))
    put(
        "V",
        stroke(f"M0 {t + 2} L232 {lo + 11} Q245 {lo - 16} 258 {lo + 11} L490 {t + 2}"),
        space=(16, 16),
    )
    put("W", stroke(f"M0 {t} L151 {lo + 5} L349 520 L547 {lo + 5} L698 {t}", 0.98), space=(18, 18))
    put("X", stroke(f"M0 {b} L480 {t} M4 {t} L476 {b}"), space=(14, 14))
    put("Y", stroke(f"M0 {t} L245 312 L490 {t}"), line(245, 320, 245, b), space=(15, 15))
    put("Z", stroke(f"M10 {700 - width / 2} H453 L0 {width / 2} H470", 0.98), space=(38, 38))

    put("a", bowl, line(400, b, 400, x), space=(38, 56))
    put("b", asc, bowl, space=(56, 38))
    put(
        "c",
        stroke(f"M384 350 Q356 {hi} 203 {hi} Q0 {hi} 0 258 Q0 {lo} 203 {lo} Q356 {lo} 384 166"),
        space=(39, 36),
    )
    put("d", bowl, line(400, b, 400, 744 - b), space=(38, 56))
    put(
        "e",
        stroke(
            f"M368 123 C334 69 289 {lo} 196 {lo} Q0 {lo} 0 258 Q0 {hi} 201 {hi} "
            "Q394 " + str(hi) + " 394 264 H12",
            0.93,
        ),
        space=(38, 36),
    )
    put(
        "f",
        stroke(f"M79 {b} V531 Q79 {744 - width / 2} 243 {744 - width / 2} H300"),
        line(-20, 516 - width / 2, 254, 516 - width / 2, 0.89),
        space=(17, 10),
    )
    put(
        "g",
        bowl,
        stroke(
            f"M400 {x} V43 Q400 {-209 + width / 2} 190 {-209 + width / 2} "
            f"Q61 {-209 + width / 2} 9 -85"
        ),
        space=(38, 56),
    )
    shoulder = stroke(f"M0 270 Q0 {hi} 207 {hi} Q388 {hi} 388 285 V{b}")
    put("h", asc, shoulder, space=(56, 53))
    put("i", short, sun(0, 664), space=(41, 41) if display else (54, 54))
    put(
        "j",
        stroke(f"M0 {x} V0 Q0 {-209 + width / 2} -127 {-209 + width / 2} H-160"),
        sun(0, 664),
        space=(-85, 49),
    )
    put(
        "k",
        asc,
        stroke(f"M-8 169 L340 {x}", 0.96),
        stroke(f"M137 306 L366 {b}", 0.97),
        space=(56, 14),
    )
    put("l", stroke(f"M0 {744 - b} V172 Q0 {width / 2} 111 {width / 2} H142"), space=(55, 21))
    put(
        "m",
        short,
        stroke(f"M0 289 Q0 {hi} 172 {hi} Q330 {hi} 330 294 V{b}"),
        stroke(f"M330 277 Q330 {hi} 508 {hi} Q660 {hi} 660 294 V{b}"),
        space=(56, 53),
    )
    put("n", short, shoulder, space=(56, 53))
    put("o", bowl, space=(38, 38))
    put("p", line(0, -200 + b, 0, x), bowl, space=(56, 38))
    put("q", bowl, line(400, -200 + b, 400, x), space=(38, 56))
    put("r", short, stroke(f"M0 245 Q0 {hi - 6} 218 {hi - 6} H264"), space=(56, 12))
    put(
        "s",
        stroke(
            f"M341 372 Q322 {hi + 3} 180 {hi + 3} Q14 {hi + 3} 14 370 "
            f"C14 201 352 321 352 151 Q352 {lo - 3} 183 {lo - 3} Q32 {lo - 3} 4 144",
            0.92,
        ),
        space=(40, 40),
    )
    put(
        "t",
        stroke(f"M80 641 V199 Q80 {width / 2} 228 {width / 2} H285"),
        line(-22, 516 - width / 2, 267, 516 - width / 2, 0.9),
        space=(19, 24),
    )
    put(
        "u",
        short.transform(translateX=388),
        stroke(f"M388 246 Q388 {lo} 181 {lo} Q0 {lo} 0 231 V{x}"),
        space=(53, 56),
    )
    put(
        "v",
        stroke(f"M0 {x + 2} L185 {lo + 8} Q197 {lo - 11} 209 {lo + 8} L394 {x + 2}"),
        space=(13, 13),
    )
    put("w", stroke(f"M0 {x} L131 {lo + 3} L299 409 L467 {lo + 3} L598 {x}", 0.96), space=(14, 14))
    put("x", stroke(f"M0 {b} L364 {x} M0 {x} L364 {b}", 0.98), space=(16, 16))
    put(
        "y",
        stroke(
            f"M0 {x} L188 57 L222 57 M407 {x} L192 -19 "
            f"Q144 {-209 + width / 2} -8 {-209 + width / 2} H-43"
        ),
        space=(12, 12),
    )
    put("z", stroke(f"M4 {516 - width / 2} H355 L0 {width / 2} H363", 0.93), space=(36, 36))

    # The digit widths are fixed during spacing, independent of ink bounds.
    put("0", stroke(oval(208, 350, 208, 350 - lo, 0.74)))
    put(
        "1",
        stroke(f"M-195 498 L-12 {top - 5} H0 V{b}"),
        line(-181, width / 2, 178, width / 2, 0.94),
    )
    put(
        "2",
        stroke(f"M0 488 Q9 {top} 212 {top} Q411 {top} 411 491 C411 290 0 317 0 {width / 2} H433"),
    )
    put(
        "3",
        stroke(
            f"M2 516 Q32 {top} 212 {top} Q404 {top} 404 501 Q404 362 223 362 H138 "
            f"M203 362 Q424 362 424 204 Q424 {lo} 210 {lo} Q23 {lo} -9 188"
        ),
    )
    put("4", stroke(f"M485 192 H0 L304 {top - 3} H345 V{b}", 0.96))
    put(
        "5",
        stroke(
            f"M398 {700 - width / 2} H45 L19 367 Q104 422 219 422 Q422 422 422 238 "
            f"Q422 {lo} 205 {lo} Q31 {lo} 3 188"
        ),
    )
    six = merge(
        stroke(oval(206, 228, 204, 228 - lo, 0.59)),
        stroke(f"M393 537 Q365 {top} 213 {top} Q0 {top} 0 375 V245"),
    )
    put("6", six)
    put("7", stroke(f"M0 {700 - width / 2} H423 L138 {b}"))
    put(
        "8",
        stroke(oval(203, 505, 184, 195 - lo, 0.58), 0.96),
        stroke(oval(203, 204, 207, 204 - lo, 0.58), 0.96),
    )
    put("9", six.transform(-1, 0, 0, -1, 410, 700))

    # Reading units, operators, punctuation and common currency signs.
    r = width * 0.66
    put(".", dot(0, r, r), space=(42, 42))
    put(",", stroke("M15 118 Q22 2 -57 -102", 0.9), space=(18, 55))
    put(":", dot(0, 393, r), dot(0, 80, r), space=(65, 65))
    put(";", dot(15, 393, r), letters[","][0], space=(30, 53))
    put("…", *[dot(i * 205, r, r) for i in range(3)])
    put("·", dot(0, 290, r), space=(79, 79))
    put("•", dot(0, 285, 103), space=(73, 73))
    put("°", stroke(oval(119, 597, 95, 95), 0.69), space=(29, 33))
    put("!", line(0, 216, 0, t), dot(0, r, r), space=(69, 69))
    put(
        "?",
        stroke(f"M0 512 Q15 {top} 192 {top} Q374 {top} 374 518 C374 365 177 397 177 250 V219"),
        dot(177, r, r),
    )
    put(
        "&",
        stroke(
            f"M579 6 L166 404 Q92 474 92 536 Q92 {top} 231 {top} Q376 {top} 376 537 "
            f"C376 369 18 363 18 187 Q18 {lo} 225 {lo} Q464 {lo} 502 326",
            0.93,
        ),
        space=(42, 25),
    )
    put(
        "%",
        stroke(oval(117, 535, 116, 137), 0.77),
        stroke(oval(547, 165, 116, 137), 0.77),
        line(90, b, 574, t, 0.77),
        space=(36, 36),
    )
    put("$", letters["S"][0], line(231, 791, 231, -88, 0.69))
    put(
        "£",
        stroke(
            f"M448 498 Q444 {top} 280 {top} Q90 {top} 106 490 L121 267 Q139 98 4 {width / 2} H477"
        ),
        line(7, 327, 342, 327, 0.82),
    )
    put("€", letters["C"][0], line(-115, 410, 304, 410, 0.66), line(-115, 282, 287, 282, 0.66))
    put(
        "@",
        stroke(oval(380, 291, 156, 164), 0.8),
        stroke(
            "M530 464 V220 C530 96 749 101 749 319 C749 528 621 673 377 673 "
            "C146 673 0 530 0 288 C0 19 208 -120 503 -61",
            0.8,
        ),
    )
    put(
        "#",
        line(200, 684, 72, 16, 0.8),
        line(456, 684, 328, 16, 0.8),
        line(14, 460, 562, 460, 0.8),
        line(-34, 229, 514, 229, 0.8),
    )
    for c, length, y in [
        ("-", 288, 270),
        ("–", 467, 270),
        ("—", 794, 270),
        ("−", 473, 311),
        ("_", 526, -113),
    ]:
        put(c, line(0, y, length, y, 0.8), space=(40, 40))
    put("+", line(0, 311, 473, 311, 0.84), line(236, 75, 236, 547, 0.84))
    put("=", line(0, 409, 469, 409, 0.82), line(0, 213, 469, 213, 0.82))
    put("×", line(0, 134, 354, 488, 0.82), line(0, 488, 354, 134, 0.82))
    put(
        "*",
        *[
            line(0, 0, 0, 182, 0.73).transform(cos(a), sin(a), -sin(a), cos(a), 172, 541)
            for a in (i * 2 * pi / 5 for i in range(5))
        ],
    )
    put("/", line(0, -94, 334, 767, 0.82), space=(26, 26))
    put("\\", line(0, 767, 334, -94, 0.82), space=(26, 26))
    put("|", line(0, -130, 0, 778, 0.76), space=(90, 90))
    put("(", stroke("M200 765 Q-114 300 200 -166", 0.83))
    put("[", stroke("M186 735 H0 V-133 H186", 0.83))
    put(
        "{",
        stroke(
            "M241 736 Q80 736 80 575 V413 Q80 295 -33 295 Q80 295 80 178 V29 Q80 -132 241 -132",
            0.81,
        ),
    )
    put("<", stroke("M404 520 L0 311 L404 102", 0.85))
    for left, right in zip("([{<", ")]}>", strict=True):
        put(right, letters[left][0].transform(scaleX=-1))
    put("'", line(0, 698, 0, 476, 0.8))
    put('"', letters["'"][0], letters["'"][0].transform(translateX=188))
    put("’", stroke("M28 711 Q25 578 -42 497", 0.82))
    put("‘", letters["’"][0].transform(-1, 0, 0, -1, 0, 1208))
    for a, c in zip("‘’", "“”", strict=True):
        put(c, letters[a][0], letters[a][0].transform(translateX=184))
    put("^", stroke("M0 399 L201 665 L401 399", 0.84))
    put("~", stroke("M0 256 C137 477 317 157 456 374", 0.8))
    put("\u2009", pathops.Path(), space=(87, 87))
    put(" ", pathops.Path(), space=(134, 134))
    put(chr(96), line(0, 728, 144, 611, 0.77))
    for char, number in zip("²³", "23", strict=True):
        put(char, letters[number][0].transform(0.57, 0, 0, 0.57, 0, 343), space=(22, 23))
    # Common Latin accents, including names entered by the household.
    put("ı", short, space=(57, 57))
    put("Ø", capital, line(-10, -13, 544, 718, 0.65), space=(27, 27))
    put("ø", bowl, line(-8, -9, 407, 520, 0.65), space=(24, 24))
    put(
        "ß",
        stroke(
            f"M0 {b} V513 Q0 {top + 34} 179 {top + 34} Q355 {top + 34} 355 550 Q355 428 210 385 "
            f"C485 354 472 {lo} 258 {lo} Q191 {lo} 158 78"
        ),
        space=(56, 42),
    )
    for name, sign in [
        ("Ł", line(-135, 265, 177, 455, 0.72)),
        ("ł", line(-119, 270, 115, 435, 0.72)),
    ]:
        put(name, letters["L" if name == "Ł" else "l"][0], sign, space=(13, 23))
    accents = {
        "\u0300": line(-91, 115, 47, 20, 0.74),
        "\u0301": line(91, 115, -47, 20, 0.74),
        "\u0302": stroke("M-133 10 L0 108 L133 10", 0.7),
        "\u0303": stroke("M-144 21 C-68 124 50 -19 141 89", 0.7),
        "\u0304": line(-141, 51, 141, 51, 0.69),
        "\u0307": dot(0, 53, width * 0.57),
        "\u0308": merge(dot(-99, 51, width * 0.51), dot(99, 51, width * 0.51)),
        "\u030a": stroke(oval(0, 54, 61, 61), 0.53),
        "\u030c": stroke("M-133 106 L0 10 L133 106", 0.7),
        "\u0327": stroke("M21 20 L-15 -61 Q83 -69 57 -128 Q40 -174 -65 -153", 0.65),
    }
    for code in range(192, 384):
        char = chr(code)
        parts = normalize("NFD", char)
        if len(parts) != 2 or parts[1] not in accents or parts[0] not in letters:
            continue
        base_char, combining = parts
        base_path, bearings = letters["ı" if base_char == "i" else base_char]
        x0, _, x1, _ = base_path.bounds
        mark = accents[combining]
        above = 781 if char.isupper() else 603
        height = 0 if combining == "\u0327" else above
        offset = 12 if combining == "\u030a" else 0
        mark = mark.transform(1, 0, 0, 1, (x0 + x1) / 2, height + offset)
        left, right = bearings
        put(
            char,
            base_path,
            mark,
            space=(left + min(0, mark.bounds[0] - x0), right + min(0, x1 - mark.bounds[2])),
        )
    return letters


def build(display, weight):
    letters = draw(display, weight)
    keys = {ord(c): agl.UV2AGL.get(ord(c), f"uni{ord(c):04X}") for c in letters}
    keys[160] = "space"
    keys[0x2011] = "hyphen"
    glyphs, metrics = {".notdef": TTGlyphPen(None).glyph()}, {".notdef": (570, 0)}
    for c, (outline_path, (left, right)) in letters.items():
        name = keys[ord(c)]
        pen = TTGlyphPen(None)
        if c.isspace():
            glyphs[name], metrics[name] = pen.glyph(), (left + right, 0)
            continue
        lower, _, upper, _ = outline_path.bounds
        scale = 1.027 if display else 0.973
        gap = 0 if display else 9
        if c.isdigit() and c.isascii():
            scale = 0.934
            adv = 601 if display else 584
            bearing = round((adv - scale * (upper - lower)) / 2)
        else:
            adv = round((upper - lower) * scale + left + right + 2 * gap)
            bearing = left + gap
        paths = outline_path.transform(scale, 0, 0, 1, bearing - lower * scale, 0)
        paths = pathops.simplify(paths, clockwise=True)
        paths.draw(Cu2QuPen(pen, 0.7))
        glyph = pen.glyph()
        glyph.recalcBounds(None)
        glyphs[name], metrics[name] = glyph, (adv, glyph.xMin)
    family = "Helio Arc " + ("Display" if display else "Text")
    style = {400: "Regular", 550: "Medium", 650: "SemiBold", 720: "Bold"}[weight]
    title = family + " " + style
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder(list(glyphs))
    builder.setupCharacterMap(keys)
    builder.setupGlyf(glyphs)
    builder.setupHorizontalMetrics(metrics)
    builder.setupHorizontalHeader(ascent=941, descent=-259)
    builder.setupNameTable(
        {
            "familyName": family,
            "styleName": style,
            "psName": family.replace(" ", "") + "-" + style,
            "uniqueFontIdentifier": title + " 1.0",
            "fullName": title,
            "version": "Version 1.000",
            "designer": "HelioSlate",
            "copyright": "Copyright 2026 HelioSlate contributors",
            "licenseDescription": "MIT License. See LICENSE in the HelioSlate distribution.",
        }
    )
    builder.setupOS2(
        sTypoAscender=941,
        sTypoDescender=-259,
        sTypoLineGap=0,
        usWinAscent=941,
        usWinDescent=259,
        usWeightClass=weight,
        sxHeight=516,
        sCapHeight=700,
        fsType=0,
    )
    builder.setupPost()
    builder.setupMaxp()
    kern = []
    for first, second, shift in [
        ("T", "aeouycgrvs", -71),
        ("VYW", "aoeucgs", -44),
        ("L", "TVWY", -60),
        ("A", "TVWY", -50),
        ("TVWY", "A", -54),
        ("F", "aeo", -34),
        ("P", "aeo", -23),
        ("P", "A", -56),
        ("r", "aceog", -21),
        ("r", ".,", -42),
        ("vwy", ".,", -58),
        ("vwy", "aoe", -16),
        ("aoegbpd", "vwxy", -10),
        ("f", "eoa", -15),
        ("K", "oea", -27),
        ("t", "eo", -12),
        ("O", "v", -14),
        ("I", "m", -12),
        ("k", "WM", 38),
        ("W", "h", 12),
        ("v", "i", 8),
        ("y", "f", 13),
        ("f", "i", 26),
        ("l", "i", 9),
    ]:
        for a in first:
            for b in second:
                kern.append(f"pos {keys[ord(a)]} {keys[ord(b)]} {shift};")
    addOpenTypeFeaturesFromString(builder.font, "feature kern { " + "\n".join(kern) + " } kern;")
    builder.font.recalcTimestamp = False
    builder.font["head"].created = builder.font["head"].modified = 3849724800
    builder.font.flavor = "woff2"
    builder.save(OUT / (title.lower().replace(" ", "-") + ".woff2"))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    for face, weights in [(True, (650, 720)), (False, (400, 550, 650))]:
        for face_weight in weights:
            build(face, face_weight)
