import os
import socket
import subprocess
import threading
import time
from uuid import uuid4

import uvicorn

import main


def run():
    with main.connect() as db, socket.socket() as sock:
        db.execute("create extension if not exists vector")
        schema = "smoke_" + uuid4().hex
        db.execute("create schema " + schema)
        db.commit()
        os.environ.update(
            PGOPTIONS=f"-c search_path={schema},public",
            SF_PROVIDER="rules",
            SF_OFFLINE="1",
        )
        os.environ.pop("SF_PASSWORD", None)
        sock.bind(("127.0.0.1", 0))
        os.environ["SF_SMOKE_URL"] = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(main.app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            while not server.started:
                if not thread.is_alive():
                    raise RuntimeError("Startup failed")
                time.sleep(0.05)
            with main.connect() as test:
                assert test.execute(
                    "select current_schema() = (select schemaname from pg_tables where tablename='tickets' and schemaname=current_schema()) as isolated"
                ).fetchone()["isolated"]
            subprocess.run(["node", "web/smoke.mjs"], check=True)
        finally:
            server.should_exit = True
            thread.join()
            db.execute("drop schema " + schema + " cascade")
            db.commit()


if __name__ == "__main__":
    run()
