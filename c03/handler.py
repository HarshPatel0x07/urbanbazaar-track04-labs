"""Clean up when asked to stop. Linux runs the handler for TERM; Windows does not."""
import signal
import sys
import time


def stop(signum, frame):
    print("TERM received: cleaning up", flush=True)
    sys.exit(143)


signal.signal(signal.SIGTERM, stop)
print("working", flush=True)
time.sleep(30)
