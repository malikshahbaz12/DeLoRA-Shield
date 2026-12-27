# Installing DeLoRA-Shield

This guide takes you from an empty computer to a working console. Choose one way:

| You want | Way | Sign-in | Database |
|---|---|---|---|
| to use it alone, on one computer | [One computer](#one-computer) | none; it answers only to this computer | SQLite |
| to share it with a team, or let nodes on other computers join | [A server for a team](#a-server-for-a-team) | accounts with roles, HTTPS | PostgreSQL |
| to change its code | [ENVIRONMENT](docs/process/ENVIRONMENT.md) | none | SQLite |
| to train TinyLlama on an NVIDIA GPU | [COLAB, the lab PC part](docs/process/COLAB.md) | none | none |

The first two run in containers. How they are built and why: [ADR-024](docs/architecture/adr/ADR-024-packaging.md).

## What you need

- Ubuntu 22.04 or newer, or another 64-bit Intel/AMD Linux. On Windows: Ubuntu under WSL2, or Docker
  Desktop.
- [Docker Engine](https://docs.docker.com/engine/install/) 25 or newer with the Compose plugin 2.24 or
  newer. Check with `docker version` and `docker compose version`.
- `git` and `make` (`sudo apt install git make`). Without `make`, use the
  [plain Docker commands](#without-make).
- 8 GB of memory and 15 GB of free disk space.
- An internet connection for the first start. Real training also downloads DistilBERT and AG News
  (about 300 MB) once.

Your user must be allowed to use Docker: `docker run --rm hello-world` has to work without `sudo`. If it
does not, run `sudo usermod -aG docker "$USER"` and sign in again. Members of that group can do
everything on the computer, so add only people who may.

## One computer

```bash
git clone https://github.com/malikshahbaz12/DeLoRA-Shield.git
cd DeLoRA-Shield
make up
```

Open <http://localhost:8080>. The first `make up` builds the images; the next ones start in seconds.

**Your first round.** Open **Studio**. It holds one scenario, "Sybil ring 40% (fast preview)": 20 nodes, 8 of
them attackers. Open it, press **Start session**, then **Run to end**. The firewall's verdicts appear on
every page. A fast preview uses made-up updates and says so everywhere. For real training, choose a preset
in the Studio's gallery: every node then trains a DistilBERT adapter on AG News, which takes minutes per
round on a CPU.

More to try, step by step: the [user guide](docs/ops/USER_GUIDE.md).

| Setting, before `make up` | Meaning |
|---|---|
| `DELORA_PORT=8090` | another port, when 8080 is taken |
| `DELORA_RUNS_PATH="$PWD/runs" DELORA_UID=$(id -u)` | show and continue the runs that are already in the project's `runs` folder; new files belong to you |
| `DELORA_LIVE_ENABLED=1` | open the **Live nodes** page for nodes on this computer ([LIVE_NODES](docs/ops/LIVE_NODES.md)) |
| `DELORA_WORKER_CONCURRENCY=2` | run two jobs at the same time |

Write one in front of the command (`DELORA_PORT=8090 make up`) or put it into the file `deploy/.env`.

`make down` stops everything and keeps the data. `make logs` shows what the programs report.

## A server for a team

1. **Choose the name** people will type, for example `shield.example.org`. An address such as
   `192.168.1.20` works too. Ports 80 and 443 must be free.
2. **Make the settings file.** It gets new random secrets. They are not shown, and the file stays on this
   computer.

   ```bash
   make server-env SITE=shield.example.org
   ```

   For a public name that points to this server, add `TLS=you@example.org`: the web server then gets a
   public certificate from Let's Encrypt and renews it. Without it, the web server makes its own
   certificates, which suits a laboratory (step 5).
3. **Start it.**

   ```bash
   make up-server
   ```

4. **Create the first Admin.** There is no account and no password until you do. The command asks for the
   password twice (12 characters or more).

   ```bash
   docker compose -f deploy/compose.yml --profile server exec api delora-admin create-user --username alice --role admin
   ```

   Sign in at `https://shield.example.org`. The console first asks an Admin to set up a **second factor**: type
   the key it shows into an authenticator app on your phone, enter the six digits, and keep the ten recovery
   codes on paper. Then add the others under **Users**. Who has to have a second factor is
   `DELORA_REQUIRE_SECOND_FACTOR` in `deploy/.env` (`none`, `admin` or `all`).
5. **Trust the certificate** (only without a public one). Browsers warn until they know the authority of
   your server. Copy its certificate and give it to every person and every node:

   ```bash
   docker compose -f deploy/compose.yml --profile server cp web:/data/caddy/pki/authorities/local/root.crt delora-root.crt
   ```

   | Where | How |
   |---|---|
   | Ubuntu | `sudo cp delora-root.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates` |
   | Windows | double-click, **Install Certificate**, **Local Machine**, **Trusted Root Certification Authorities** |
   | Firefox | Settings, **View Certificates**, **Authorities**, **Import** |
   | A node program | `--ca-file delora-root.crt` |

   The file is public. The key behind it stays in the volume `delora_certificates`; whoever has that key
   can imitate your server, so treat the volume like the secrets.
6. **Let nodes join** (optional). Set `DELORA_LIVE_ENABLED=1` in `deploy/.env`, run `make up-server` again
   and follow [LIVE_NODES](docs/ops/LIVE_NODES.md).

This set-up and the one for one computer share the files of the runs and the downloaded model. They do not
share the database: accounts, Studio scenarios and Studio sessions stay where they were made. Use one of the
two at a time (`make down` stops both).

What the roles may do is in the [threat model](docs/security/THREAT_MODEL_CONSOLE.md). Every setting is in
[CONFIGURATION](docs/ops/CONFIGURATION.md#containers).

### Before other people use it

- `deploy/.env` belongs to you and is readable by you only (`ls -l deploy/.env` shows `-rw-------`).
- The firewall of the server lets in ports 80 and 443 and nothing else. No other port is published to the
  network.
- A backup runs every night and one has been restored as a trial ([BACKUP](docs/ops/BACKUP.md#in-containers)).
- Somebody reads the alerts, if you use monitoring.

## Add-ons

| Command | Adds | Where |
|---|---|---|
| `make up WITH=chain` | a local Anvil chain with the project's contracts, and the bridge that carries the verdicts to them | the page **Chain and ledger** |
| `make up-server WITH=observability` | Prometheus with alert rules, and Grafana | <http://localhost:3000> on the server, user `admin`, password `GRAFANA_PASSWORD` in `deploy/.env` |

Every round that finishes from then on is settled on the chain; both are kept when the containers stop. The
chain holds nothing of value, and its accounts are public ones. No policy in use today can Block a client, so a
real round closes without a slash. To see one, send generated rounds with attackers through the firewall and
the contracts; they are marked **Simulated** and count in no result:

```bash
docker compose -f deploy/compose.yml exec local-bridge delora-bridge rehearse     # on a server: bridge
```

How to run the bridge, and what to do when a round is stuck: [BRIDGE_RUNBOOK](docs/ops/BRIDGE_RUNBOOK.md).

## Upgrade

```bash
docker compose -f deploy/compose.yml --profile server exec api delora-admin backup     # 1. a backup first
git fetch && git checkout NEW_VERSION                                                    # 2. the new code
make up-server                                                                           # 3. build, migrate, restart
```

`make up-server` stops the old containers, brings the database up to date and starts the new ones. Running
rounds get 60 seconds to finish and can be resumed in the console. Afterwards the console's **System** page
shows the new version, and the revision of the database equals the one of the code. On one computer the same
steps work with `make up` and the service `local-api`.

A `deploy/.env` made before 2026-12-27 asks nobody for a second factor. To ask Admins for one, add the line
`DELORA_REQUIRE_SECOND_FACTOR=admin` to it and run `make up-server` again; each Admin then sets it up at the next
page they open.

## Go back to the old version

The database of a new version may have tables that the old one does not know. So first the database goes
back, then the code:

```bash
C="docker compose -f deploy/compose.yml --profile server"
$C stop api worker
$C run --rm --no-deps migrate python -m delora_api db downgrade OLD_REVISION
git checkout OLD_VERSION
make up-server
```

`OLD_REVISION` is the last migration of the old version: the highest number in
`delora-api/src/delora_api/db/migrations/versions/` at that version, for example `0003`. A downgrade drops
the tables that came later, with what is in them. When in doubt, restore the backup of step 1 instead
([BACKUP](docs/ops/BACKUP.md#in-containers)).

## Remove it

`make down` removes the containers and keeps the data. To delete the data as well, with all runs, accounts
and certificates: `docker compose -f deploy/compose.yml --profile "*" down --volumes`. This cannot be undone.

## Without make

```bash
docker compose -f deploy/compose.yml --profile local up --build --detach --wait
docker compose -f deploy/compose.yml --profile local exec -T local-api python first_scenario.py
```

With the chain and the bridge, the first command is:

```bash
DELORA_CHAIN_FILE=/srv/delora/chain/31337.json docker compose -f deploy/compose.yml \
  --profile local --profile chain --profile local-chain up --build --detach --wait
```

For a server, copy the container section of [.env.example](.env.example) to `deploy/.env`, replace every
`CHANGE_ME` by a long random value, and use `--profile server` in the first command. Manifests of runs then
do not name the code's commit unless you also set `DELORA_BUILD_COMMIT`.

## Ready-made images

**None are published yet**, so every way above builds the images on your computer. Once the team has published a
version, these lines in `deploy/.env` take it from GitHub instead:

```bash
DELORA_IMAGE_PREFIX=ghcr.io/OWNER/REPOSITORY
DELORA_VERSION=1.0.0-rc.1
DELORA_PULL_POLICY=missing
```

Then start without building: `docker compose -f deploy/compose.yml --profile server up --detach --wait`.

An image from a registry can be checked first, with GitHub's program `gh`. The first line answers whether the
project's own workflow built it, and from which commit; the second whether the list of its contents is the signed one.
Both need a published version, so nobody has tried them yet.

```bash
gh attestation verify oci://ghcr.io/OWNER/REPOSITORY-api:1.0.0-rc.1 --repo OWNER/REPOSITORY
gh attestation verify oci://ghcr.io/OWNER/REPOSITORY-api:1.0.0-rc.1 --repo OWNER/REPOSITORY \
  --predicate-type https://cyclonedx.org/bom
```

## When something is wrong

| What you see | Reason and remedy |
|---|---|
| `permission denied ... docker.sock` | your user may not use Docker yet; see [What you need](#what-you-need) |
| `port is already allocated` | another program has the port: choose one with `DELORA_PORT`, or `DELORA_HTTP_PORT` and `DELORA_HTTPS_PORT` on a server |
| `make up` ends with `unhealthy` | `make logs` says why. The API names the setting it does not accept |
| "This console answers on http://localhost only" | local mode does not answer to other names or computers. Use the server set-up for that |
| The browser warns about the certificate | step 5 of [the server](#a-server-for-a-team) |
| Let's Encrypt gives no certificate | the name must point to this server and ports 80 and 443 must be reachable from the internet |
| A real round stops at the start | the model could not be downloaded; check the connection of the server and run it again |
| **Chain and ledger** says **Waiting** under Bridge, or a round is stuck | [BRIDGE_RUNBOOK](docs/ops/BRIDGE_RUNBOOK.md) |
| "API not ready" or "No worker" in the console | [RUNBOOK](docs/ops/RUNBOOK.md#incidents) |
