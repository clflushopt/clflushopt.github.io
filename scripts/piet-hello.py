"""Generate a Piet "Hello, World!" strip and verify it with an independent interpreter.

Layout: program on row 0 (execution starts at the top-left codel), each block
1 codel tall; row 1 is black except a terminator block that traps the pointer.
Writes templates/partials/piet.html (an inline SVG, one rect per run of
color) on success. Run from the repo root: python3 scripts/piet-hello.py
"""
import itertools, json, sys

# 18 Piet colors: HUES x LIGHTNESS (light, normal, dark)
HEX = [
    ["#FFC0C0", "#FF0000", "#C00000"],  # red
    ["#FFFFC0", "#FFFF00", "#C0C000"],  # yellow
    ["#C0FFC0", "#00FF00", "#00C000"],  # green
    ["#C0FFFF", "#00FFFF", "#00C0C0"],  # cyan
    ["#C0C0FF", "#0000FF", "#0000C0"],  # blue
    ["#FFC0FF", "#FF00FF", "#C000C0"],  # magenta
]
BLACK, WHITE = "#000000", "#FFFFFF"
OPS = {  # (hue change, lightness change)
    "push": (0, 1), "pop": (0, 2), "add": (1, 0), "sub": (1, 1), "mul": (1, 2),
    "div": (2, 0), "mod": (2, 1), "not": (2, 2), "gt": (3, 0), "ptr": (3, 1),
    "sw": (3, 2), "dup": (4, 0), "roll": (4, 1), "innum": (4, 2), "inch": (5, 0),
    "outnum": (5, 1), "outch": (5, 2),
}

TEXT = "Hello, World!"


def cheapest_push(n):
    """Sequence of (op, size) producing n on the stack, minimising codels.
    Options: push n directly (n codels), or a*b(+c) with small parts."""
    best = [("push", n)]
    cost = lambda seq: sum(s for _, s in seq)
    for a in range(2, 13):
        for b in range(a, 13):
            p = a * b
            for c in range(0, 12):
                for sign in (1, -1):
                    if p + sign * c != n:
                        continue
                    seq = [("push", a), ("push", b), ("mul", 1)]
                    if c:
                        seq += [("push", c), ("add" if sign > 0 else "sub", 1)]
                    if cost(seq) < cost(best):
                        best = seq
    return best


def program():
    ops = []
    cur = None
    for ch in TEXT:
        v = ord(ch)
        if cur is None:
            ops += cheapest_push(v)
        else:
            d = v - cur
            if d == 0:
                pass
            else:
                ops += cheapest_push(abs(d)) + [("add" if d > 0 else "sub", 1)]
        ops += [("dup", 1), ("outch", 1)]
        cur = v
    return ops


def build():
    ops = program()
    # Assign colors: block i has size of the push it feeds (or 1); the op
    # executed when leaving block i is ops[i][0].
    # A push of n is executed on *leaving* a block of size n, so the block
    # preceding the push carries the size.
    sizes = []
    for i, (op, s) in enumerate(ops):
        sizes.append(s if op == "push" else 1)
    blocks = []  # (color index (hue, light), size)
    h, l = 0, 0
    for i, (op, _) in enumerate(ops):
        blocks.append(((h, l), sizes[i]))
        dh, dl = OPS[op]
        h, l = (h + dh) % 6, (l + dl) % 3
    # Final block C (the one entered after the last op) then terminator E.
    blocks.append(((h, l), 1))
    dh, dl = OPS["pop"]
    eh, el = (h + dh) % 6, (l + dl) % 3
    width_prog = sum(s for _, s in blocks)
    x = width_prog - 1  # column of C
    W = x + 3
    grid = [[BLACK] * W for _ in range(2)]
    col = 0
    for (bh, bl), s in blocks:
        for k in range(s):
            grid[0][col + k] = HEX[bh][bl]
        col += s
    e = HEX[eh][el]
    for (cx, cy) in [(x + 1, 0), (x + 1, 1), (x, 1), (x + 2, 1)]:
        grid[cy][cx] = e
    grid[0][x + 2] = BLACK
    return grid


# ---------------------------------------------------------------- interpreter
def color_info(c):
    for hi, row in enumerate(HEX):
        if c in row:
            return hi, row.index(c)
    return None


