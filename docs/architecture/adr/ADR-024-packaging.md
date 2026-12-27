---
title: "ADR-024: Container images, compose profiles and the web server"
status: accepted
owner: Shahbaz
version: 1.2.0
last_updated: 2026-12-27
applies_to: v1.0.0-rc.1
---

# ADR-024: Container images, compose profiles and the web server

**Status:** Accepted (FR-15; implementation plan P6-02 to P6-06 and P6-10; refinement Phase 5).

## Context

FR-15 asks for a service that one command starts and that an outside person installs without help.
The two documents that describe it do not agree. The implementation plan names nginx and a default
profile with PostgreSQL. The refinement prompt, which is newer, names Caddy and two profiles: one
for a single computer with SQLite and one for a server with PostgreSQL and HTTPS.

Three rules of the existing programs also limit the choice. Local mode has no accounts, so the API
refuses every address except loopback. Server mode refuses to start without real secrets. The
session cookie only travels to the console's own origin.

## Decision

1. **Two images.** `delora-shield-api` holds the Python programs: the API, the worker,
   `delora-admin` and the database commands. `delora-shield-web` holds the built console and the web
   server. A third, `delora-shield-chain`, holds Foundry and the compiled contracts and is used only
   by the local chain.
2. **Caddy** serves the console and is the TLS proxy. It makes its own certificate authority for a
   laboratory and gets a public certificate by itself for a public name, so nobody has to handle
   certificate files. The Content-Security-Policy is written once, in `config/csp.ts`; the image
   build turns it into the header that Caddy sends.
3. **Profiles.** `local`: one computer, SQLite, no accounts, `make up`. `server`: PostgreSQL,
   accounts, HTTPS, `make up-server`. `chain` and `observability` are added to one of them. The
   refinement prompt calls the first profile "demo"; it is named after `DELORA_MODE=local` instead,
   because it is the full product and not a demonstration of it.
4. **Local mode keeps its loopback rule.** The API and the web server share one network namespace,
   which a small idle container owns. The API listens on loopback inside it, only the web server can
   reach it, and the port is published on 127.0.0.1. The rule in the code stays as strict as it was.
5. **Migrations** run in their own container before the API and the worker of the server profile
   start. Two programs never migrate at the same time.
6. **The example scenario.** `make up` puts one preset ("Sybil ring 40%") in an empty Studio, not
   run. No result exists that the person did not start.
7. **Hardening.** No container runs as root, except PostgreSQL's own start-up. The root file system
   is read-only (not Prometheus: Compose has to write its token into it; not the local chain), all
   capabilities are dropped, base images are pinned by digest and get the security updates of the
   day they are built, and the build context is an allow-list, so a `.env` file can never enter an
   image. CI scans the images; what it accepts is in `.trivyignore.yaml`, with a reason and a last
   day.
8. **The images use the CPU build of torch**, like the lock file. TinyLlama needs CUDA and keeps its
   own way of installation (ADR-018, [COLAB](../../process/COLAB.md)).
9. **A run made in a container records its commit.** An image has no git repository, so the build
   writes the commit into it and the manifests read it from there (ADR-008).

## Consequences

- Docker and Caddy are new technologies. They are listed in
  [REQUIREMENTS](../../requirements/REQUIREMENTS.md#technologies) with FR-15.
- The first `make up` builds the images and downloads about 1 GB. Published images would remove that
  wait; the release workflow can publish them once the team asks for it.
- **Since 1.2.0** the workflow also has two statements signed for each image it publishes: from which commit it
  was built, and what is inside it (GitHub's artifact attestations). A tag on an image can be moved; a
  signature shows whether it still is what this project built. GitHub signs for public repositories only, so in a
  private one that job is left out.
- Sizes on 2026-12-24, on disk and to download: API and worker 2.7 GB and 591 MB (most of it torch), web
  103 MB and 27 MB, chain 1.1 GB and 308 MB.
- In use, right after the start on the development laptop: API 193 MB, worker 90 MB, PostgreSQL 32 MB, web
  12 MB of memory. A real training run needs more: DistilBERT and its data are loaded by the worker.
- **Since 1.1.0** the `chain` profile also starts the bridge (FR-11), in the image of the API and the worker:
  as `local-bridge` beside the local set-up and as `bridge` beside the server. It has no port. Compose knows two
  more profiles for that, `local-chain` and `server-chain`; `WITH=chain` picks the right one. The chain keeps
  its state in the volume `delora_chain`, so rounds and stakes survive a restart. Its accounts are the public
  ones of Anvil: this chain is for one laboratory and holds nothing of value.
- A browser and a node program must be told to trust the laboratory's certificate authority once.
  [INSTALL](../../../INSTALL.md) says how.

## Alternatives

- **nginx.** Works as well, but certificates have to be made, mounted and renewed by hand.
- **The API serves the console.** One container fewer, but the API would then need TLS, and an
  error in the console's files could stop the API.
- **Kubernetes.** Far more than one computer or one server needs.
- **Listening on 0.0.0.0 in local mode inside the container.** Would need a hole in the rule that a
  console without accounts is never reachable from another computer.

## Changelog

- 1.2.0 (2026-12-27): signed statements for published images (P6-05).
- 1.1.0 (2026-12-24): the bridge in containers, a chain that keeps its state (P5).
- 1.0.0 (2026-12-24): first version.
