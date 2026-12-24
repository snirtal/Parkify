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
  Frontend --> API["API Layer"] --> Business["Business Logic"] --> Data["Data Access Layer"] --> Database
  Simulator --> API
```

- Frontend: renders the dashboard and sends user actions to the API.
- API Layer: validates requests, checks permissions, and returns responses.
- Business Logic: applies parking, reservation, and pricing rules.
- Data Access Layer: maps domain objects to storage models and executes queries.
- Database: stores application data in PostgreSQL.
- Simulator: generates parking traffic through the API.

Business logic uses persistence-independent domain objects. Changing database technology requires adapting persistence, migrations, and transaction guarantees, not rewriting business rules.

## Architectural Decisions

- SOLID: separate responsibilities (SRP), extend via adapters (OCP), preserve contract behavior (LSP), and keep interfaces focused (ISP).
- Dependency Inversion (DIP): services depend on injected contracts, not SQLAlchemy implementations.
- Repository Contracts: define storage operations using domain objects rather than ORM models.
- Unit of Work: groups related changes into one transaction, committing on success and rolling back on failure.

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
