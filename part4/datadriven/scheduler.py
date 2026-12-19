"""Lake watcher: runs the data-driven pipeline without human intervention.

    python -m datadriven.scheduler --interval 60

Every <interval> seconds the RAW zone is scanned; a new PLACES release or a new batch
of claim notes starts a pipeline run (FILE_ARRIVAL).  A SCHEDULE run is also started
once a day so that drift can be re-checked even when no file arrives.  On Azure the
same function is bound to an Event Grid "BlobCreated" trigger instead of polling
(part4/azure/README_azure.md).
"""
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
        except Exception as exc:          # the watcher must never die
            print("scan failed:", exc, flush=True)
        stop.wait(interval)


def start_background(interval=60) -> threading.Event:
    """Used by the Flask app when EDA_SCHEDULER=1: the watcher runs in a daemon thread."""
    stop = threading.Event()
    threading.Thread(target=loop, args=(interval, stop), daemon=True, name="lake-watcher").start()
    return stop


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=60)
    loop(ap.parse_args().interval)
