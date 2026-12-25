# Taskboard — Mohamed Muşallah

ESOF401 · A small FastAPI task service with SQLite, Docker Compose, GitHub Actions and Prometheus/Grafana. The monitoring pair counts as one phase. This is a local teaching system. The API has no authentication and Grafana allows anonymous viewing. Keep the ports on loopback.

![Delivery path and runtime data flow](docs/architecture.png)

## Run all three services

Install Docker Engine with Compose v2 or start Docker Desktop. From the repository root, run:

```sh
docker compose up --build -d --wait
docker compose ps
```

Open [Health](http://localhost:8000/health), [interactive API](http://localhost:8000/docs) and [raw metrics](http://localhost:8000/metrics). Grafana runs at [localhost:3000](http://localhost:3000/d/taskboard/taskboard) with a preconfigured Prometheus source and dashboard. Allow about 15 seconds for the first samples. Open [targets](http://localhost:9090/targets) to check that taskboard is UP.

## Generate traffic

With Python 3.12 on the host, run these commands. No pip packages are required for these two scripts. On Windows, replace python with py if needed.

```sh
python scripts/traffic.py
python scripts/verify.py
docker compose logs --tail 15 api
```

Without host Python, use Swagger at /docs or run the traffic script inside the API container:

```sh
docker compose cp scripts/traffic.py api:/tmp/traffic.py
docker compose exec api python /tmp/traffic.py
```

Each of ten rounds creates a task (201), lists tasks (200), deletes that new task (204), repeats the deletion (404) and tries a blank title (422). The script only removes its own tasks. A fresh API process records 50 requests, 20 client errors and zero server errors. Health and metrics checks do not count. The dashboard reports cumulative counts and average time to response headers in ms since startup. Use a short time range to see the steps. Restarting the API resets the counters. The named volume keeps tasks between restarts.

## API

| Method and path | Purpose |
| --- | --- |
| POST /tasks | JSON body `{"title":"Review lecture notes"}`, trimmed to 1–120 characters |
| GET /tasks | List tasks by ascending ID |
| DELETE /tasks/{task_id} | Delete an existing task by its integer ID |
| GET /health | Check database access, report 200 or 503 |
| GET /metrics | Prometheus text exposition |

## Automated checks and deployment

Run locally from the root with Python 3.12 in a virtual environment:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

In Windows PowerShell activate with `.venv\\Scripts\\Activate.ps1`. Each test uses temporary storage. To run just the API without Docker, use `python -m uvicorn app.main:app --no-access-log` with the Compose API stopped. Use one worker for the in-memory counters.

On push, .github/workflows/ci.yml builds and tests the Python code, packages the API image, deploys the stack temporarily on the GitHub runner, validates Prometheus configuration, generates traffic and queries both monitoring services. The stack is removed when the job finishes. No persistent public endpoint is deployed. To rerun, open Actions → Taskboard CI → Run workflow.

Download taskboard-evidence from the run summary. Inspect summary.json, metrics.txt, traffic.txt, api.log and grafana.png. Browser capture is best effort. If no useful screenshot is available, run Compose locally and capture the dashboard after generating traffic. The monitoring checks must pass even when the optional screenshot step fails.

## Troubleshooting and cleanup

- Ensure ports 8000, 9090 and 3000 are free. Check `docker compose ps` and `docker compose logs`.
- Empty graph? Wait for a scrape, then check `up{job="taskboard"}` in Prometheus. The API target inside Compose is api:8000. Grafana uses http://prometheus:9090.
- Logs contain status, route, level and elapsed time. A missing task generates a warning. A storage failure is covered by a test that injects an invalid SQLite path.
- To check the availability alert, stop just the API with `docker compose stop api`, wait about 45 seconds, then open [Alerts](http://localhost:9090/alerts). Restore it with `docker compose start api`. No external notifications are configured.
- Stop the stack with `docker compose down`. This preserves the task volume. Do not commit databases or credentials.
