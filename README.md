# STATIONASSIST

**Real-Time Scanner Station Support — LOCAL DEMO / PROTOTYPE**

The organized requirements, business rules, architecture, acceptance criteria, and production backlog are documented in [`PRODUCT_SPEC.md`](PRODUCT_SPEC.md).

StationAssist demonstrates a faster way for a worker at a scanner station to request help. The worker scans the station's unique barcode; that scan itself creates the alert. There is no phone, form, station-number entry, or **Request Help** button.

> This project uses fake data only. It has no connection to Google, Adecco, real scanners, employee records, timekeeping, internal networks, or production APIs. The countdown is only a simulation and never controls or cancels real work.

## The problem and proposed workflow

In a manual workflow a worker must stop, find a device or person, explain their location, and wait without visibility. In the proposed demo workflow:

```text
Station barcode scan → React scan route → FastAPI creates request → SQLite stores it
                                            ↓
                              WebSocket broadcasts the update
                                            ↓
                           Every available support dashboard updates
```

The server looks up fake station, worker, and book/job data. A single qualified support user accepts the request. The database performs an atomic conditional update, so simultaneous attempts cannot both win. The worker screen and all dashboards update in real time.

## Quick start

Requirements: Python 3.11+ and Node.js 20+.

### Backend (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Backend API documentation: http://127.0.0.1:8000/docs

### Frontend (a second PowerShell window)

```powershell
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173. The local SQLite database is created and seeded automatically on first backend startup.

## Deploy on Render from GitHub

This repository includes `render.yaml`, so Render can create the demo as one web service. The React build is served by FastAPI, and API/WebSocket traffic uses the same secure hosted domain.

1. Push this repository to GitHub.
2. In Render, choose **New → Blueprint**.
3. Connect the GitHub repository and approve the `render.yaml` blueprint.
4. Deploy, then open the URL Render provides.

The free service filesystem is temporary, so demo requests may reset when the service restarts or redeploys. This is appropriate for the fake-data prototype but not production persistence.

## 5-Minute Employer Demo

1. Open StationAssist at http://127.0.0.1:5173.
2. On **Scanner station**, explain the normal sequence: QR login, Focus Check, Kelvin Check, then Livebook scan.
3. Point out the fixed `A12-04` help barcode that would be attached to the station.
4. Click the barcode to simulate scanning it with the existing station scanner.
5. Explain that the scan itself sent the alert—there is no form or request button.
6. Switch to **Support alerts**.
7. Choose Sarah Johnson and click **Accept & respond**.
8. Point out that exactly one lead owns the request and everyone receives the update immediately.
9. Click **Start response**, then return to the station view to show that Sarah is responding.
10. Return to support and click **Mark resolved**.
11. Show the station view reporting that the issue is resolved.

The final demo has employee and admin/lead login experiences plus five operational workflows:

1. **Live Station Floor:** 100 stations with health, scanner type, occupancy, and book-delivery visibility.
2. **Help Requests:** scan → identify → alert → accept → assist → resolve.
3. **Station Assignments:** arriving worker → select one of 100 stations → assign → release at shift end.
4. **Overtime:** review projected demo hours → approve through a Shift Lead or Manager.
5. **Downtime Slips:** record the worker, automatic date, reasons, station notes, and daily history.

Employees use one personal shift dashboard for station check-in and simulated metrics: pages scanned, books completed, bad books, quality score, idle minutes, and target progress. A period selector lets them review Today, Yesterday, This week, This month, or a selected date. This helps demonstrate how workers could check their own performance without leaving the station to ask a lead. Leads and managers use the operations board; subsequent help signals come from the existing station barcode scanner. The fake demo represents 100 workers and 100 stations: 20 small scanners and 80 large scanners.

### Demo logins

- Employee: last four badge digits `1001`
- Admin/Lead: `LEAD-001` / PIN `2001`

The prototype deliberately does not accept or store SSN digits. The single employee field represents the last four digits of a company-issued badge code. A production implementation should use company-approved SSO, full badge authentication, or another identity-provider-controlled method.

## Database schema

- `Station`: station code, aisle, row, scanner number, active state.
- `Worker`: fake name and demo employee ID.
- `BookJob`: fake book ID, station, worker, processing status, start and deadline timestamps.
- `SupportUser`: fake name, role (`TEAM_LEAD`, `SHIFT_LEAD`, `MANAGER`) and availability.
- `SupportRequest`: relationships, issue, lifecycle status, deadline, assignee, accepted and resolved timestamps.
- `StationAssignment`: worker, station, assigning lead, assignment time, and active/released status.
- `OvertimeRecord`: worker, shift, regular/overtime hours, reason, approval status, and approver.

Request statuses are `PENDING`, `ASSIGNED`, `IN_PROGRESS`, `RESOLVED`, `EXPIRED`, and `CANCELLED`. Timers are calculated from persisted `deadline_at` values, so refreshing a browser does not reset them. Reading requests also marks unresolved requests past their deadline as `EXPIRED`.

## API and WebSocket

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/login` | Validate a fake employee or lead demo identity |
| POST | `/api/check-in` | Check a worker into a station and notify leads that books are needed |
| GET | `/api/stations` | List 100 demo stations |
| GET | `/api/stations/{station_code}` | Get one station |
| GET | `/api/stations/{station_code}/barcode` | Generate its QR PNG |
| POST | `/api/scan/{station_code}` | Scan and automatically create an alert |
| GET | `/api/requests` | Urgency-sorted request list |
| GET | `/api/requests/{id}` | Request details |
| POST | `/api/requests/{id}/accept` | Atomically accept with `user_id` |
| POST | `/api/requests/{id}/start` | Move assigned request in progress |
| POST | `/api/requests/{id}/resolve` | Resolve request |
| GET | `/api/support-users` | Demo support roster |
| GET | `/api/workers` | List fake scanner workers |
| GET | `/api/workers/{id}/metrics?period=today` | Return deterministic fake personal metrics for today, yesterday, week, month, or a selected date |
| GET/POST | `/api/assignments` | View or create station assignments |
| POST | `/api/assignments/{id}/release` | Release a station assignment |
| GET | `/api/overtime` | View fake overtime records |
| POST | `/api/overtime/{id}/approve` | Approve demo overtime |
| GET/POST | `/api/downtime-slips` | View or submit fake downtime slips |
| GET | `/api/analytics` | Demo metrics |
| WS | `/ws/support` | Broadcast request creation and updates |

