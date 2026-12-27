---
title: Telemetry events
status: accepted
owner: Shahbaz
version: 1.7.0
last_updated: 2026-12-24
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
- A client that falls 2000 events behind gets what is queued for it and is then closed with code
  1013. It reconnects with `since_seq` like any other client.
- The API reads the socket, so it notices a closed browser at once. When the API stops, it closes
  every socket with code 1012 and the console reconnects.

## Sources

| Type | Emitted by | When |
|---|---|---|
| `round.started` | tailer; lab worker | a new round folder appears; a lab round begins |
| `client.validated` | tailer; lab worker | per audit line (Stage 0 passed or not) |
| `verdict.issued` | tailer; lab worker | per audit line |
| `stage1.completed` | tailer; lab worker | a round-level `round_result.json` appears or changes; lab Stage 1 done |
| `round.completed` | tailer; lab worker | after the round's verdicts |
| `round.aggregated` | tailer | the merged adapter of a round is written, after `round.completed` |
| `round.measured` | tailer | a run trained from the command line has measured the model of one more round (`federated_state.json`); `cta` and `asr` in the payload |
| `results.updated` | tailer | a `results.json` is written or replaced; Benchmarks reads it again |
| `lab.job.progress` | lab manager (relayed from the job queue) | every worker progress line |
| `lab.job.finished` | lab manager (relayed from the job queue) | succeeded, failed, cancelled or interrupted |
| `studio.session.started` | Studio API | a session is created from a scenario (I-29) |
| `studio.round.completed` | Studio worker job (relayed from the job queue) | a session round has run and its row is stored |
| `studio.node.added` / `studio.node.changed` / `studio.node.removed` | Studio API | the live roster of a session is edited; `applies_from_round` says from which round |
| `studio.session.finished` | Studio worker job (relayed), or the API for a stop while idle | a session finished, was stopped or failed |
| `chain.status.changed` | the bridge (relayed from `bridge_events`) | it starts or stops, the chain is lost or found again, other contracts are seen, or a local chain's clock was moved |
| `chain.round.updated` | the bridge (relayed) | a round is put on the list, reaches the next phase, is parked or let go again, or a client's commitment or reveal is confirmed |
| `chain.slash.executed` | the bridge (relayed) | a slash is confirmed on the chain |

The tailer polls RUNS_DIR every `EVENTS_POLL_S` (1 s) and looks for new run folders on every pass. After a pass that
computed for more than a quarter of that time it rests four times as long as the pass took (ADR-029);
it does not use `watchfiles`, which avoids a dependency. Files present at startup are recorded silently, so only changes become
events. Only complete audit lines are read. Within one pass, verdicts are emitted before
`round.completed`. Lab runs are skipped by the tailer because the lab worker reports them
itself, so nothing is emitted twice.

The API drops its scan of the run folders before it sends an event. What a page asks for because of
an event is therefore read after the change, also when the file was written while the tailer was
still looking.

The bridge writes its events in the same transaction as what they tell about, and the API passes them
on in order. They are written only after the confirmations, so a page never shows what the chain may
still take back. A bridge that is killed can send nothing: the pages see its silence after 30 s.

Reserved in the schema but never emitted: `commit.received`, `reveal.received`, `reveal.timed_out`,
`slash.executed`. The `chain.*` events took their place.

## How the console stays current

An event names what changed; the console then asks the REST API again (`src/api/events.ts`,
`src/app/EventsProvider.tsx`).

- The first event of a query triggers the request at once. More events within 250 ms are answered by
  one more request at the end of that window.
- A request under way is never interrupted. If an event arrives meanwhile, the same question is asked
  once more after the answer. So a page keeps moving when rounds finish faster than the API answers.
- As a safety net, visible pages ask again every 30 s while the socket is up and every 5 s while it is
  down. Hidden tabs wait and catch up when they are shown.
- After a lost connection the console tries again after a growing pause, and at once when the API
  answers any request.
- A page that shows the newest round moves to the next one when it is scored. A page that shows an
  older round, or has a drawer open, stays and offers the new round. **Pause live updates** in the top
  bar stops all of it.

Measured on the development laptop on 2026-12-22 and 2026-12-23, from the last byte written to the
new value on screen:

| Case | Time |
|---|---|
| New round, production build, one page open | 848 and 888 ms; 1354 and 1461 ms while the laptop was busy |
| New audit line, production build | 366 and 376 ms |
| New round, development build, five pages open | median 748 to 1623 ms per page, worst 2203 ms |
| Studio round, including running it | 314 to 901 ms |
| Back to "Live" after the API was started again | 3.8 s, start of the API included |

`e2e/live.spec.ts` repeats the first two. Most of the time is the tailer's 1 s poll. For many people
watching the same run see [PERFORMANCE](../ui/PERFORMANCE.md#many-people-watching-one-run).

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
    "round.aggregated",
    "round.measured",
    "results.updated",
    "lab.job.progress",
    "lab.job.finished",
    "chain.status.changed",
    "chain.round.updated",
    "chain.slash.executed",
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

### `round.aggregated` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "artifact": {
   "description": "The round's merged adapter, relative to the round folder.",
   "title": "Artifact",
   "type": "string"
  }
 },
 "required": [
  "artifact"
 ],
 "title": "RoundAggregated",
 "type": "object"
}
```

### `round.measured` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "cta": {
   "anyOf": [
    {
     "type": "number"
    },
    {
     "type": "null"
    }
   ],
   "description": "Clean test accuracy of the model the round made.",
   "title": "Cta"
  },
  "asr": {
   "anyOf": [
    {
     "type": "number"
    },
    {
     "type": "null"
    }
   ],
   "description": "Attack success rate of the model the round made.",
   "title": "Asr"
  }
 },
 "required": [
  "cta",
  "asr"
 ],
 "title": "RoundMeasured",
 "type": "object"
}
```

### `results.updated` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "results_file": {
   "description": "Relative to RUNS_DIR.",
   "title": "Results File",
   "type": "string"
  }
 },
 "required": [
  "results_file"
 ],
 "title": "ResultsUpdated",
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

### `chain.round.updated` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "run_id": {
   "title": "Run Id",
   "type": "string"
  },
  "round_id": {
   "title": "Round Id",
   "type": "string"
  },
  "phase": {
   "description": "commit | reveal | verifying | finalized, or the bridge's status before the round is on the chain: queued | failed",
   "title": "Phase",
   "type": "string"
  }
 },
 "required": [
  "run_id",
  "round_id",
  "phase"
 ],
 "title": "ChainRoundUpdated",
 "type": "object"
}
```

### `chain.slash.executed` payload

```json
{
 "additionalProperties": false,
 "properties": {
  "run_id": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "description": "Null for a round that no run here opened.",
   "title": "Run Id"
  },
  "round_id": {
   "anyOf": [
    {
     "type": "string"
    },
    {
     "type": "null"
    }
   ],
   "title": "Round Id"
  },
  "attackers": {
   "title": "Attackers",
   "type": "integer"
  },
  "burned": {
   "description": "In wei (10^-18 DLORA), as text.",
   "title": "Burned",
   "type": "string"
  },
  "redistributed": {
   "description": "In wei (10^-18 DLORA), as text.",
   "title": "Redistributed",
   "type": "string"
  }
 },
 "required": [
  "run_id",
  "round_id",
  "attackers",
  "burned",
  "redistributed"
 ],
 "title": "ChainSlashExecuted",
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

- 1.7.0 (2026-12-28): with several thousand rounds the tailer rests longer between two passes (ADR-029). No event changes.
- 1.6.0 (2026-12-24): the bridge's events: `chain.round.updated`, `chain.slash.executed`, and `chain.status.changed` is sent (P5-07).
- 1.5.1 (2026-12-24): no new events. A round whose nodes are still training and a live run (ADR-023) send none until the
  round is judged, so the pages that show them ask again every 2 s while one is active.
- 1.5.0 (2026-12-23): `round.measured`, so accuracy appears round by round while a run trains.
- 1.4.0 (2026-12-23): a request under way is never interrupted; an event is sent after the scan is dropped.
- 1.3.0 (2026-12-23): `round.aggregated` and `results.updated`; the tailer looks at the run folders again on every pass;
  the socket notices closed and slow clients; how the console stays current, with measured delays.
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
