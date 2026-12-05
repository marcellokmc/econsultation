"""Load test (Locust) on read-heavy endpoints used by the shop floor and dashboards.

Run ONLY against a local or staging environment you own, never against production without authorization:
    pip install locust
    ASF_EMAIL=demo-admin@example.com ASF_PASSWORD=... ASF_TENANT=<company uuid> \
        locust -f tests/load/locustfile.py --host http://localhost:8000 -u 50 -r 5 -t 5m --headless
Targets (see docs/test-strategy.md): p95 < 500 ms on reads, 0 % errors, at 50 concurrent users.
"""

import os

from locust import HttpUser, between, task


class FactoryUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        r = self.client.post("/api/v1/auth/login",
                             json={"email": os.environ["ASF_EMAIL"], "password": os.environ["ASF_PASSWORD"]})
        r.raise_for_status()
        self.client.headers.update({"Authorization": f"Bearer {r.json()['access_token']}",
                                    "X-Tenant-Id": os.environ["ASF_TENANT"]})

    @task(5)
    def dashboard(self) -> None:
        self.client.get("/api/v1/dashboard/summary?days=30", name="dashboard")

    @task(4)
    def stock(self) -> None:
        self.client.get("/api/v1/stock/summary", name="stock summary")

    @task(2)
    def orders(self) -> None:
        self.client.get("/api/v1/production/orders?page_size=20", name="production orders")

    @task(2)
    def notifications(self) -> None:
        self.client.get("/api/v1/notifications?unread=true", name="notifications")

    @task(1)
    def snapshot(self) -> None:
        self.client.get("/api/v1/sync/snapshot", name="offline snapshot")

    @task(1)
    def assistant(self) -> None:
        self.client.post("/api/v1/ai/chat", json={"message": "Synthèse de la semaine"}, name="ai chat (rule-based)")
