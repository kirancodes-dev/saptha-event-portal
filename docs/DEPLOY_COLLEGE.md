# The portal on the college's own server

This runs the whole portal on **one Linux server that the college gives us**: the
website, its PostgreSQL database, Redis, one background worker and one scheduler.
The college's web server (or a tunnel) stands in front of it and gives it its
https address. For Google Cloud see [DEPLOY.md](DEPLOY.md), for Amazon
[DEPLOY_AWS.md](DEPLOY_AWS.md).

**What has been checked:** the files are read and checked by automatic tests, and the
background worker was tried with a real database. The containers themselves have
**not** been started yet, because there is no server. Do every step on a test copy first.

## What the college must give

| What | Why |
|---|---|
| A Linux server (64-bit Intel or AMD), 2 processors, 4 GB memory, 60 GB disk | The portal, database and worker run on it. 8 GB is better on a busy event day. |
| Docker Engine with the Compose plugin | It runs the containers. |
| Someone who can sign in as an administrator, and a name to call on event days | To install, update and restart it. |
| Outgoing https (port 443) and mail (port 587 or 465) | Email, pictures, payments. |
| An https address for the portal, and a second one for the test copy | People open it, and every emailed link is built from it. |
| A second place for backups, not on this server | If the server is lost, so is everything on it. |

It also needs storage for pictures and certificates: Amazon S3, or a service that
works the same way. The portal refuses to keep them on the server's own disk. Posters
and gallery pictures are saved as public files one by one, so the bucket must
**allow public files by ACL**, while everything else in it stays private.
**Cloudflare R2 can't do that**: using it needs a change in the portal first.

## Setting up the test copy

Everything is typed on the server, in the folder with the portal's code.

1. **Get the reviewed version** of the code, and note its first characters:

   ```bash
   git rev-parse --short HEAD
   ```

2. **Make the settings file outside the code folder**, readable only by the people
   who run the portal:

   ```bash
   sudo install -d -m 750 -g docker /etc/saptha
   ```

   ```bash
   sudo install -m 640 -g docker deploy/college/settings.example /etc/saptha/stage.env
   ```

   Fill it in with `sudo nano /etc/saptha/stage.env`. Make each secret with
   `openssl rand -hex 32`, and save `SECRET_KEY` and `MASTER_SECRET_KEY` in a password
   manager: without `SECRET_KEY` a backup can't be read in full. Use invented people
   and a mail-testing inbox here, never real students.

3. **Make a short name** for the long command, so each copy is always used with its
   own settings:

   ```bash
   alias stage='docker compose --env-file /etc/saptha/stage.env -p saptha-stage -f deploy/college/compose.portal.yml'
   ```

4. **Check the settings.** This prints nothing when all is well, and names what is
   missing otherwise. Never leave out `--quiet`: without it the passwords are shown.

   ```bash
   stage config --quiet
   ```

5. **Build this version, start the database, and make its tables:**

   ```bash
   stage build web
   ```

   ```bash
   stage up -d db redis
   ```

   ```bash
   stage run --rm web alembic upgrade head
   ```

6. **Start the portal:**

   ```bash
   stage up -d web worker beat
   ```

7. **Make the first Super Admin.** Type the password when asked; it isn't shown and
   isn't saved in a file. Use 12 or more characters with capital and small letters, a
   number and a sign:

   ```bash
   read -rp "Super Admin email: " SUPER_ADMIN_EMAIL; read -rsp "Password: " SUPER_ADMIN_PASS; export SUPER_ADMIN_EMAIL SUPER_ADMIN_PASS; echo
   ```

   ```bash
   stage run --rm -e SUPER_ADMIN_EMAIL -e SUPER_ADMIN_PASS web python init_superadmin.py --i-know-this-is-production; unset SUPER_ADMIN_PASS
   ```

## The https address in front of it

The portal listens only on the server itself, on `127.0.0.1` and the `PORTAL_PORT` of its
settings file (8081 for the test copy). The college's web server passes visitors on. It must:

| It must | Why |
|---|---|
| Answer only for the portal's own name | Any other name should get nothing. |
| **Replace** `X-Forwarded-For` with the visitor's address | The portal limits sign-in tries by it; a visitor must not be able to choose it. |
| **Replace** `X-Forwarded-Proto` with `https` | Otherwise the portal sends people round in a circle to https. |
| Pass on the visitor's `Host` | Links on pages are built from it. |
| Send answers on as they come | Live scores arrive as a stream. |

