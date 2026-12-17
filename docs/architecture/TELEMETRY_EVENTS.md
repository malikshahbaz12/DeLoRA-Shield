---
title: Telemetry events
status: accepted
owner: Shahbaz
version: 1.2.2
last_updated: 2026-12-17
applies_to: v0.5.0
---

# Telemetry events (IF-API-13)

`WS /api/v1/ws/events?since_seq=N` streams JSON events from the API's in-process broadcaster
(`delora_api.events`). Events tell the console what changed. The console then refetches the
REST endpoints; it never draws numbers straight from an event (ADR-008).

## Delivery rules

- Every event carries a monotonic `seq`. Events arrive in `seq` order.
- The last 500 events are kept in a ring buffer. Reconnecting with `since_seq=N` replays
  exactly the events after N, then continues live.
- When N is older than the buffer, or newer than the latest `seq` (the API restarted), the
  client receives one `resync` event (`payload.latest_seq`) instead, and must refetch.
- A client that stops reading for 2000 events is dropped. It reconnects with `since_seq` like
  any other client.

## Sources

| Type | Emitted by | When |
|---|---|---|
| `round.started` | tailer; lab worker | a new round folder appears; a lab round begins |
| `client.validated` | tailer; lab worker | per audit line (Stage 0 passed or not) |
| `verdict.issued` | tailer; lab worker | per audit line |
| `stage1.completed` | tailer; lab worker | a round-level `round_result.json` appears or changes; lab Stage 1 done |
| `round.completed` | tailer; lab worker | after the round's verdicts |
| `lab.job.progress` | lab manager (relayed from the job queue) | every worker progress line |
| `lab.job.finished` | lab manager (relayed from the job queue) | succeeded, failed, cancelled or interrupted |
| `studio.session.started` | Studio API | a session is created from a scenario (I-29) |
| `studio.round.completed` | Studio worker job (relayed from the job queue) | a session round has run and its row is stored |
| `studio.node.added` / `studio.node.changed` / `studio.node.removed` | Studio API | the live roster of a session is edited; `applies_from_round` says from which round |
| `studio.session.finished` | Studio worker job (relayed), or the API for a stop while idle | a session finished, was stopped or failed |
| `chain.status.changed` | (M5) | reserved in the schema; not emitted while the chain is not deployed |

The tailer polls RUNS_DIR every `EVENTS_POLL_S` (1 s); it does not use `watchfiles`, which
avoids a dependency. Files present at startup are recorded silently, so only changes become
events. Only complete audit lines are read. Within one pass, verdicts are emitted before
`round.completed`. Lab runs are skipped by the tailer because the lab worker reports them
itself, so nothing is emitted twice.

Reserved for M5, in the schema but never emitted: `commit.received`, `reveal.received`,
`reveal.timed_out`, `slash.executed`.

## Schemas

These are generated from `delora_api.events.payloads`
(`python -m delora_api.events.payloads`). A test validates every event emitted by the tailer,
the lab and the Studio against them.

### Envelope

```json
{
 "additionalProperties": false,
 "properties": {
  "schema_version": {
   "const": "1.0",
   "default": "1.0",
   "title": "Schema Version",
   "type": "string"
  },
  "type": {
   "enum": [
    "round.started",
    "client.validated",
    "stage1.completed",
    "verdict.issued",
    "round.completed",
    "lab.job.progress",
    "lab.job.finished",
    "chain.status.changed",
    "studio.session.started",
    "studio.round.completed",
    "studio.node.added",
    "studio.node.changed",
    "studio.node.removed",
    "studio.session.finished",
    "resync"
   ],
   "title": "Type",
   "type": "string"
  },
  "seq": {
   "minimum": 0,
   "title": "Seq",
   "type": "integer"
  },
  "ts": {
   "description": "ISO 8601 UTC.",
   "title": "Ts",
   "type": "string"
  },
  "experiment": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "description": "Indexed run id, if the event belongs to one.",
   "title": "Experiment"
  },
  "round": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "title": "Round"
  },
  "payload": {
   "additionalProperties": true,
   "title": "Payload",
   "type": "object"
  }
 },
 "required": [
  "type",
  "seq",
  "ts",
  "experiment",
  "round",
  "payload"
 ],
 "title": "Event",
 "type": "object"
}
```

