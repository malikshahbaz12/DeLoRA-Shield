# Security policy

## Supported versions

DeLoRA-Shield is a research prototype under active development. Only the latest commit on `main`
receives security fixes; there are no released versions yet.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private vulnerability reporting on this
repository ("Security" tab, "Report a vulnerability") and include the affected component, steps
to reproduce and the impact you expect. If private reporting is not available, contact the
repository owner through their GitHub profile and ask for a private channel. A disclosure date is
agreed with the reporter once a fix is ready.

## Scope

In scope: the operations console (`delora-dashboard`), the API (`delora-api`), the job worker
(`delora-worker`), the node program (`delora-client`), the firewall engine (`delora-engine`) and the
containers (`deploy/`). The smart contracts under
`delora-contracts` are an unreviewed prototype and are not deployed anywhere; reports are welcome
but are not treated as vulnerabilities in a supported component.

## Deployment hardening

- The short way: the server set-up of [INSTALL.md](INSTALL.md). It has HTTPS, random secrets and
  accounts, and publishes ports 80 and 443 only. The points below are for an own set-up.
- Run the console in server mode (`DELORA_MODE=server`) behind an HTTPS reverse proxy, on one
  origin with the API. Local mode has no sign-in and only listens on loopback.
- Set `DELORA_SECRET_KEY` to a random value of 32 characters or more and replace the
  `CHANGE_ME` database password; server mode refuses to start otherwise.
- Create the first Admin with `delora-admin create-user`; there is no default account.
- Build the images again regularly (`git pull`, `make up-server`): they take the security updates of
  the day. `make scan-images`, `make scan-libraries` and `make scan-secrets` say what is known.

Known findings that are accepted, with the reasons:
[accepted risks](docs/security/THREAT_MODEL_CONSOLE.md#accepted-risks). What the firewall itself does not
stop: [LIMITATIONS](docs/LIMITATIONS.md).

Details: [docs/ops/CONFIGURATION.md](docs/ops/CONFIGURATION.md),
[threat model](docs/security/THREAT_MODEL_CONSOLE.md) (STRIDE and the OWASP ASVS Level 1
mapping), [ADR-016](docs/architecture/adr/ADR-016-accounts-and-sessions.md).