The QR contains only `http://localhost:5173/scan/{station_code}`. It contains no employee, book, or sensitive information. The browser demo uses the same scan API automatically when a demo station is clicked.

## How assignment stays single-owner

Accept uses one database statement equivalent to: “update this row only if its current status is `PENDING`.” SQLite locks the write transaction. Exactly one concurrent caller changes the row; later callers update zero rows and receive HTTP `409` with the winner's name. This is the prototype's first-accept-wins concurrency protection.

## Tests

With the backend environment active:

```powershell
python -m pytest -q
```

The tests cover scan creation, single-owner acceptance, resolution, expiry, station assignment, overtime, downtime slips, both login roles, and employee check-in.

## Files to understand first

- `backend/main.py` — API, WebSocket, atomic acceptance, expiry, QR generation, and analytics.
- `backend/models.py` — the five SQLAlchemy database models.
- `backend/seed.py` — 100 stations and all fake people/jobs.
- `frontend/src/main.tsx` — all seven demo views and real-time client behavior.
- `frontend/src/styles.css` — the responsive enterprise visual system.
- `tests/test_api.py` — the core workflow tests.

## Future production integration

The clearly marked `FUTURE INTEGRATION` point in `backend/main.py` is where a separately authorized service could later supply station, worker, book/job, and timing information. Production work would also require authentication, role authorization, audit retention, monitoring, TLS, a production-grade database, approved barcode/scanner behavior, privacy review, and formal integrations owned by the relevant companies. None of those connections exist in this prototype.

## Security considerations

Everything is intentionally fake. There are no SSNs, real credentials, API keys, real employee data, or production connections. Demo PINs only illustrate the two-role journey and are not production authentication. Do not deploy this prototype as a production service without approved SSO, server-side sessions, authorization enforcement, encrypted secrets, audit logs, privacy review, and the other controls described above.