### `round.started` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "n_clients": {
   "anyOf": [
    {
     "type": "integer"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "description": "Lab runs only.",
   "title": "N Clients"
  }
 },
 "title": "RoundStarted",
 "type": "object"
}
```

### `client.validated` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "client_id": {
   "title": "Client Id",
   "type": "string"
  },
  "passed": {
   "description": "Stage 0 passed.",
   "title": "Passed",
   "type": "boolean"
  }
 },
 "required": [
  "client_id",
  "passed"
 ],
 "title": "ClientValidated",
 "type": "object"
}
```

### `stage1.completed` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "ran": {
   "anyOf": [
    {
     "type": "boolean"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "description": "Lab runs: Stage 1 ran (enough clients).",
   "title": "Ran"
  },
  "spectral_ratio": {
   "anyOf": [
    {
     "type": "number"
    },
    {
     "type": "null"
    }
   ],
   "title": "Spectral Ratio"
  },
  "stage1_ms": {
   "anyOf": [
    {
     "type": "number"
    },
    {
     "type": "null"
    }
   ],
   "title": "Stage1 Ms"
  },
  "triggered": {
   "anyOf": [
    {
     "type": "boolean"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "title": "Triggered"
  },
  "threshold": {
   "anyOf": [
    {
     "type": "number"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "title": "Threshold"
  },
  "statistic": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "title": "Statistic"
  }
 },
 "required": [
  "spectral_ratio",
  "stage1_ms"
 ],
 "title": "Stage1Completed",
 "type": "object"
}
```

### `verdict.issued` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "client_id": {
   "title": "Client Id",
   "type": "string"
  },
  "verdict": {
   "title": "Verdict",
   "type": "string"
  },
  "stage": {
   "title": "Stage",
   "type": "string"
  },
  "reasons": {
   "items": {
    "type": "string"
   },
   "title": "Reasons",
   "type": "array"
  },
  "run_tag": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "title": "Run Tag"
  }
 },
 "required": [
  "client_id",
  "verdict",
  "stage",
  "reasons"
 ],
 "title": "VerdictIssued",
 "type": "object"
}
```

### `round.completed` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "verdict_counts": {
   "anyOf": [
    {
     "additionalProperties": {
      "type": "integer"
     },
     "type": "object"
    },
    {
     "type": "null"
    }
   ],
   "title": "Verdict Counts"
  },
  "run_tag": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "title": "Run Tag"
  }
 },
 "required": [
  "verdict_counts"
 ],
 "title": "RoundCompleted",
 "type": "object"
}
```

### `lab.job.progress` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "job_id": {
   "title": "Job Id",
   "type": "string"
  },
  "progress": {
   "maximum": 1,
   "minimum": 0,
   "title": "Progress",
   "type": "number"
  },
  "step": {
   "description": "simulate | stage0 | stage1 | aggregate",
   "title": "Step",
   "type": "string"
  },
  "message": {
   "title": "Message",
   "type": "string"
  }
 },
 "required": [
  "job_id",
  "progress",
  "step",
  "message"
 ],
 "title": "LabJobProgress",
 "type": "object"
}
```

### `lab.job.finished` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "job_id": {
   "title": "Job Id",
   "type": "string"
  },
  "status": {
   "description": "succeeded | failed | cancelled | interrupted",
   "title": "Status",
   "type": "string"
  },
  "summary": {
   "anyOf": [
    {
     "additionalProperties": {
      "type": "integer"
     },
     "type": "object"
    },
    {
     "type": "null"
    }
   ],
   "title": "Summary"
  },
  "error": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "title": "Error"
  },
  "experiment_id": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "title": "Experiment Id"
  }
 },
 "required": [
  "job_id",
  "status",
  "summary",
  "error",
  "experiment_id"
 ],
 "title": "LabJobFinished",
 "type": "object"
}
```

### `chain.status.changed` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "mode": {
   "title": "Mode",
   "type": "string"
  },
  "chain_id": {
   "anyOf": [
    {
     "type": "integer"
    },
    {
     "type": "null"
    }
   ],
   "title": "Chain Id"
  }
 },
 "required": [
  "mode",
  "chain_id"
 ],
 "title": "ChainStatusChanged",
 "type": "object"
}
```

