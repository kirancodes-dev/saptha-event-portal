# The portal on Amazon (Lightsail)

This puts the whole portal on **one small Amazon Lightsail server** in your AWS
project: the portal, its PostgreSQL database and the https address. Pictures,
files and nightly backups go to a Lightsail storage bucket. For Google Cloud, see
[DEPLOY.md](DEPLOY.md).

## What it costs, and what is free

| What | Price a month (Mumbai) |
|---|---|
| Server with 2 GB memory, 60 GB disk, fixed address included | USD 12 |
| Storage bucket, 5 GB | USD 1 |

A new AWS project is on the **Free plan**: USD 100 of credits, and no charge can be
made. USD 13 a month is about USD 78 for six months, so the credits cover it.
The Free plan **ends after six months, or when the credits run out**. Then AWS
closes the project and the portal stops; the data is kept for 90 days and then
deleted, unless you upgrade to the Paid plan. So use it as a second copy to try
things on, or upgrade before you depend on it.

See what is left at any time:

```bash
aws freetier get-account-plan-state --region us-east-1 --profile saptha
```

**AWS Amplify can't run this portal.** Amplify runs Node.js only, and the portal is
written in Python.

## Before you start

1. The AWS CLI is on your computer and signed in. A sign-in lasts 12 hours:

   ```bash
   aws login --profile saptha
   ```

2. The version you want is on GitHub: the server gets the portal from there.
3. You have a way to send email: a **Brevo API key** and a sender address Brevo has
   verified, or a **Gmail address with an app password**.

## 1. Make the server

See the plan and the price first. This makes nothing:

```bash
deploy/aws/create.sh --plan
```

Then make it. It asks you to type `yes`:

```bash
deploy/aws/create.sh
```

It makes the server, the bucket and a fixed address, opens only the web ports, and
lets the server use the bucket without any access keys. Running it again is safe:
it makes only what is missing. The server gets ready by itself in about 5 minutes.

## 2. Start the portal

1. Open the link the last step printed and press **Connect using SSH**. A black
   window opens; that is the server.
2. Type:

   ```bash
   sudo saptha setup
   ```

3. Answer its questions:
   - **Web address:** press Enter for the free one (it looks like
     `https://203-0-113-7.sslip.io`), or type your own domain if its DNS already
     points to the server.
   - **Your email address:** you become the Super Admin.
   - **Email:** the Brevo key and sender, or Gmail and its app password.
   - **Super Admin password:** typed twice at the end; it is never written to a file.

It builds the portal (about 5 minutes the first time), makes the database, and
prints the address and **two keys**. Save both in your password manager now:

- `MASTER_SECRET_KEY`, the master key: the Super Admin sign-in asks for it.
- `SECRET_KEY`: phone numbers and other private details, tickets and certificates
  are locked with it. It is only on this server, so without your copy a backup
  can't be read in full if the server is lost.

Then check it: open the address, sign in as Super Admin, and open
`/diag/email?to=<your address>`. The test email must arrive.

