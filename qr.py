"""
Pure-Python zero-dependency QR Code generator (Byte mode, ECC Level L, Versions 1-15).
Outputs both terminal Unicode blocks and crisp SVG markup.
"""

# Capacities (bytes) for Byte mode, ECC Level L, Versions 1..15
_BYTE_CAP_L = [
    0, 17, 32, 53, 78, 106, 134, 154, 192, 230, 271, 321, 367, 425, 458, 520
]

# Total codewords & EC codewords per block for Level L, Versions 1..15:
# (total_data_cw, ec_cw_per_block, g1_blocks, g1_data_cw, g2_blocks, g2_data_cw)
_RS_L = {
    1:  (19,  7,  1, 19, 0, 0),
    2:  (34,  10, 1, 34, 0, 0),
    3:  (55,  15, 1, 55, 0, 0),
    4:  (80,  20, 1, 80, 0, 0),
    5:  (108, 26, 1, 108, 0, 0),
    6:  (136, 18, 2, 68, 0, 0),
    7:  (156, 20, 2, 78, 0, 0),
    8:  (194, 24, 2, 97, 0, 0),
    9:  (232, 30, 2, 116, 0, 0),
    10: (274, 18, 2, 68, 2, 69),
    11: (324, 20, 4, 81, 0, 0),
    12: (370, 24, 2, 92, 2, 93),
    13: (428, 26, 4, 107, 0, 0),
    14: (461, 30, 3, 115, 1, 116),
    15: (523, 22, 5, 87, 1, 88),
}

_ALIGN_POS = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
    11: [6, 30, 54],
    12: [6, 32, 58],
    13: [6, 34, 62],
    14: [6, 26, 46, 66],
    15: [6, 26, 48, 70],
}

# GF(256) tables with primitive polynomial 0x11d
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen_poly(deg: int) -> list:
    poly = [1]
    for i in range(deg):
        nxt = [0] * (len(poly) + 1)
        factor = _EXP[i]
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, factor)
        poly = nxt
    return poly


def _rs_encode(data: list, ec_len: int) -> list:
    gen = _rs_gen_poly(ec_len)
    res = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _encode_data(text: str):
    raw = text.encode("utf-8")
    n = len(raw)
    ver = 0
    for v in range(1, 16):
        if n <= _BYTE_CAP_L[v]:
            ver = v
            break
    if ver == 0:
        raise ValueError(f"Text too long for QR (max 520 bytes, got {n})")

    total_data_cw, ec_cw, g1_b, g1_cw, g2_b, g2_cw = _RS_L[ver]
    bits = []

    def push_bits(val: int, length: int):
        for k in range(length - 1, -1, -1):
            bits.append((val >> k) & 1)

    push_bits(0b0100, 4)  # Byte mode
    push_bits(n, 8 if ver < 10 else 16)
    for b in raw:
        push_bits(b, 8)

    max_bits = total_data_cw * 8
    term_len = min(4, max_bits - len(bits))
    push_bits(0, term_len)
    while len(bits) % 8 != 0:
        bits.append(0)

    cw = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i:i + 8]:
            val = (val << 1) | b
        cw.append(val)

    pad_bytes = [0xEC, 0x11]
    p_idx = 0
    while len(cw) < total_data_cw:
        cw.append(pad_bytes[p_idx % 2])
        p_idx += 1

    # Split into RS blocks & interleave
    data_blocks = []
    ec_blocks = []
    offset = 0
    for _ in range(g1_b):
        blk = cw[offset:offset + g1_cw]
        offset += g1_cw
        data_blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, ec_cw))
    for _ in range(g2_b):
        blk = cw[offset:offset + g2_cw]
        offset += g2_cw
        data_blocks.append(blk)
        ec_blocks.append(_rs_encode(blk, ec_cw))

    final_cw = []
    max_d = max(len(b) for b in data_blocks)
    for i in range(max_d):
        for b in data_blocks:
            if i < len(b):
                final_cw.append(b[i])
    for i in range(ec_cw):
        for b in ec_blocks:
            final_cw.append(b[i])

    out_bits = []
    for c in final_cw:
        for k in range(7, -1, -1):
            out_bits.append((c >> k) & 1)
    # Remainder bits (Versions 2..6: 7, 7..13: 0, 14..15: 3)
    rem = 7 if 2 <= ver <= 6 else (3 if ver >= 14 else 0)
    out_bits.extend([0] * rem)
    return ver, out_bits


