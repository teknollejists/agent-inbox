"""One local Desktop HUD sample. No daemon, project access or extra packages.

Capacities are MiB, temperatures Celsius. CPU ticks are [total, idle] so
the HUD can measure the interval between polls without a sleeping process.
"""
import ctypes as ct
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def output(*args, timeout=1.5):
    try:
        return subprocess.check_output(
            args, stderr=subprocess.DEVNULL, timeout=timeout, text=True,
            errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            env={**os.environ, "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError):
        return ""


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def number(value):
    return int(value) if value.isdecimal() else None


def nvidia_smi():
    rows = output("nvidia-smi", "--query-gpu=index,utilization.gpu,temperature.gpu,memory.used,memory.total",
                  "--format=csv,noheader,nounits")
    result = []
    for row in rows.splitlines():
        fields = [number(s.strip()) for s in row.split(",")]
        if len(fields) == 5 and fields[0] is not None:
            index, load, temp, used, total = fields
            result.append(dict(index=index, load=load, temp=temp, used=used, total=total, source="nvidia-smi"))
    return result


def nv_control():
    # Query the X server directly. Running nvidia-settings on an NVML mismatch
    # also probes NVML and logs kernel errors on every poll.
    if not os.environ.get("DISPLAY"):
        return []
    try:
        x = ct.CDLL("libX11.so.6")
        nv = ct.CDLL("libXNVCtrl.so.0")
        x.XOpenDisplay.restype = ct.c_void_p
        display = ct.c_void_p(x.XOpenDisplay(None))
    except (OSError, AttributeError):
        return []
    if not display:
        return []
    # NVIDIA NVCtrl.h: GPU target 1, utilization string 53, core temperature
    # 60, dedicated memory 393/394. Only query, never set attributes.
    def attribute(index, key):
        value = ct.c_int()
        if nv.XNVCTRLQueryTargetAttribute(display, 1, index, 0, key, ct.byref(value)):
            return value.value

    try:
        count = ct.c_int()
        if not nv.XNVCTRLQueryTargetCount(display, 1, ct.byref(count)):
            return []
        result = []
        for index in range(count.value):
            raw = ct.c_char_p()
            load = None
            if nv.XNVCTRLQueryTargetStringAttribute(display, 1, index, 0, 53, ct.byref(raw)):
                match = re.search(rb"graphics=(\d+)", raw.value or b"")
                x.XFree(raw)
                if match:
                    load = int(match[1])
            result.append(dict(index=index, load=load, temp=attribute(index, 60),
                               used=attribute(index, 394), total=attribute(index, 393), source="NV-CONTROL"))
        return result
    except AttributeError:
        return []
    finally:
        x.XCloseDisplay(display)


def linux_gpus():
    version = read(Path("/sys/module/nvidia/version"))
    # A package update can replace libnvidia-ml while the old module is live.
    libs = Path("/usr/lib").glob("*-linux-gnu/libnvidia-ml.so.1") if version else ()
    mismatch = any(p.resolve().name not in ("libnvidia-ml.so.1", "libnvidia-ml.so." + version) for p in libs)
    gpus = [] if mismatch else nvidia_smi()
    if version and not gpus:
        gpus = nv_control()
    if version and not gpus:
        for index, _ in enumerate(Path("/proc/driver/nvidia/gpus").glob("*")):
            gpus.append(dict(index=index, source="unavailable"))
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        if not re.fullmatch(r"card\d+", card.name):
            continue
        device = card / "device"
        load = number(read(device / "gpu_busy_percent"))
        if load is None or read(device / "vendor") == "0x10de":
            continue
        gpu = dict(index=len(gpus), load=load, source="DRM")
        for key in ("used", "total"):
            value = number(read(device / ("mem_info_vram_" + key)))
            if value is not None:
                gpu[key] = value / 1048576
        for sensor in device.glob("hwmon/hwmon*/temp1_input"):
            gpu["temp"] = temperature(sensor)
        gpus.append(gpu)
    return gpus


def temperature(path):
    value = number(read(path))
    if value and value < 150000:
        return round(value / 1000)


def linux_sample(proc=Path("/proc"), hwmon=Path("/sys/class/hwmon")):
    data = {}
    cpu = read(proc / "stat").partition("\n")[0].split()
    if len(cpu) >= 6 and cpu[0] == "cpu":
        ticks = list(map(int, cpu[1:9]))  # guest times are already in user/nice
        data["ticks"] = [sum(ticks), ticks[3] + ticks[4]]
    mem = {k: int(v) / 1024 for k, v in re.findall(r"^(\w+):\s+(\d+)", read(proc / "meminfo"), re.M)}
    for name, total, free in [("ram", "MemTotal", "MemAvailable"), ("swap", "SwapTotal", "SwapFree")]:
        if total in mem and free in mem:
            data[name] = dict(used=mem[total] - mem[free], total=mem[total])
    packages, dimms = [], []
    for chip in sorted(hwmon.glob("hwmon*")):
        driver = read(chip / "name")
        if driver in ("coretemp", "k10temp", "zenpower", "cpu_thermal"):
            packages.append(temperature(chip / "temp1_input"))
        elif driver in ("jc42", "spd5118"):
            dimms.append(temperature(chip / "temp1_input"))
        elif driver == "dell_smm":
            for label in chip.glob("temp*_label"):
                if "DIMM" in read(label):
                    dimms.append(temperature(label.with_name(label.name.replace("_label", "_input"))))
    data["temps"] = [t for t in packages if t is not None]
    data["ramTemp"] = max((t for t in dimms if t is not None), default=None)
    data["gpus"] = linux_gpus()
    return data


def mac_sample():
    # Also recognizes Apple silicon when the interpreter runs under Rosetta.
    if output("/usr/sbin/sysctl", "-n", "hw.optional.arm64").strip() != "1":
        return {"unsupported": True}
    data = {}
    system = ct.CDLL(None)
    ticks, count = (ct.c_uint * 4)(), ct.c_uint(4)
    if system.host_statistics(system.mach_host_self(), 3, ticks, ct.byref(count)) == 0:
        data["ticks"] = [sum(ticks), ticks[2]]
    total = number(output("/usr/sbin/sysctl", "-n", "hw.memsize").strip())
    vm = output("/usr/bin/vm_stat")
    page = re.search(r"page size of (\d+) bytes", vm)
    pages = {k: int(v) for k, v in re.findall(r"Pages (\w+):\s+(\d+)", vm)}
    if total and page and "free" in pages and "inactive" in pages:
        available = sum(pages.get(k, 0) for k in ("free", "inactive", "speculative")) * int(page[1])
        data["ram"] = dict(used=(total - available) / 1048576, total=total / 1048576)
    swap = output("/usr/sbin/sysctl", "-n", "vm.swapusage")
    fields = {k: float(v) * {"K": 1/1024, "M": 1, "G": 1024}[unit]
              for k, v, unit in re.findall(r"(total|used) = ([\d.]+)([KMG])", swap)}
    if len(fields) == 2:
        data["swap"] = fields
    stats = output("/usr/sbin/ioreg", "-r", "-c", "AGXAccelerator", "-d", "2", "-l")
    busy = re.search(r'"Device Utilization %"\s*=\s*(\d+)', stats)
    data["gpus"] = [dict(index=0, load=int(busy[1]) if busy else None, source="unified")]
    return data


WINDOWS_STATS = r"""
$os = Get-CimInstance Win32_OperatingSystem
$pf = @(Get-CimInstance Win32_PageFileUsage -ErrorVariable pfError)
$cpu = Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'"
$sample = @{
  cpu = $cpu.PercentProcessorTime
}
if ($os) { $sample.ram = @{used=($os.TotalVisibleMemorySize-$os.FreePhysicalMemory)/1024; total=$os.TotalVisibleMemorySize/1024} }
if (!$pfError) {
  $sample.swap = @{used=[double]($pf | Measure-Object CurrentUsage -Sum).Sum; total=[double]($pf | Measure-Object AllocatedBaseSize -Sum).Sum}
}
if ($collectGpu) {
  $sample.engines = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine -ErrorVariable engineError |
    Where-Object UtilizationPercentage -gt 0 | Select-Object Name,UtilizationPercentage)
  $sample.engineAvailable = !$engineError
  $sample.adapters = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory |
    Select-Object Name,DedicatedUsage)
}
$sample | ConvertTo-Json -Depth 4 -Compress
"""


def windows_sample():
    gpus = nvidia_smi()
    cmd = "$collectGpu = " + ("$false" if gpus else "$true") + "\n" + WINDOWS_STATS
    raw = output("powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd, timeout=3)
    data = json.loads(raw or "{}")
    # WDDM reports per-process counters. Sum by engine, then use the
    # busiest engine per adapter instead of adding unrelated percentages.
    engines = {}
    for row in data.pop("engines", []):
        match = re.search(r"(luid_.*?_phys_\d+)_eng_(\d+)", row["Name"])
        if match:
            totals = engines.setdefault(match[1], {})
            totals[match[2]] = totals.get(match[2], 0) + row["UtilizationPercentage"]
    available = data.pop("engineAvailable", False)
    for adapter in data.pop("adapters", []):
        values = engines.get(adapter["Name"], {})
        used = adapter.get("DedicatedUsage")
        gpus.append(dict(index=len(gpus), load=min(100, max(values.values(), default=0)) if available else None,
                         used=used / 1048576 if used is not None else None, source="WDDM"))
    data["gpus"] = gpus
    return data


if __name__ == "__main__":
    sample = {"linux": linux_sample, "win32": windows_sample, "darwin": mac_sample}.get(sys.platform)
    print(json.dumps(sample() if sample else {"unsupported": True}))
