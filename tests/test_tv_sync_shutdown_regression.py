"""Regression coverage for shutdown with idle TCP peers."""
import socket
import threading
import time

from app.tv_sync import GameSyncServer


def test_shutdown_drains_eight_idle_workers():
    server = GameSyncServer(host="127.0.0.1", port=0)
    listener = threading.Thread(target=server.serve_forever, daemon=True)
    listener.start()
    peers = []
    try:
        for _ in range(8):
            peers.append(socket.create_connection(("127.0.0.1", server.port), timeout=2))
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with server._workers_lock:
                if len(server._workers) == 8:
                    break
            time.sleep(0.01)
        with server._workers_lock:
            workers = list(server._workers)
        assert len(workers) == 8
        server.shutdown()
        listener.join(timeout=4)
        assert not listener.is_alive()
        assert all(not worker.is_alive() for worker in workers)
        with server._workers_lock:
            assert not server._workers
    finally:
        for peer in peers:
            peer.close()
        server.shutdown()
        listener.join(timeout=4)
