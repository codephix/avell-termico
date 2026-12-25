#!/usr/bin/python3
from pathlib import Path
from collections import deque
import os, ctypes as C, json, time, sys
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gio, GLib, Gdk

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sensores import Sensors
from painel import Chart, TYPES, degrees, val, W, H

BASE = Path(__file__).resolve().parent
PREF = Path(GLib.get_user_config_dir()) / "avell-termico" / "preferencias.json"
APP = "br.local.Avell.Termico"
lib = C.CDLL("libayatana-appindicator3.so.1")


def fn(symbol, out, *args):
    method = getattr(lib, "app_indicator_" + symbol)
    method.restype = out
    method.argtypes = args
    return method


Ptr, Str = C.c_void_p, C.c_char_p
make = fn("new", Ptr, Str, Str, C.c_int)
title = fn("set_title", None, Ptr, Str)
label = fn("set_label", None, Ptr, Str, Str)
icon = fn("set_icon_full", None, Ptr, Str, Str)
menu = fn("set_menu", None, Ptr, Ptr)
secondary = fn("set_secondary_activate_target", None, Ptr, Ptr)
status = fn("set_status", None, Ptr, C.c_int)
ptr = C.pythonapi.PyCapsule_GetPointer
ptr.argtypes = [C.py_object, Str]
ptr.restype = Ptr


def handle(obj):
    return ptr(obj.__gpointer__, None)


def set_text(item, text):
    if item.get_label() != text:
        item.set_label(text)


def svg(name):
    return os.fsencode(BASE / (name + ".svg"))


