# Parkify

Parkify is a real-time parking management system featuring a 3D garage dashboard, vehicle tracking, reservation management, role-based access control, and an automated traffic simulator.

## Features

- Occupancy derived from open sessions, reservations, and maintenance
- Admin, employee, and simulator roles
- Reservation requests with approval and rejection
- Gate entry and exit
- Pricing quotes and facility settings
- Dashboard with a 3D garage
- Docker demo with a local database and simulator

## Tech Stack

React, TypeScript, Vite, Three.js, Nginx, Python, Flask, SQLAlchemy, Alembic, JWT, PostgreSQL, Neon, Docker Compose.

## Architecture

```mermaid
flowchart LR
  Frontend --> Controller --> Service --> Repository --> PostgreSQL
  Simulator --> Controller
```

Controllers handle HTTP and permissions; services own business rules and transactions; repositories own SQLAlchemy queries. Injected unit-of-work factories and repository interfaces isolate data access. Replacing PostgreSQL would still require new persistence models, migrations, and transaction/locking behavior.

## Quickstart

Requires Docker Desktop or Docker Engine with Compose.

```bash
docker compose -f compose.demo.yaml up --build -d
```

Open http://127.0.0.1:5175

| Account | Password |
|---|---|
| admin@parkify.demo | Demo-Admin-Pass1 |
| employee@parkify.demo | Demo-Employee-Pass1 |

```bash
docker compose -f compose.demo.yaml down
```

## API Examples

Demo API: http://127.0.0.1:5003. Login stores the session cookie. PATCH also sends `X-CSRF-Token`.

```bash
curl -s -c /tmp/parkify.cookies -b /tmp/parkify.cookies \
  -H 'Content-Type: application/json' \
  -X POST http://127.0.0.1:5003/api/auth/login \
  -d '{"email":"admin@parkify.demo","password":"Demo-Admin-Pass1"}'

curl -s -b /tmp/parkify.cookies \
  http://127.0.0.1:5003/api/facilities/facility-skyline/occupancy

csrf=$(awk '$6 == "parkify_demo_csrf" { print $7 }' /tmp/parkify.cookies)

curl -s -b /tmp/parkify.cookies \
  -H "X-CSRF-Token: $csrf" -H 'Content-Type: application/json' \
  -X PATCH http://127.0.0.1:5003/api/facilities/facility-skyline/settings \
  -d '{"grace_period_minutes":15}'
```

## Tests

Backend tests use an isolated, temporary PostgreSQL container; no `.env` or Neon account is needed. The configured test database enables integration tests. Frontend tests require Node.js.

```bash
cd frontend && npm ci && npm test
```

```bash
docker compose -f compose.test.yaml run --build --rm backend-test -q -rs
docker compose -f compose.test.yaml down -v
```

## Future Improvements

Customer application, HTTPS in front of Docker, Gunicorn, CI, and monitoring.