With nginx:

```nginx
server {
    listen 443 ssl;
    server_name portal.example.edu;            # the portal's own name
    ssl_certificate     /etc/ssl/portal.crt;
    ssl_certificate_key /etc/ssl/portal.key;
    client_max_body_size 32m;
    location / {
        proxy_pass http://127.0.0.1:8081;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
        proxy_buffering off;
    }
}
server {
    listen 443 ssl default_server;
    ssl_reject_handshake on;                   # any other name
}
```

If a Cloudflare Tunnel is used instead, it connects from the server to the same local
address, no port is opened to the internet, and its hostname must be only the portal's.
Then `$remote_addr` above doesn't apply: check in step 3 below that the address in the
log is the visitor's own.

## Checking it

1. All five are running, and `web`, `db` and `redis` say healthy:

   ```bash
   stage ps
   ```

2. Nothing but the web server can be reached from outside. The database and Redis show no
   port at all, and the portal shows `127.0.0.1` in front of its port, in the list above.
3. Open the https address. The log shows your own address, not the server's:

   ```bash
   stage logs --tail 20 web
   ```

4. The worker does a harmless job. It counts the day's totals and prints them; then the
   worker's log says `succeeded`:

   ```bash
   stage exec web python -c "import app; from tasks.analytics_tasks import daily_rollup; print(daily_rollup.delay().get(timeout=60))"
   ```

   ```bash
   stage logs --tail 20 worker
   ```

5. There is one scheduler, and it sends each job once. After ten past the hour this shows
   one `follow-ups` line for that hour:

   ```bash
   stage logs --since 2h beat
   ```

6. Go through one whole event with invented people: register, get the email, scan the
   ticket, publish the results, issue a certificate, and open it from its QR code.
7. Restart the server. Everything comes back by itself.

## The real copy

Do the same with its own settings file (`/etc/saptha/portal.env`, port 8080, **new**
secrets, its own bucket) and its own name:

```bash
alias portal='docker compose --env-file /etc/saptha/portal.env -p saptha-portal -f deploy/college/compose.portal.yml'
```

The two share no database, network or storage. A new copy starts empty.

**Only one live portal may run the scheduled jobs.** The worker and scheduler here do all
of them. If this copy takes over from the Google one, first stop the Google one's
scheduled jobs (Cloud Scheduler, or the "Scheduled jobs" workflow on GitHub), or
people get every reminder twice. Moving the real data needs its own plan and a quiet
day: "Moving the real portal here" in [DEPLOY_AWS.md](DEPLOY_AWS.md) lists what has to
come along, and the same is true here.

## Backups

Every night, from the server's own timer, and copied to the second place:

```bash
portal exec -T db pg_dump -U saptha -Fc saptha > saptha-$(date +%F).dump
```

It holds personal details: keep it where only the people who run the portal can read it.
Once before the first event, and once a term, check that a backup really opens, in a
database beside the real one:

```bash
portal exec db createdb -U saptha restore_test
```

```bash
portal exec -T db pg_restore -U saptha -d restore_test --no-owner < saptha-2027-01-01.dump
```

## A new version, and going back

1. Save the database (above), and write down the current `PORTAL_VERSION`.
2. Get the new code, put its version in `PORTAL_VERSION`, then:

   ```bash
   portal build web
   ```

   ```bash
   portal run --rm web alembic upgrade head
   ```

   ```bash
   portal up -d web worker beat
   ```

**To go back,** put the earlier version in `PORTAL_VERSION` again and run the last
command. Its image is still on the server, so keep the last two. If the newer version had
changed the database, the older one refuses to start and says so: then the database saved
in step 1 has to be put back as well, and what people did since is lost. So update between
events, never during one.

Stopping the portal (`portal stop`) keeps its data. `portal down -v` **deletes the
database for good**: never type it.

## On the day of the first event

- An hour before: `portal ps`, one test registration, one test scan.
- During: `portal logs -f web worker`, and the free memory and disk of the server.
- The Google copy stays untouched until this one has carried a whole event.
