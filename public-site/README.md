# The public website

The portal's own home page at an address of its own: the same page with today's events, the
same popup, the same menus. Every button leads on into the portal, where people sign in,
register and see results. Nothing is kept here: no sign-in, no personal details, no database.

- `pages/_worker.js` fetches the portal's home page, points its links at the portal and shows
  it. A copy is reused for 20 seconds, so many visitors cost the portal one request.
- **When the portal doesn't answer**, visitors get the plain page (`pages/index.html`) with a
  note at the top. So the address always shows something.
- Any other address (`/login`, `/events`, …) goes to the same page of the portal.

**It is live** at https://saptha-events.pages.dev (Cloudflare, since 2026-12-23). A new
version takes its place at the same address, by step 6 below. AWS Amplify is another way.
Both are free for a page like this; use one, not both.

## Changing it

- The home page: change it in the portal (`templates/index.html`); this website follows by itself.
- The plain page: `pages/index.html` and `pages/404.html`. Its looks: `pages/site.css`.
- The portal's address: `settings.json`, and nowhere else.

Make it, from this folder:

```bash
python3 build.py --links --zip
```

The result is in `public/`, and the same files packed as one in `website-preview.zip`
(neither is edited by hand or committed). `--links` opens every portal link and names any
that is broken. Without `--production` the pages say they are a preview and ask search
engines to stay away; with it, the packed file is `website.zip`.

Look at it on your own computer at http://localhost:4180 (needs Node.js). It shows the real
portal's home page:

```bash
node ../tests/website_host.mjs public 4180
```

The build stops, and keeps the last good folder, if a plain page has a form, a script, a link
to an unexpected site, or a file that doesn't belong. `tests/test_public_site.py` checks all of it.

## Publishing it on Cloudflare (the easiest)

Only with the owner's yes. Nothing to install, no card, no domain needed. Free: up to 100,000
page visits a day. Pictures, letters and the plain page's files don't count.

All six steps were done on 2026-12-23. **For a new version, only step 6 is needed.**

1. Sign in at https://dash.cloudflare.com.
2. Open https://dash.cloudflare.com/?to=/:account/pages/new/upload. (The menu's own
   **Create application** → **Upload your static files** makes a Worker, which gets a longer
   address with the account's name in it.)
3. Name: `saptha-events`, then **Create project**. The address is `saptha-events.pages.dev`.
4. Drop `website-preview.zip` and choose **Deploy site**. Anyone with the address can open it.
5. Check on a phone: the page, every button, and an address that doesn't exist (it should
   lead to the portal, which shows "page not found").
6. **The real site,** and every new version, after the owner's yes: make it with
   `python3 build.py --production --links --zip`, open **Workers & Pages** →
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

**Amplify shows only the plain page**, not the portal's home: `_worker.js` runs on Cloudflare.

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
