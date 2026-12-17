# Local HTTP API

Run `python3 app.py` from the project root. The default base address is `http://127.0.0.1:8765`. Requests use JSON and the server accepts up to 4,096 bytes per POST. The app accepts only the fictional accounts, countries and device types listed in the options response.

| Method | Path | Response |
| --- | --- | --- |
| GET | `/api/health` | Server status |
| GET | `/api/options` | All fictional profiles, countries and devices |
| GET | `/api/events` | Queue records, simulations first, descending ID in each group |
| GET | `/api/events/{id}` | Event plus normalized input signals and ordered review history |
| POST | `/api/events` | 201 with the newly scored simulated event |
| POST | `/api/events/{id}/review` | Updated event and history |
| GET | `/api/report` | Model parameters, split sizes, baseline, held-out results and metrics for cutoffs 1 through 99 |

### Score an event

```sh
curl -s http://127.0.0.1:8765/api/events \
  -H 'Content-Type: application/json' \
  -d '{"user":"u01","country":"Brazil","device":"Windows","hour":0,"failures":5}'
```

All five fields are required. Hour is an integer from 0 to 23 UTC, and failures is an integer from 0 to 100 covering the preceding 15 minutes. A simulation always uses the last day of the test period and receives its own ID. The response includes a score of 91.43 for this sample, `flagged: true`, `status: "open"` and `version: 0`.

### Review the result

A fresh database gives the first simulation ID 787. If your database already has simulations, use the actual returned ID.

```sh
curl -s http://127.0.0.1:8765/api/events/787/review \
  -H 'Content-Type: application/json' \
  -d '{"status":"confirmed","version":0}'

curl -s http://127.0.0.1:8765/api/events/787
```

To dismiss an open event, send `dismissed` instead. To reopen a closed event, send `open` with the latest version. Each successful write increments the version and records a real UTC timestamp in the review log. Event timestamps remain synthetic. An analyst must reopen an event before switching from confirmed to dismissed or vice versa.

### Error responses

Responses include a single `error` string. Invalid fields return 400, an untrusted origin returns 403, an unknown record returns 404, a stale version or invalid transition returns 409, an oversized payload returns 413 and the wrong media type returns 415. On a 409, fetch the latest record before deciding whether to retry. A database error returns 503.