### `studio.session.started` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "session_id": {
   "title": "Session Id",
   "type": "string"
  },
  "scenario_id": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "title": "Scenario Id"
  },
  "name": {
   "title": "Name",
   "type": "string"
  },
  "mode": {
   "description": "synthetic | real",
   "title": "Mode",
   "type": "string"
  },
  "rounds": {
   "title": "Rounds",
   "type": "integer"
  },
  "n_nodes": {
   "title": "N Nodes",
   "type": "integer"
  }
 },
 "required": [
  "session_id",
  "scenario_id",
  "name",
  "mode",
  "rounds",
  "n_nodes"
 ],
 "title": "StudioSessionStarted",
 "type": "object"
}
```

### `studio.round.completed` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "session_id": {
   "title": "Session Id",
   "type": "string"
  },
  "round_index": {
   "title": "Round Index",
   "type": "integer"
  },
  "verdict_counts": {
   "additionalProperties": {
    "type": "integer"
   },
   "title": "Verdict Counts",
   "type": "object"
  },
  "merged": {
   "description": "Updates merged into the global adapter.",
   "title": "Merged",
   "type": "integer"
  },
  "excluded": {
   "title": "Excluded",
   "type": "integer"
  },
  "wall_ms": {
   "title": "Wall Ms",
   "type": "number"
  },
  "session_status": {
   "title": "Session Status",
   "type": "string"
  },
  "current_round": {
   "description": "Rounds completed so far.",
   "title": "Current Round",
   "type": "integer"
  }
 },
 "required": [
  "session_id",
  "round_index",
  "verdict_counts",
  "merged",
  "excluded",
  "wall_ms",
  "session_status",
  "current_round"
 ],
 "title": "StudioRoundCompleted",
 "type": "object"
}
```

### `studio.node.added` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "session_id": {
   "title": "Session Id",
   "type": "string"
  },
  "node_id": {
   "title": "Node Id",
   "type": "string"
  },
  "applies_from_round": {
   "description": "Node edits take effect from the next round.",
   "title": "Applies From Round",
   "type": "integer"
  }
 },
 "required": [
  "session_id",
  "node_id",
  "applies_from_round"
 ],
 "title": "StudioNodeChanged",
 "type": "object"
}
```

### `studio.node.changed` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "session_id": {
   "title": "Session Id",
   "type": "string"
  },
  "node_id": {
   "title": "Node Id",
   "type": "string"
  },
  "applies_from_round": {
   "description": "Node edits take effect from the next round.",
   "title": "Applies From Round",
   "type": "integer"
  }
 },
 "required": [
  "session_id",
  "node_id",
  "applies_from_round"
 ],
 "title": "StudioNodeChanged",
 "type": "object"
}
```

### `studio.node.removed` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "session_id": {
   "title": "Session Id",
   "type": "string"
  },
  "node_id": {
   "title": "Node Id",
   "type": "string"
  },
  "applies_from_round": {
   "description": "Node edits take effect from the next round.",
   "title": "Applies From Round",
   "type": "integer"
  }
 },
 "required": [
  "session_id",
  "node_id",
  "applies_from_round"
 ],
 "title": "StudioNodeChanged",
 "type": "object"
}
```

### `studio.session.finished` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "session_id": {
   "title": "Session Id",
   "type": "string"
  },
  "status": {
   "description": "finished | stopped | failed",
   "title": "Status",
   "type": "string"
  },
  "rounds_completed": {
   "title": "Rounds Completed",
   "type": "integer"
  },
  "error": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "default": null,
   "title": "Error"
  }
 },
 "required": [
  "session_id",
  "status",
  "rounds_completed"
 ],
 "title": "StudioSessionFinished",
 "type": "object"
}
```

### `resync` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "reason": {
   "title": "Reason",
   "type": "string"
  },
  "latest_seq": {
   "title": "Latest Seq",
   "type": "integer"
  }
 },
 "required": [
  "reason",
  "latest_seq"
 ],
 "title": "Resync",
 "type": "object"
}
```


## Changelog

- 1.2.2 (2026-12-17): no new public event; the behaviour probe's `probe.job.finished` (P1-10)
  stays in the database like `studio.job.finished`.
- 1.2.1 (2026-12-12): Studio events of a comparison arm without the firewall carry
  `experiment: null` in the envelope (it has no indexed run; ADR-015). No payload change (I-32).
- 1.2.0 (2026-12-11): six Studio events (I-29): `studio.session.started`,
  `studio.round.completed`, `studio.node.added`, `studio.node.changed`, `studio.node.removed`,
  `studio.session.finished`. Their payloads carry node ids, counts and statuses only, never a
  designated role. Only public event types are relayed from the job queue (internal job events
  such as `studio.job.finished` stay in the database).

- 1.1.0 (2026-12-11): lab job events are written by the worker to the `job_events` table and
  relayed by the API, which polls it every `JOB_EVENTS_POLL_S` (I-27); `lab.job.finished` gains
  status `interrupted`. Event types and payload fields are unchanged otherwise.
- 1.0.0 (2026-12-11): envelope, nine event types, replay and resync rules (I-15).