def _build_matrix(ver: int, data_bits: list):
    size = ver * 4 + 17
    mat = [[None] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: int, is_fixed: bool = True):
        mat[r][c] = val
        if is_fixed:
            fixed[r][c] = True

    def place_finder(r0: int, c0: int):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < size and 0 <= c < size:
                    if 0 <= dr <= 6 and 0 <= dc <= 6:
                        on = (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
                        set_mod(r, c, 1 if on else 0)
                    else:
                        set_mod(r, c, 0)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    # Alignment patterns
    pos = _ALIGN_POS[ver]
    for r0 in pos:
        for c0 in pos:
            if fixed[r0][c0]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    on = (abs(dr) == 2 or abs(dc) == 2 or (dr == 0 and dc == 0))
                    set_mod(r0 + dr, c0 + dc, 1 if on else 0)

    # Timing patterns
    for i in range(8, size - 8):
        v = 1 if i % 2 == 0 else 0
        if not fixed[6][i]:
            set_mod(6, i, v)
        if not fixed[i][6]:
            set_mod(i, 6, v)

    # Dark module + reserve format/version areas
    set_mod(size - 8, 8, 1)
    for i in range(9):
        if not fixed[8][i]:
            fixed[8][i] = True
        if not fixed[i][8]:
            fixed[i][8] = True
    for i in range(8):
        if not fixed[8][size - 1 - i]:
            fixed[8][size - 1 - i] = True
        if not fixed[size - 1 - i][8]:
            fixed[size - 1 - i][8] = True

    if ver >= 7:
        ver_bits = _version_bits(ver)
        for i in range(18):
            bit = (ver_bits >> i) & 1
            r = i // 3
            c = size - 11 + (i % 3)
            set_mod(r, c, bit)
            set_mod(c, r, bit)

    # Place data bits in zigzag
    idx = 0
    up = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not fixed[r][c]:
                    mat[r][c] = data_bits[idx] if idx < len(data_bits) else 0
                    idx += 1
        up = not up
        col -= 2

    # Choose best mask (0..7)
    best_mat = None
    best_pen = 10**9
    for mask in range(8):
        cand = [row[:] for row in mat]
        for r in range(size):
            for c in range(size):
                if not fixed[r][c] and _mask_cond(mask, r, c):
                    cand[r][c] ^= 1
        _apply_format(cand, size, mask)
        pen = _penalty(cand, size)
        if pen < best_pen:
            best_pen = pen
            best_mat = cand
    return best_mat


def _mask_cond(mask: int, r: int, c: int) -> bool:
    if mask == 0: return (r + c) % 2 == 0
    if mask == 1: return r % 2 == 0
    if mask == 2: return c % 3 == 0
    if mask == 3: return (r + c) % 3 == 0
    if mask == 4: return (r // 2 + c // 3) % 2 == 0
    if mask == 5: return (r * c) % 2 + (r * c) % 3 == 0
    if mask == 6: return ((r * c) % 2 + (r * c) % 3) % 2 == 0
    return ((r + c) % 2 + (r * c) % 3) % 2 == 0


def _format_bits(mask: int) -> int:
    # ECC Level L = 01
    data = (0b01 << 3) | mask
    rem = data << 10
    gen = 0b10100110111
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= gen << i
    return ((data << 10) | rem) ^ 0b101010000010010


def _version_bits(ver: int) -> int:
    rem = ver << 12
    gen = 0b1111100100101
    for i in range(5, -1, -1):
        if rem & (1 << (i + 12)):
            rem ^= gen << i
    return (ver << 12) | rem


def _apply_format(mat: list, size: int, mask: int):
    fmt = _format_bits(mask)
    for i in range(6):
        bit = (fmt >> i) & 1
        mat[8][i] = bit
        mat[size - 1 - i][8] = bit
    mat[8][7] = (fmt >> 6) & 1
    mat[8][8] = (fmt >> 7) & 1
    mat[7][8] = (fmt >> 8) & 1
    mat[size - 7][8] = (fmt >> 6) & 1
    for i in range(9, 15):
        bit = (fmt >> i) & 1
        mat[14 - i][8] = bit
        mat[8][size - 15 + i] = bit


def _penalty(mat: list, size: int) -> int:
    pen = 0
    for r in range(size):
        run = 1
        for c in range(1, size):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    pen += 3 + (run - 5)
                run = 1
        if run >= 5:
            pen += 3 + (run - 5)
    for c in range(size):
        run = 1
        for r in range(1, size):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    pen += 3 + (run - 5)
                run = 1
        if run >= 5:
            pen += 3 + (run - 5)
    return pen


def generate_matrix(text: str) -> list:
    ver, bits = _encode_data(text)
    return _build_matrix(ver, bits)


def to_terminal(text: str, border: int = 2) -> str:
    mat = generate_matrix(text)
    n = len(mat)
    full = [[0] * (n + 2 * border) for _ in range(n + 2 * border)]
    for r in range(n):
        for c in range(n):
            full[r + border][c + border] = mat[r][c]

    lines = []
    h = len(full)
    for r in range(0, h, 2):
        row_chars = []
        for c in range(h):
            top = full[r][c]
            bot = full[r + 1][c] if r + 1 < h else 0
            if top and bot:
                row_chars.append("█")
            elif top and not bot:
                row_chars.append("▀")
            elif not top and bot:
                row_chars.append("▄")
            else:
                row_chars.append(" ")
        lines.append("".join(row_chars))
    return "\n".join(lines)


def to_svg(text: str, box_size: int = 6, border: int = 4) -> str:
    mat = generate_matrix(text)
    n = len(mat)
    dim = (n + 2 * border) * box_size
    rects = []
    for r in range(n):
        for c in range(n):
            if mat[r][c]:
                x = (c + border) * box_size
                y = (r + border) * box_size
                rects.append(f'<rect x="{x}" y="{y}" width="{box_size}" height="{box_size}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="#ffffff"/>'
        f'<g fill="#000000">{"".join(rects)}</g></svg>'
    )