def run(grid, max_steps=100000):
    H, W = len(grid), len(grid[0])
    inside = lambda x, y: 0 <= x < W and 0 <= y < H
    def block(x, y):
        c = grid[y][x]; seen = {(x, y)}; st = [(x, y)]
        while st:
            a, b = st.pop()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (a + dx, b + dy)
                if inside(*n) and n not in seen and grid[n[1]][n[0]] == c:
                    seen.add(n); st.append(n)
        return seen
    DPS = [(1, 0), (0, 1), (-1, 0), (0, -1)]  # right, down, left, up (clockwise)
    dp, cc = 0, 0  # cc 0 = left, 1 = right
    pos = (0, 0)
    stack, out = [], []
    for _ in range(max_steps):
        blk = block(*pos)
        moved = False
        for attempt in range(8):
            dx, dy = DPS[dp]
            # furthest edge in dp direction
            key = lambda p: p[0] * dx + p[1] * dy
            m = max(key(p) for p in blk)
            edge = [p for p in blk if key(p) == m]
            # cc left = dp rotated counterclockwise, right = clockwise
            cdx, cdy = DPS[(dp + (3 if cc == 0 else 1)) % 4]
            k2 = lambda p: p[0] * cdx + p[1] * cdy
            mm = max(k2(p) for p in edge)
            ex, ey = [p for p in edge if k2(p) == mm][0]
            nx, ny = ex + dx, ey + dy
            if inside(nx, ny) and grid[ny][nx] != BLACK:
                assert grid[ny][nx] != WHITE, "white not used"
                a, b = color_info(grid[pos[1]][pos[0]]), color_info(grid[ny][nx])
                dh, dl = (b[0] - a[0]) % 6, (b[1] - a[1]) % 3
                op = {v: k for k, v in OPS.items()}[(dh, dl)]
                n = len(blk)
                try:
                    if op == "push": stack.append(n)
                    elif op == "pop": stack.pop()
                    elif op in ("add", "sub", "mul"):
                        y_, x_ = stack.pop(), stack.pop()
                        stack.append({"add": x_ + y_, "sub": x_ - y_, "mul": x_ * y_}[op])
                    elif op == "dup": stack.append(stack[-1])
                    elif op == "outch": out.append(chr(stack.pop()))
                    else: raise RuntimeError("unexpected op " + op)
                except IndexError:
                    pass  # stack underflow: ignored per spec
                pos = (nx, ny); moved = True
                break
            if attempt % 2 == 0: cc ^= 1
            else: dp = (dp + 1) % 4
        if not moved:
            return "".join(out)
    raise RuntimeError("did not terminate")


def svg(grid, codel=3):
    H, W = len(grid), len(grid[0])
    rects = []
    for y, row in enumerate(grid):
        x = 0
        while x < W:
            c, x0 = row[x], x
            while x < W and row[x] == c:
                x += 1
            rects.append(f'<rect x="{x0}" y="{y}" width="{x - x0}" height="1" fill="{c}"/>')
    desc = f'A program in Piet, an esoteric language written in colored blocks, that prints "{TEXT}"'
    # The caption is a CSS-only tooltip (see .piet in sass/style.scss); the
    # SVG has no <title> so the browser's own tooltip doesn't show as well.
    return (
        f'<span class="piet" tabindex="0">'
        f'<svg viewBox="0 0 {W} {H}" width="{W * codel}" height="{H * codel}" '
        f'shape-rendering="crispEdges" role="img" aria-label="{desc.replace(chr(34), "&quot;")}">'
        + "".join(rects) + "</svg>"
        f'<span class="piet__tip" aria-hidden="true">{desc}</span></span>\n'
    )


if __name__ == "__main__":
    g = build()
    result = run(g)
    assert result == TEXT, result
    with open("templates/partials/piet.html", "w") as f:
        f.write("{#- Generated by scripts/piet-hello.py: a Piet program that prints\n"
                f"    \"{TEXT}\". Do not edit by hand. -#}}\n" + svg(g))
    print(f"output={result!r} size={len(g[0])}x{len(g)} -> templates/partials/piet.html")
