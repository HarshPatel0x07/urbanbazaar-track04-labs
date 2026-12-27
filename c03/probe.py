"""Ask four broken targets and print each error in its own words. Start silent_server.py first."""
import urllib.error
import urllib.request

TARGETS = [("name", "lines.invalid", 8750, "/lines.csv"),
           ("connect", "127.0.0.1", 9, "/lines.csv"),
           ("timeout", "127.0.0.1", 8760, "/lines.csv"),
           ("status", "127.0.0.1", 8750, "/line.csv")]


def ask(host, port, path):
    try:
        with urllib.request.urlopen(f"http://{host}:{port}{path}", timeout=3) as response:
            return f"status {response.status}"
    except urllib.error.HTTPError as error:
        return f"HTTPError: status {error.code} {error.reason}"
    except urllib.error.URLError as error:
        return f"{type(error.reason).__name__}: {error.reason}"
    except OSError as error:
        return f"{type(error).__name__}: {error}"


for layer, host, port, path in TARGETS:
    print(f"{layer:8} {host}:{port}{path}")
    print(f"         {ask(host, port, path)}")
