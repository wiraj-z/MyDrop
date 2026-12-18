"""Measure concurrent loopback transfers using synthetic data and a temporary folder."""

import argparse
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path

from mydrop import MyDropServer, Settings


def benchmark(size_mib, workers):
    data = bytes(range(256)) * (size_mib * 4096)
    with tempfile.TemporaryDirectory() as folder:
        settings = Settings(
            folder=Path(folder), host="127.0.0.1", uploads=workers, connections=workers * 2
        )
        with MyDropServer(settings) as server:
            listener = threading.Thread(target=server.serve_forever)
            listener.start()

            def transfer(method, index):
                conn = HTTPConnection(*server.server_address, timeout=settings.timeout)
                try:
                    conn.request(
                        method, f"/{server.key}/{index}", data if method == "PUT" else None
                    )
                    with conn.getresponse() as response:
                        if response.status != (201 if method == "PUT" else 200):
                            raise RuntimeError(f"{method} returned {response.status}")
                        if method == "GET" and response.read() != data:
                            raise RuntimeError("File mismatch")
                finally:
                    conn.close()

            try:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for method in ["PUT", "GET"]:
                        start = time.perf_counter()
                        list(pool.map(transfer, [method] * workers, range(workers)))
                        duration = time.perf_counter() - start
                        print(
                            f"{method}: {size_mib * workers / duration:.1f} MiB/s ({workers} × {size_mib} MiB)"
                        )
            finally:
                server.shutdown()
                listener.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mib", type=int, default=16)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if min(args.mib, args.workers) < 1:
        parser.error("both parameters must be positive")
    benchmark(args.mib, args.workers)
