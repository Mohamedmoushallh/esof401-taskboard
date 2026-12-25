"""Check the live monitoring services and save evidence from this run."""
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

out = Path("evidence")
out.mkdir(exist_ok=True)
prom = "http://127.0.0.1:9090"
grafana = "http://127.0.0.1:3000"


def read(url):
    with urlopen(url, timeout=5) as response:
        return response.read().decode()


def query(expr):
    url = prom + "/api/v1/query?" + urlencode({"query": expr})
    result = json.loads(read(url))["data"]["result"]
    return float(result[0]["value"][1]) if result else None


def verify():
    for _ in range(45):
        try:
            up = query('up{job="taskboard"}')
            count = query("sum(task_http_requests_total)")
            bad = query('sum(task_http_requests_total{code=~"4.."})')
            duration = query("sum(task_duration_seconds_sum)")
            dashboard = json.loads(read(grafana + "/api/dashboards/uid/taskboard"))["dashboard"]
            panels = dashboard["panels"]
            if (up == 1 and (count or 0) >= 50 and (bad or 0) >= 20
                    and (duration or 0) > 0 and len(panels) == 4):
                result = dict(title=dashboard["title"], up=up, requests=count,
                              client_errors=bad, mean_ms=1000 * duration / count,
                              panels=[p["title"] for p in panels])
                print(json.dumps(result, indent=2, ensure_ascii=False))
                (out / "summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")
                (out / "metrics.txt").write_text(read("http://127.0.0.1:8000/metrics"))
                return
            print("Waiting for samples:", up, count, bad, duration)
        except (OSError, KeyError, ValueError) as exc:
            print("Waiting for services:", exc)
        time.sleep(2)
    raise RuntimeError("Check docker compose logs, the scrape target and dashboard provisioning")


if __name__ == "__main__":
    verify()
