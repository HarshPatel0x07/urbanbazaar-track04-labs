"""A stand-in for a long load: it reports one batch at a time until something stops it."""
import signal
import sys
import time


def stop(signum, frame):
    print("SIGTERM received: finishing the current batch, then exiting")
    sys.exit(0)


if "--handle" in sys.argv:
    signal.signal(signal.SIGTERM, stop)

for batch in range(1, 10_000):
    print(f"batch {batch} loaded")
    time.sleep(0.5)
