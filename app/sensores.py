"""Leituras locais, sem privilégios e sem alterar ventoinhas nem energia."""

from pathlib import Path
from time import time, monotonic
from concurrent.futures import ThreadPoolExecutor
import subprocess


def read(file):
    try:
        with open(file) as f:
            return f.read().strip()
    except (OSError, TypeError):
        return ""


def num(file):
    try:
        return int(read(file))
    except ValueError:
        return None


def temp(file):
    val = num(file)
    if val is not None and -20000 < val < 150000:
        return round(val / 1000, 1)


def intel():
    for line in read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            model = line.split(":")[-1].strip()
            return "Intel Core " + model.split()[-1] if "Intel" in model else model[:32]
    return "Processador"


def nvidia_device():
    # O barramento PCI pode variar entre notebooks.
    for device in sorted(Path("/sys/bus/pci/devices").glob("*")):
        if read(device / "vendor") == "0x10de" and read(device / "class").startswith(
            "0x03"
        ):
            return device
    return None


PCI = nvidia_device()
GPU = PCI / "power/runtime_status" if PCI else None
THROTTLE = Path(
    "/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_total_time_ms"
)


def gpu_temperature():
    if PCI is None or read(GPU) != "active":
        return None
    try:
        p = subprocess.run(
            [
                "/usr/bin/nvidia-smi",
                "-i",
                "0000" + PCI.name,
                "--query-gpu=temperature.gpu,utilization.gpu,utilization.encoder,utilization.decoder",
                "--format=csv,noheader,nounits",
            ],
            timeout=4,
            capture_output=True,
            text=True,
            check=True,
        )
        fields = [f.strip() for f in p.stdout.strip().split(",")]
        return round(float(fields[0]), 1), any(
            float(v) > 0 for v in fields[1:] if v.replace(".", "", 1).isdigit()
        )
    except (ValueError, subprocess.SubprocessError, OSError):
        return None


class Sensors:
    def __init__(self):
        self.model = intel()
        self.discover()
        self.before = None
        self.prevth = num(THROTTLE)
        self.started = None
        self.next_gpu = 0
        self.last_gpu = None
        self.future = None
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.count = 0

    def discover(self):
        self.paths = {}
        self.cores = []
        self.crit = {}
        for hw in Path("/sys/class/hwmon").glob("hwmon*"):
            name = read(hw / "name")
            for path in hw.glob("temp*_input"):
                prefix = path.name.split("_")[0]
                label = read(hw / (prefix + "_label"))
                key = None
                if name == "coretemp":
                    if label.startswith("Package"):
                        key = "cpu"
                    elif label.startswith("Core ") and label[5:].strip().isdigit():
                        self.cores.append((int(label.split()[1]), path))
                elif name == "nvme" and label == "Composite":
                    key = "ssd"
                elif name.startswith("iwlwifi"):
                    key = "wifi"
                if key:
                    self.paths[key] = path
                    self.crit[key] = temp(hw / (prefix + "_crit"))
        self.cores.sort()
        if not self.paths.get("cpu"):
            for d in Path("/sys/class/thermal").glob("thermal_zone*"):
                if read(d / "type") == "x86_pkg_temp":
                    self.paths["cpu"] = d / "temp"

    def gpu(self):
        # Sem sondagem periódica da RTX em repouso. Janela de descanso entre lotes.
        state = read(GPU)
        now = monotonic()
        if self.future and self.future.done():
            value = self.future.result()
            self.future = None
            if value and state == "active":
                self.last_gpu, busy = value
                # A consulta usa o driver. Se a GPU estiver ociosa, dê tempo para ela suspender.
                self.next_gpu = now + (2 if busy else 43)
            else:
                self.last_gpu = None
                self.next_gpu = now + 43
        if state != "active":
            self.last_gpu = None
            self.started = None
            self.next_gpu = 0
            return (
                None,
                "Repouso" if state in ("suspended", "suspending") else "Indisponível",
            )
        if self.started is None:
            self.started = now
        if now - self.started >= 3 and now >= self.next_gpu and not self.future:
            self.future = self.pool.submit(gpu_temperature)
            self.next_gpu = now + 45
        return self.last_gpu, "Ativa"

    def sample(self):
        if self.count % 60 == 59:
            self.discover()
        self.count += 1
        s = {"time": time()}
        for k in ["cpu", "ssd", "wifi"]:
            s[k] = temp(self.paths.get(k))
        s["cores"] = [temp(path) for n, path in self.cores]
        s["gpu"], s["state"] = self.gpu()
        fields = list(map(int, read("/proc/stat").splitlines()[0].split()[1:9]))
        alltime, idle = sum(fields), sum(fields[3:5])
        s["usage"] = None
        if self.before and alltime > self.before[0]:
            s["usage"] = max(
                0,
                min(
                    100,
                    round(
                        100
                        - 100 * (idle - self.before[1]) / (alltime - self.before[0]),
                        1,
                    ),
                ),
            )
        self.before = alltime, idle
        mem = {
            l.split(":")[0]: int(l.split()[1])
            for l in read("/proc/meminfo").splitlines()
            if l.startswith(("MemTotal:", "MemAvailable:"))
        }
        s["ram"] = round((mem["MemTotal"] - mem["MemAvailable"]) / 1048576, 1)
        s["total"] = round(mem["MemTotal"] / 1048576, 1)
        t = num(THROTTLE)
        s["lim"] = (
            max(0, t - self.prevth)
            if t is not None and self.prevth is not None
            else None
        )
        self.prevth = t
        return s