The free address comes from [sslip.io](https://sslip.io), a public service that
turns a name with an IP address in it into that address. It is fine for trying the
portal. For real events use your own domain: point its DNS `A` record at the
server's address and run `sudo saptha setup` again.

## Looking after it

All of these are typed on the server.

| To | Type |
|---|---|
| See if it is running, its version and the last backup | `sudo saptha status` |
| Get the newest version from GitHub | `sudo saptha update` |
| Get another branch, or go back to an earlier version | `sudo saptha update <branch or commit>` |
| Change one setting, for example the Gemini key | `sudo saptha set GEMINI_API_KEY` |
| Give the Super Admin a new password, when it is lost | `sudo saptha admin` |
| Show the two keys again | `sudo saptha keys` |
| Save the database now | `sudo saptha backup` |
| List the saved databases | `sudo saptha backups` |
| Go back to a saved database | `sudo saptha restore latest` |
| See what the portal is saying | `sudo saptha logs` |
| Close the portal, and open it again | `sudo saptha stop`, `sudo saptha start` |
| Show every page at the public website's address, or stop that | `sudo saptha website <address>`, `sudo saptha website off` (see "Every page at the website's address") |
| Bring the real portal here from Google Cloud | `sudo saptha move-in` (see "Moving the real portal here") |

- An update saves the database first, and the running version keeps answering while
  the new one is built.
- Going back to an earlier version doesn't undo database changes; see "Database
  migrations" in [DEPLOY.md](DEPLOY.md).
- The scheduled jobs (reminders, closing registration, retries) and the backup at
  2 am run by themselves. 14 days of backups are kept, in the bucket's `backups/`
  folder, which is private.
- A restore goes into a new database and keeps the one before it.
- Every other setting in "Settings" in [DEPLOY.md](DEPLOY.md) can be changed with
  `sudo saptha set NAME`.

## Every page at the website's address

People open the portal at the public website's address (`saptha-events.pages.dev`) and
stay there. Cloudflare passes each request on to this server, which does all the work;
nothing is kept at Cloudflare.

In this order:

1. On this server: `sudo saptha update`. Nothing changes for visitors yet.
2. On this server: `sudo saptha website saptha-events.pages.dev`. Links in emails and QR
   codes now lead to the website.
3. At once, publish the website made with `python3 build.py --production --every-page
   --links --zip` (step 6 in [public-site/README.md](../public-site/README.md)).

- **This server's own address keeps working**, for everyone, with the same accounts. Use
  it if Cloudflare has a problem.
- **Only our website is believed.** The front door (`Caddyfile`) accepts a request as the
  website's only from Cloudflare's own network and with the website's name on it, which
  Cloudflare writes itself. Then the portal knows the visitor's real address, so sign-in
  limits count per visitor. If Cloudflare adds networks
  (<https://www.cloudflare.com/ips/>), add them there; until then such visitors are sent
  to the same page at this server's address.
- **100,000 requests a day are free** at Cloudflare. Live scores don't count: they come
  straight from this server. Pictures and scripts count once per visitor, then stay on
  their phone until they change. If the limit is ever reached, visitors land on the same
  page at this server's address until 5:30 am.
- People signed in at the old address sign in once more at the new one.

**To go back:** at Cloudflare, **Deployments** → the version before → **Rollback to this
deployment**; then `sudo saptha website off`.

## Moving the real portal here

Done for this portal on 2026-12-23; the old Google project was deleted the day
after, so there is no old portal to go back to. The steps stay for the next one.

Two windows work together: the Amazon server's terminal, and Google Cloud Shell
(<https://shell.cloud.google.com>), where you are signed in already. Neither shows
a password or key: the settings, the database and the files go straight from one
to the other over https.

**First a practice.** Nothing at Google Cloud changes, and people keep using the portal.

1. In the Amazon server's terminal:

   ```bash
   sudo saptha move-in
   ```

   A new server first builds the portal (about 5 minutes; `setup` is not needed).
   Then it shows an **address** and a **code**. Leave the window open.
2. In Google Cloud Shell:

   ```bash
   git clone --depth 1 -b claude/portal-refresh https://github.com/kirancodes-dev/saptha-event-portal.git leaving && cd leaving
   ```

   ```bash
   bash deploy/aws/leave-google.sh check
   ```

   This reads everything once and sends nothing. If it says **Everything could be
   read**, go on:

   ```bash
   bash deploy/aws/leave-google.sh practice
   ```

   It reads the settings first, then asks for the address and the code. Type them.
3. Open the address it shows and sign in as always. A line at the top of every page
   says **Practice copy**: it has everyone's real data but sends no email, takes no
   payment and runs no reminders. Try the league, a ticket, a certificate.

The pictures and files go first, which takes most of the time, then the database. The
last lines say how long the portal would be closed in the real move.

**Then the real move**, at a quiet hour. Do the same two steps, with this in Cloud Shell:

```bash
bash deploy/aws/leave-google.sh move
```

It gets a "we are moving" page ready and tests it, then copies and sends the pictures
and files while the portal is still open. That can take 45 minutes; leave both windows
open. Then it asks for a **yes**, and only then closes the old portal, moves the database
and the files that are new since, and sends every visitor of the old address to the same
page of the new one. Every file must arrive as it was, and every table must hold as many
records as before. If any step fails, the old portal opens again by itself, as it was.

Both computers need the same version of these commands. If one says the other has an
older one, type `sudo saptha update claude/portal-refresh` on the Amazon server and
`git pull` in Cloud Shell's `leaving` folder, and start again.

To go back later:

```bash
bash deploy/aws/leave-google.sh back
```

What people did in the new portal since the move is not in the old one, so go back
within the first hour or not at all. Close the new one too: `sudo saptha stop`
(`sudo saptha start` opens it again).

After the move:

- Sign-ins, tickets, QR codes and certificates keep working: the keys move too.
- The old address only sends visitors on. **Links in emails already sent and QR codes
  already printed use it, so they stop working when Google Cloud is closed.** Keep it
  until the events they belong to are over.
- The first backup on Amazon is made at once. Keep the old database at Google Cloud
  until you have seen a backup of your own restored.

## Stopping it

Stopping the server in Lightsail does not stop its price; deleting it does. This
**deletes the portal and its database for good**; the bucket, with the backups, is
the last line:

```bash
aws lightsail delete-instance --instance-name saptha-portal --region ap-south-1 --profile saptha
```

```bash
aws lightsail release-static-ip --static-ip-name saptha-portal-ip --region ap-south-1 --profile saptha
```

```bash
aws lightsail delete-bucket --bucket-name <the bucket's name> --force-delete --region ap-south-1 --profile saptha
```
