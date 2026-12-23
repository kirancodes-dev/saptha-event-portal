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
| Show the two keys again | `sudo saptha keys` |
| Save the database now | `sudo saptha backup` |
| List the saved databases | `sudo saptha backups` |
| Go back to a saved database | `sudo saptha restore latest` |
| See what the portal is saying | `sudo saptha logs` |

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

## Moving the real portal here

Don't run two copies of the same data: both would send every reminder, so people
would get each email twice. A new copy starts empty. To move for real, choose a
quiet day between events, then:

1. Stop the scheduled jobs on Google Cloud, and stop anyone changing things there.
2. Save its database with `scripts/backup_db.sh` ("Backups" in DEPLOY.md) and copy
   the file to the bucket's `backups/` folder.
3. On the server, give these the **old portal's values** with `sudo saptha set NAME`:
   `SECRET_KEY`, `MASTER_SECRET_KEY`, and `DATA_ENCRYPTION_KEY` and
   `CERT_SECRET_KEY` if the old portal has them. With another `SECRET_KEY`, phone
   numbers can't be read and tickets already sent don't scan. Then
   `sudo saptha restore <file name>`.
4. Copy the files from the old bucket to the new one. Pictures already shown in the
   portal keep their old addresses, so keep the old bucket.

Links in emails already sent, and the QR codes on certificates already printed,
point to the old address. Keep the old address answering, or use your own domain
for both.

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
