"""Accept connections and never answer: the shape of a hung service. Ctrl+C stops it."""
import socket
import time

with socket.socket() as server:
    server.bind(("127.0.0.1", 8760))
    server.listen()
    print("silent server on 127.0.0.1:8760", flush=True)
    while True:
        time.sleep(1)
