import os
import time
from collections import deque

import matplotlib.pyplot as plt
import psutil

try:
    import win32pdh
    WIN32_AVAILABLE = True
except ImportError:
    WIN32_AVAILABLE = False

speed_history = deque(maxlen=30)
avg_history = deque(maxlen=30)
peak_history = deque(maxlen=30)
time_history = deque(maxlen=30)

peak_speed_global = 0.0


def get_disk_stats(drive):
    usage = psutil.disk_usage(drive)
    free_gb = usage.free / (1024 ** 3)
    total_gb = usage.total / (1024 ** 3)
    return {
        "free_gb": round(free_gb, 2),
        "total_gb": round(total_gb, 2),
        "used_percent": usage.percent
    }


def get_write_speed_once(drive_letter):
    if not WIN32_AVAILABLE:
        return None, "win32pdh not installed"

    drive_clean = drive_letter.replace("\\", "").replace(":", "")

    query = win32pdh.OpenQuery()
    counter_path = f"\\LogicalDisk({drive_clean}:)\\Disk Write Bytes/sec"

    try:
        counter = win32pdh.AddCounter(query, counter_path)
        win32pdh.CollectQueryData(query)
        time.sleep(1)
        win32pdh.CollectQueryData(query)

        _, val = win32pdh.GetFormattedCounterValue(counter, win32pdh.PDH_FMT_DOUBLE)
        mb_s = val / (1024 * 1024)
        return round(mb_s, 2), None

    except Exception as e:
        return None, str(e)

    finally:
        win32pdh.CloseQuery(query)


def get_usb_health_snapshot(drive_letter="D:\\"):
    global peak_speed_global

    if not os.path.exists(drive_letter):
        return {
            "status": "USB not found",
            "drive": drive_letter
        }

    stats = get_disk_stats(drive_letter)
    speed, err = get_write_speed_once(drive_letter)

    if isinstance(speed, (int, float)):
        speed_history.append(speed)
        avg_speed = sum(speed_history) / len(speed_history)

        if speed > peak_speed_global:
            peak_speed_global = speed

        avg_history.append(round(avg_speed, 2))
        peak_history.append(round(peak_speed_global, 2))
        time_history.append(len(time_history) + 1)
    else:
        avg_speed = None

    result = {
        "status": "USB connected",
        "drive": drive_letter,
        "free_gb": stats["free_gb"],
        "total_gb": stats["total_gb"],
        "used_percent": stats["used_percent"],
        "write_speed_mb_s": speed if speed is not None else "Unavailable",
        "average_write_speed_mb_s": round(avg_speed, 2) if avg_speed is not None else "Unavailable",
        "peak_write_speed_mb_s": round(peak_speed_global, 2),
        "note": err if err else "OK"
    }

    if isinstance(speed, (int, float)):
        result["activity"] = "WRITING" if speed > 1 else "IDLE"
    else:
        result["activity"] = "UNKNOWN"

    return result


def format_usb_health(drive_letter="D:\\"):
    data = get_usb_health_snapshot(drive_letter)

    lines = []
    for k, v in data.items():
        lines.append(f"{k}: {v}")

    return "\n".join(lines)


def get_usb_health_plot(drive_letter="D:\\"):
    get_usb_health_snapshot(drive_letter)

    fig, ax = plt.subplots(figsize=(7, 4))

    if len(time_history) > 0:
        ax.plot(list(time_history), list(speed_history), label="Current Write Speed")
        ax.plot(list(time_history), list(avg_history), label="Average Write Speed")
        ax.plot(list(time_history), list(peak_history), label="Peak Write Speed")

    ax.set_title("USB Write Speed Monitor")
    ax.set_xlabel("Sample")
    ax.set_ylabel("MB/s")
    ax.legend()
    ax.grid(True)

    return fig


if __name__ == "__main__":
    print(format_usb_health("D:\\"))