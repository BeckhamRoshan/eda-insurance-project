import argparse
import threading
import time
from datetime import date

from . import pipeline


def loop(interval: int, stop: threading.Event = None):
    last_daily = None
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            pipeline.scan("FILE_ARRIVAL")
            if last_daily != date.today():
                last_daily = date.today()
        except Exception as exc:
            print("scan failed:", exc, flush=True)
        stop.wait(interval)


def start_background(interval=60) -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=loop, args=(interval, stop), daemon=True, name="lake-watcher").start()
    return stop


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=60)
    loop(ap.parse_args().interval)
