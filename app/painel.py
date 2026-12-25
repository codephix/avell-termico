import gi

gi.require_version("Gtk", "3.0")
gi.require_foreign("cairo")
gi.require_version("PangoCairo", "1.0")
from datetime import datetime
from math import pi
import cairo
from gi.repository import Gtk, Gdk, Pango, PangoCairo

BG = "#10151D"
SURFACE = "#19212C"
LINE = "#303B49"
FG = "#F3F7FC"
MUTED = "#ABBACA"
DIM = "#91A3B8"
MINT = "#58DEB5"
AMBER = "#FFB75D"
RED = "#FF786D"
TYPES = {
    "cpu": ("Processador", "#FFAB65"),
    "gpu": ("GPU NVIDIA", "#80DBAD"),
    "ssd": ("SSD NVMe", "#71C6FF"),
    "wifi": ("Wi-Fi", "#BBA0FF"),
}
SPAN = (60, 300, 900)


def rgb(c, a=1):
    return (*[int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)], a)


def degrees(x, short=False):
    return (f"{x:.0f}°" + ("" if short else "C")) if x is not None else "—"


def val(x):
    return str(x).replace(".", ",") if x is not None else "—"


def clock(t, seconds=False):
    return datetime.fromtimestamp(t).strftime("%H:%M:%S" if seconds else "%H:%M")


def heat(v):
    return DIM if v is None else RED if v >= 95 else AMBER if v >= 80 else MINT


def box(c, x, y, w, h, r, col, alpha=1):
    r = min(r, h / 2, w / 2)
    c.new_sub_path()
    for xx, yy, q in [
        (x + w - r, y + r, -1),
        (x + w - r, y + h - r, 0),
        (x + r, y + h - r, 1),
        (x + r, y + r, 2),
    ]:
        c.arc(xx, yy, r, pi * q / 2, pi * (q + 1) / 2)
    c.close_path()
    c.set_source_rgba(*rgb(col, alpha))
    c.fill()


def text(c, x, y, s, size=13, col=FG, bold=False, align=0):
    layout = PangoCairo.create_layout(c)
    font = Pango.FontDescription()
    font.set_family("Ubuntu Sans")
    font.set_absolute_size(size * Pango.SCALE)
    font.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
    layout.set_font_description(font)
    layout.set_text(str(s), -1)
    w, h = layout.get_pixel_size()
    c.move_to(round(x - w * align), round(y - h / 2))
    c.set_source_rgba(*rgb(col))
    PangoCairo.show_layout(c, layout)


def line(c, x, y, u, v, color=LINE, thick=1, alpha=1):
    c.set_source_rgba(*rgb(color, alpha))
    c.set_line_width(thick)
    c.move_to(x, y)
    c.line_to(u, v)
    c.stroke()


def dot(c, x, y, r, col, alpha=1):
    c.arc(x, y, r, 0, 2 * pi)
    c.set_source_rgba(*rgb(col, alpha))
    c.fill()


def series(c, samples, key, x, y, w, h, start, end, lo, hi, large=False):
    color = TYPES[key][1]
    segments = []
    last = None
    for s in samples:
        t = s["time"]
        if t < start:
            continue
        n = s.get(key)
        if n is None:
            last = None
            continue
        if last is None or t - last > 6:
            segments.append([])
        segments[-1].append(
            (
                x + w * (t - start) / (end - start),
                y + h * (1 - min(1, max(0, (n - lo) / (hi - lo)))),
            )
        )
        last = t
    if not segments:
        return
    c.save()
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for points in segments:
        if len(points) == 1:
            dot(c, *points[0], 2, color)
            continue
        c.move_to(*points[0])
        for point in points[1:]:
            c.line_to(*point)
        path = c.copy_path()
        c.line_to(points[-1][0], y + h)
        c.line_to(points[0][0], y + h)
        c.close_path()
        g = cairo.LinearGradient(0, y, 0, y + h)
        g.add_color_stop_rgba(0, *rgb(color, 0.32 if large else 0.17))
        g.add_color_stop_rgba(1, *rgb(color, 0.01))
        c.set_source(g)
        c.fill()
        c.append_path(path)
        c.set_line_width(2.2 if large else 1.55)
        c.set_source_rgba(*rgb(color))
        c.stroke()
    if last is not None and large:
        p = segments[-1][-1]
        dot(c, *p, 8, color, 0.2)
        dot(c, *p, 4, color)
    c.restore()


W, H = 532, 642


