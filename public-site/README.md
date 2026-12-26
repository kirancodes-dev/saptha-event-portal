# The public website

The whole portal at a short address of its own. People sign in, register, score and see
results at https://saptha-events.pages.dev and stay there; the Amazon server does the work.
Nothing is kept here: every request is passed on, and the answer is passed back.

- `pages/_worker_every_page.js` passes each request on and tells the server who asked. The
  server believes it only when it comes from Cloudflare with this website's name on it.
- **When the portal doesn't answer**, visitors get the plain page (`pages/index.html`) with a
  note at the top. So the address always shows something.
- **When the server doesn't know this website** (its setting is off), or the free limit of
  the day is used up, visitors land on the same page at the server's own address.
- Live scores come straight from the server, so a day of matches doesn't use up the limit.

The server has to know the website first: "Every page at the website's address" in
[docs/DEPLOY_AWS.md](../docs/DEPLOY_AWS.md).

**The smaller website**, made without `--every-page`, shows only the portal's home page here
(`pages/_worker.js`); every button leads on to the server's own address. It needs nothing on
the server. It is what this address showed on 2026-12-23 and 24.

**It is live** at https://saptha-events.pages.dev (Cloudflare, since 2026-12-23). A new
version takes its place at the same address, by step 6 below. AWS Amplify is another way.
Both are free for a page like this; use one, not both.

## Changing it

- The home page: change it in the portal (`templates/index.html`); this website follows by itself.
- The plain page: `pages/index.html` and `pages/404.html`. Its looks: `pages/site.css`.
- The portal's address: `settings.json`, and nowhere else.

Make it, from this folder:

```bash
python3 build.py --every-page --links --zip
```

The result is in `public/`, and the same files packed as one in `website-preview.zip`
(neither is edited by hand or committed). `--links` opens every portal link and names any
that is broken. Without `--production` the pages say they are a preview and ask search
engines to stay away; with it, the packed file is `website.zip`.

Look at the smaller website on your own computer at http://localhost:4180 (needs Node.js). It
shows the real portal's home page. (The every-page website leads on to the server from there,
which believes only Cloudflare; `tests/test_every_page.py` tries it with a portal of its own.)

```bash
node ../tests/website_host.mjs public 4180
```

The build stops, and keeps the last good folder, if a plain page has a form, a script, a link
to an unexpected site, or a file that doesn't belong. `tests/test_public_site.py` checks all of it.

## Publishing it on Cloudflare (the easiest)

Only with the owner's yes. Nothing to install, no card, no domain needed. Free: up to 100,000
requests a day. A visitor's first page costs about 30, because its pictures and scripts come
through too; each page after it costs one or two. Live scores cost none.

All six steps were done on 2026-12-23. **For a new version, only step 6 is needed.**

1. Sign in at https://dash.cloudflare.com.
2. Open https://dash.cloudflare.com/?to=/:account/pages/new/upload. (The menu's own
   **Create application** → **Upload your static files** makes a Worker, which gets a longer
   address with the account's name in it.)
3. Name: `saptha-events`, then **Create project**. The address is `saptha-events.pages.dev`.
4. Drop `website-preview.zip` and choose **Deploy site**. Anyone with the address can open it.
5. Check on a phone: the page, every button, signing in, and an address that doesn't exist
   (the portal's own "page not found").
6. **The real site,** and every new version, after the owner's yes: make it with
   `python3 build.py --production --every-page --links --zip`, open **Workers & Pages** →
   **saptha-events** → **Create deployment**, choose **Production**, drop `website.zip` and
   choose **Save and deploy**. To try a version first, choose **Preview** instead: it gets
   an address of its own, open to anyone who has it.

**To go back:** the project's **Deployments** → the three dots beside the version before →
**Rollback to this deployment**.

**A name of your own later:** the project's **Custom domains**. A name such as
`events.college.edu.in` needs one CNAME record from whoever runs the college's domain; the
university's nameservers are never changed for this.

Don't connect the GitHub code there (BLK-01).

## Or on AWS Amplify

**Amplify shows only the plain page**, not the portal: the workers run on Cloudflare.

Amplify Hosting, Gen 3, Basic plan: no monthly price, up to 1 million requests and 100 GB a
month. Past that, Amplify stops showing the site until the next month; it doesn't charge.

Only with the owner's yes. Sign in first with `aws login --profile saptha`, and send no
usage data with `export AWS_AMPLIFY_TELEMETRY=0`.

1. **Once:** make the app. This also makes a permission role in the AWS project.

   ```bash
   aws amplifygen3 create --name saptha-public --profile saptha
   ```

2. **A preview.** Anyone with its address can open it. Upload the finished folder; the
   code on GitHub is never connected:

   ```bash
   aws amplifygen3 deploy --env preview --prebuilt public --profile saptha
   ```

   On the address it prints, make the checks of step 5 above.

3. **The real site,** after a second yes:

   ```bash
   python3 build.py --production --links
   ```

   ```bash
   aws amplifygen3 deploy --env production --prebuilt public --profile saptha
   ```

**To go back** to the version before: `aws amplifygen3 rollback --env production --profile saptha`.

The portal doesn't depend on this site: if it is down or removed, the portal's own address
keeps working.