class Monitor(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP, flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.win = None
        self.timer = None
        self.high = None
        self.last_alert = -1000
        self.lasticon = self.lastlabel = None
        self.interval = 2
        self.alert = False
        self.span = 60
        self.selected = "cpu"
        try:
            data = json.loads(PREF.read_text())
            if data.get("interval") in [1, 2, 5]:
                self.interval = data["interval"]
            if data.get("span") in [60, 300, 900]:
                self.span = data["span"]
            if data.get("key") in TYPES:
                self.selected = data["key"]
            self.alert = data.get("alert") is True
        except (OSError, ValueError, AttributeError, TypeError):
            pass

    def save(self):
        PREF.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        data = {
            "alert": self.alert,
            "interval": self.interval,
            "span": self.span,
            "key": self.selected,
        }
        tmp = PREF.with_suffix(".tmp")
        tmp.write_text(json.dumps(data))
        tmp.replace(PREF)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        self.css = Gtk.CssProvider()
        self.css.load_from_data(
            b"#thermal-header {background:#171e28; color:#f1f5fc; border:0; box-shadow:none; min-height:40px;} #thermal-header button {color:white;}"
        )
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), self.css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.sensor = Sensors()
        self.history = deque(maxlen=910)
        self.menu = Gtk.Menu()
        main = self.item("Abrir monitor de temperatura…", lambda *_: self.activate())
        self.div()
        self.item("Sensores")
        self.items = {}
        for key in TYPES:
            self.items[key] = self.item("", lambda _, key=key: self.open_sensor(key))
        self.div()
        self.usage = self.item("")
        self.throttle = self.item("")
        self.div()
        self.speed = self.item("Intervalo de leitura")
        self.speed.set_sensitive(True)
        sub = Gtk.Menu()
        self.speed.set_submenu(sub)
        self.options = {}
        for n in [1, 2, 5]:
            item = Gtk.MenuItem(label="")
            item.connect("activate", lambda _, n=n: self.set_rate(n))
            self.options[n] = item
            sub.append(item)
        self.alert_item = Gtk.CheckMenuItem(
            label="Avisar se a CPU ficar a 95 °C por 10 s"
        )
        self.alert_item.set_active(self.alert)
        self.alert_item.connect("toggled", self.toggle_alert)
        self.menu.append(self.alert_item)
        self.menu.show_all()
        self.tray = make(b"avell_termico", svg("cool"), 0)
        title(self.tray, "Temperatura da CPU".encode())
        menu(self.tray, handle(self.menu))
        secondary(self.tray, handle(main))
        self.set_rate(self.interval, False)
        status(self.tray, 1)

    def do_activate(self):
        self.open_sensor(self.selected if not self.win else self.win.chart.key)

    def item(self, txt, cb=None):
        item = Gtk.MenuItem(label=txt, use_underline=False)
        if cb:
            item.connect("activate", cb)
        else:
            item.set_sensitive(False)
        self.menu.append(item)
        return item

    def div(self):
        self.menu.append(Gtk.SeparatorMenuItem())

    def set_rate(self, n, save=True):
        if self.timer:
            GLib.source_remove(self.timer)
        self.interval = n
        if save:
            self.save()
        for delay, item in self.options.items():
            set_text(
                item,
                ("✓  " if delay == n else "      ")
                + str(delay)
                + (" segundo" if delay == 1 else " segundos"),
            )
        set_text(self.speed, "Atualizar a cada " + str(n) + " s")
        self.tick()
        self.timer = GLib.timeout_add(1000 * n, self.tick)

    def toggle_alert(self, check):
        self.alert = check.get_active()
        self.high = None
        self.save()

    def check_alert(self, temperature):
        now = time.monotonic()
        if not self.alert or temperature is None or temperature < 95:
            self.high = None
        elif self.high is None:
            self.high = now
        elif now - self.high >= 10 and now - self.last_alert >= 300:
            self.last_alert = now
            note = Gio.Notification.new("Temperatura elevada na CPU")
            note.set_body(
                f"{degrees(temperature)} agora. A leitura ficou em 95 °C ou mais por pelo menos 10 segundos."
            )
            note.set_icon(
                Gio.FileIcon.new(Gio.File.new_for_path(str(BASE / "hot.svg")))
            )
            self.send_notification("cpu", note)

    def tick(self):
        sample = self.sensor.sample()
        if self.history and (
            sample["time"] - self.history[-1]["time"] > 7
            or sample["time"] < self.history[-1]["time"]
        ):
            self.high = None
            if sample["time"] < self.history[-1]["time"]:
                self.history.clear()
        self.history.append(sample)
        while len(self.history) > 1 and sample["time"] - self.history[0]["time"] > 900:
            self.history.popleft()
        cpu = sample["cpu"]
        c = "cool" if cpu is None or cpu < 80 else "warm" if cpu < 95 else "hot"
        if self.lasticon != c:
            icon(self.tray, svg(c), "Temperatura da CPU".encode())
            self.lasticon = c
        value = degrees(cpu)
        if self.lastlabel != value:
            label(self.tray, value.encode(), "99°C".encode())
            self.lastlabel = value
        for key, item in self.items.items():
            txt = (
                degrees(sample[key])
                if key != "gpu" or sample["gpu"] != None
                else sample["state"]
            )
            set_text(item, TYPES[key][0] + "   ·   " + txt)
        u = sample["usage"]
        set_text(
            self.usage,
            "CPU  "
            + (val(round(u)) + "%" if u != None else "—")
            + "     RAM  "
            + val(sample["ram"])
            + " GiB",
        )
        set_text(
            self.throttle,
            (
                "Limitação térmica no último intervalo"
                if sample["lim"]
                else (
                    "Sem limitação térmica agora"
                    if sample["lim"] != None
                    else "Contador térmico indisponível"
                )
            ),
        )
        self.check_alert(cpu)
        if self.win and self.win.get_visible():
            self.win.chart.queue_draw()
        return True

    def open_sensor(self, key):
        if not self.win:
            self.win = Dashboard(self)
        self.win.chart.key = key
        self.win.show_all()
        self.win.chart.grab_focus()
        self.win.chart.queue_draw()
        self.win.present()

    def closed(self, win):
        self.span = win.chart.span
        self.selected = win.chart.key
        self.win = None
        self.save()


class Dashboard(Gtk.ApplicationWindow):
    def __init__(self, owner):
        super().__init__(application=owner, title="Monitor térmico")
        self.set_icon_from_file(str(BASE / "warm.svg"))
        self.set_resizable(False)
        self.set_position(Gtk.WindowPosition.CENTER)
        hb = Gtk.HeaderBar(title="Temperaturas", show_close_button=True)
        hb.set_name("thermal-header")
        self.set_titlebar(hb)
        logo = Gtk.Image.new_from_file(str(BASE / "warm.svg"))
        hb.pack_start(logo)
        self.chart = Chart(owner)
        self.chart.span = owner.span
        screen = (
            Gdk.Display.get_default().get_primary_monitor()
            or Gdk.Display.get_default().get_monitor(0)
        )
        room = screen.get_workarea().height - 100
        if room < H:
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.set_size_request(W + 12, max(300, room))
            scroll.add(self.chart)
            self.add(scroll)
        else:
            self.add(self.chart)
        self.connect(
            "key-press-event",
            lambda _, e: self.close() if e.keyval == Gdk.KEY_Escape else False,
        )
        self.connect("destroy", lambda win: owner.closed(win))


if __name__ == "__main__":
    GLib.set_application_name("Monitor térmico")
    sys.exit(Monitor().run(sys.argv))
