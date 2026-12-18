# ePulse with Docker

The server at 10.227.56.22 runs ePulse as a systemd service (see `deploy/install.sh`). These files are a second way to
run the same application, for IT, on any machine with Docker and Docker Compose.

## What is in the box

- `Dockerfile`: builds the screens with Node 20, then one image with Python 3.11 that serves them and the API on
  port 5113. It runs as an unprivileged user and applies database changes each time it starts.
- `docker-compose.yml`: ePulse plus its own PostgreSQL 16, with the data in the volume `epulse-db`.
- `deploy/docker.env.example`: the settings to fill in.

## Start

```bash
cp deploy/docker.env.example .env
```

Fill in `SECRET_KEY` (for example the output of `openssl rand -hex 32`) and `DB_PASSWORD` in `.env`. Then:

```bash
docker compose up -d --build
```

```bash
docker compose exec web python -m app.users add admin "Full Name" name@shso.org.cy --roles admin
```

The last command asks for a password twice and creates the first administrator. ePulse then answers at
`http://<machine>:8085`. Keys for Google, Meta, mail and the assistant are typed on the Data sources screen, as on the
server.

## Behind a proxy

The build downloads packages from Debian, PyPI and npm. Where the machine reaches the internet through a proxy:

```bash
docker compose build --build-arg HTTP_PROXY=http://proxy:port --build-arg HTTPS_PROXY=http://proxy:port
```

If Docker Hub is not reachable, set `NODE_IMAGE`, `PYTHON_IMAGE` and `POSTGRES_IMAGE` in `.env` to the same images on
a registry that is, for example `mirror.gcr.io/library/python:3.11-slim`.

## Moving the data from the current server

On the server (the owner runs it; it only reads):

```bash
sudo -u epulse bash -c 'set -a; . /etc/epulse/epulse.env; set +a; pg_dump "${DATABASE_URL/+psycopg/}" --format=custom --file=/tmp/epulse.dump'
```

On the Docker machine, with the stack running:

```bash
docker compose exec -T db pg_restore -U epulse -d epulse --clean --if-exists --no-owner < epulse.dump
```

Use the same `SECRET_KEY` as `/etc/epulse/epulse.env` on the server. Saved keys are encrypted with it, and with a
different value they have to be typed again.

## Not in the box

- HTTPS: put a reverse proxy with the certificate in front and set `COOKIE_SECURE=1` and `PUBLIC_URL`.
- The nightly run (`python -m app.sync`) and the backup. On the server these are systemd timers. With Docker, schedule
  `docker compose exec -T web python -m app.sync` on the host.

## What was tested

On 18/12/2026, in the build environment: the image builds; ePulse starts in production mode against PostgreSQL 16;
database changes apply; an administrator is added; sign-in works; a monthly Google Analytics file loads; the data
survives a restart. Not tested there: the step that installs the Debian font packages (the build environment could not
reach Debian's servers), so the first build on SHSO's network is the first time that line runs.
