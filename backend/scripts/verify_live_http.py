import subprocess
import sys
import time

import httpx


def main() -> None:
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8012"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        base = "http://127.0.0.1:8012"
        health = None
        for _ in range(40):
            try:
                r = httpx.get(f"{base}/health", timeout=2.0)
                if r.status_code == 200:
                    health = r.json()
                    break
            except Exception:
                time.sleep(0.5)
        assert health is not None, "Server did not become healthy in time"

        docs = httpx.get(f"{base}/docs", timeout=5.0)
        assert docs.status_code == 200

        login = httpx.post(
            f"{base}/api/auth/login",
            json={"email": "admin@medisync.ai", "password": "Admin@1234"},
            timeout=5.0,
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        dash = httpx.get(f"{base}/api/reports/dashboard", headers=headers, timeout=10.0)
        assert dash.status_code == 200

        print("LIVE_HTTP_OK", {
            "health": health,
            "docs_status": docs.status_code,
            "dashboard_kpis": dash.json()["kpis"],
        })
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