def render(c, history, key, span, model, cores, hover=None):
    c.set_source_rgba(*rgb(BG))
    c.paint()
    if not history:
        return
    current = history[-1]
    end = current["time"]
    start = end - span
    samples = [s for s in history if s["time"] >= start]
    vals = [s[key] for s in samples if s.get(key) != None]
    title, color = TYPES[key]
    text(c, 24, 26, title, 16, FG, True)
    if key == "cpu":
        text(c, 140, 26, model, 13, MUTED)
    box(c, 326, 11, 182, 31, 9, SURFACE)
    for i, num in enumerate(SPAN):
        x = 328 + i * 60
        if span == num:
            box(c, x, 13, 58, 27, 7, "#364558")
        text(
            c,
            x + 29,
            26,
            str(num // 60) + " min",
            13,
            FG if span == num else MUTED,
            span == num,
            0.5,
        )
    now = current.get(key)
    if now is None:
        text(
            c,
            23,
            74,
            current["state"] if key == "gpu" else "Sem dados",
            26,
            MUTED,
            True,
        )
    else:
        text(c, 22, 74, degrees(now), 44, color, True)
    for i, (label, v) in enumerate(
        [
            ("Mínima", min(vals) if vals else None),
            ("Média", sum(vals) / len(vals) if vals else None),
            ("Máxima", max(vals) if vals else None),
        ]
    ):
        x = 265 + i * 99
        text(c, x, 62, label, 12, MUTED, False, 0.5)
        text(c, x, 84, degrees(v), 18, FG, True, 0.5)
    x, y, w, h = 26, 118, 443, 119
    # Escalas estáveis para que uma temperatura constante continue legível.
    lo, hi = {"cpu": (20, 100), "gpu": (20, 100), "ssd": (15, 95), "wifi": (20, 100)}[
        key
    ]
    if vals:
        lo = min(lo, int(min(vals) // 10) * 10)
        hi = max(hi, int(max(vals) // 10 + 1) * 10 if max(vals) > hi else hi)
    for i in range(5):
        yy = y + h * i / 4
        line(c, x, yy, w + x, yy, LINE, 1)
        text(c, 508, yy, f"{hi-(hi-lo)*i/4:.0f}°", 11.5, DIM, False, 1)
    series(c, samples, key, x, y, w, h, start, end, lo, hi, True)
    if not vals:
        box(c, 98, 158, 302, 38, 10, SURFACE)
        text(
            c,
            249,
            177,
            (
                "NVIDIA em repouso"
                if current["state"] == "Repouso" and key == "gpu"
                else "Aguardando leitura"
            ),
            14,
            MUTED,
            False,
            0.5,
        )
    for i in range(4):
        t = start + i * span / 3
        text(
            c,
            x + w * i / 3,
            254,
            clock(t, span == 60) if i < 3 else "Agora",
            11.5,
            DIM,
            False,
            0 if not i else 1 if i == 3 else 0.5,
        )
    if hover is not None and samples:
        wanted = start + (hover - x) / w * span
        s = min(samples, key=lambda a: abs(wanted - a["time"]))
        if abs(s["time"] - wanted) <= max(3, span / 100):
            xx = x + (s["time"] - start) / span * w
            line(c, xx, y, xx, y + h, MUTED, 1)
            tx = max(26, min(340, xx - 65))
            box(c, tx, y + 3, 130, 27, 7, "#38475A")
            text(
                c,
                tx + 65,
                y + 16,
                clock(s["time"], True) + "   " + degrees(s[key]),
                13,
                FG,
                True,
                0.5,
            )
    for i, (k, (name, tint)) in enumerate(TYPES.items()):
        yy = 279 + i * 40
        selected = k == key
        if selected:
            box(c, 16, yy - 1, 500, 39, 9, tint, 0.112)
            box(c, 16, yy + 8, 3, 21, 1.5, tint)
        dot(c, 36, yy + 18, 4, tint)
        text(c, 50, yy + 18, name, 14, FG, selected)
        v = current.get(k)
        mini = [a[k] for a in samples if a[k] != None]
        if mini:
            mid = (max(mini) + min(mini)) / 2
            dr = max(6, (max(mini) - min(mini)) / 2 + 2)
            series(c, samples, k, 189, yy + 5, 184, 25, start, end, mid - dr, mid + dr)
        elif k == "gpu":
            line(c, 189, yy + 18, 373, yy + 18, LINE)
        label = degrees(v) if v != None else current["state"] if k == "gpu" else "—"
        text(c, 500, yy + 18, label, 15, tint if v != None else MUTED, True, 1)
    line(c, 24, 447, 508, 447)
    text(c, 24, 470, "Núcleos da CPU", 15, FG, True)
    lim = current.get("lim")
    if lim is not None:
        text(
            c,
            508,
            470,
            "Limitação térmica detectada" if lim else "Sem limitação térmica agora",
            12,
            RED if lim else MUTED,
            False,
            1,
        )
    count = len(current["cores"])
    for i, t in enumerate(current["cores"]):
        step = 488 / max(count, 1)
        xx = 24 + i * step
        box(c, xx, 490, step - 4, 48, 7, heat(t), 0.10)
        text(
            c,
            xx + (step - 4) / 2,
            503,
            "C" + str(cores[i] if i < len(cores) else i),
            11,
            MUTED,
            False,
            0.5,
        )
        text(c, xx + (step - 4) / 2, 524, degrees(t, True), 14, heat(t), True, 0.5)
    ram = current["ram"] / current["total"]
    cpu = current["usage"] or 0
    for i, (lab, v, part, col) in enumerate(
        [
            (
                "Uso da CPU",
                str(round(cpu)) + "%" if current["usage"] != None else "—",
                cpu / 100,
                "#FFAB65",
            ),
            (
                "Memória",
                val(current["ram"]) + " / " + val(current["total"]) + " GiB",
                ram,
                "#77C2FF",
            ),
        ]
    ):
        xx = 24 + 254 * i
        text(c, xx, 567, lab, 13, MUTED)
        text(c, xx + 230, 567, v, 13, FG, True, 1)
        box(c, xx, 583, 230, 5, 2.5, LINE)
        if part > 0:
            box(c, xx, 583, 230 * part, 5, 2.5, col)
    line(c, 24, 605, 508, 605)
    dot(c, 29, 624, 3.4, MINT)
    text(c, 40, 624, "Ao vivo   ·   " + clock(end, True), 12, MUTED)
    text(c, 508, 624, "Selecione um sensor para ampliar", 12, DIM, False, 1)


class Chart(Gtk.DrawingArea):
    def __init__(self, monitor):
        super().__init__()
        self.owner = monitor
        self.key = "cpu"
        self.span = 300
        self.hover = None
        self.set_size_request(W, H)
        self.set_can_focus(True)
        self.get_accessible().set_name(
            "Histórico térmico. Use as setas para trocar de sensor e as teclas 1, 2 e 3 para mudar a duração."
        )
        self.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.connect("draw", self.draw_it)
        self.connect("motion-notify-event", self.move)
        self.connect("leave-notify-event", self.leave)
        self.connect("button-press-event", self.press)
        self.connect("key-press-event", self.keys)

    def draw_it(self, _, c):
        render(
            c,
            self.owner.history,
            self.key,
            self.span,
            self.owner.sensor.model,
            [i for i, p in self.owner.sensor.cores],
            self.hover,
        )
        return True

    def keys(self, _, e):
        if e.keyval in (Gdk.KEY_Up, Gdk.KEY_Down):
            keys = list(TYPES)
            self.key = keys[
                (keys.index(self.key) + (1 if e.keyval == Gdk.KEY_Down else -1))
                % len(keys)
            ]
        elif Gdk.KEY_1 <= e.keyval <= Gdk.KEY_3:
            self.span = SPAN[e.keyval - Gdk.KEY_1]
        else:
            return False
        self.queue_draw()
        return True

    def leave(self, *_):
        self.hover = None
        self.queue_draw()

    def move(self, _, e):
        self.hover = e.x if 26 <= e.x <= 469 and 118 <= e.y <= 237 else None
        hand = (16 <= e.x <= 516 and 278 <= e.y < 438) or (
            328 <= e.x < 508 and 11 <= e.y < 42
        )
        self.get_window().set_cursor(
            Gdk.Cursor.new_from_name(
                self.get_display(),
                "pointer" if hand else "crosshair" if self.hover else "default",
            )
        )
        self.queue_draw()

    def press(self, _, e):
        if e.button != 1:
            return False
        self.grab_focus()
        if 16 <= e.x <= 516 and 278 <= e.y < 438:
            self.key = list(TYPES)[int((e.y - 278) // 40)]
        if 328 <= e.x < 508 and 11 <= e.y < 42:
            self.span = SPAN[int((e.x - 328) // 60)]
        self.queue_draw()
        return True
