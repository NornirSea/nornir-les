# Windfield model reports and "model ready" emails – setup

When a Windfield model finishes, the run now makes a PDF report and saves it with the model
(`studio/orders/<id>/report.pdf`). The report shows under **My models** as a **Report** button. Then the run asks the
site to email the person who ordered, with the report attached and an **Open in Windfield** button.

The report works straight away. The email stays off until you complete the steps below. Until then, runs finish
normally and the log says "NOTIFY_TOKEN not set, no email sent".

## How it works
1. The publish step makes the report from the finished directions with `scripts/windfield_report.py --studio`.
   If the report fails for any reason, the maps are still published.
2. It calls `https://getnornir.com/api/windfield/notify` (`functions/api/windfield/notify.js`) with a shared secret.
3. The site marks the account order *done* (or *failed*), looks up the account's email address in Supabase and sends
   the email through Resend.
4. Each order is emailed once (`emailed_at`), even if the run calls twice.
5. A run where no direction finished sends a short "didn't finish" email instead.

Orders started from GitHub without an account (staff tests) get a report but no email.

## Your steps
1. **Resend account:** sign up at resend.com. The free plan sends 3,000 emails a month, 100 a day.
2. **Domain:** in Resend → Domains, add `getnornir.com`. Resend shows a few DNS records (SPF, DKIM, and optionally DMARC).
   Add them in Cloudflare → getnornir.com → DNS. Wait until Resend shows the domain as *Verified*.
   This lets the email come from `models@getnornir.com` without landing in spam.
3. **API key:** in Resend → API Keys, create a key with *Sending access*. Copy it (it starts `re_`).
4. **A shared secret:** make up a long random string (for example 40 letters and numbers). It lets the model run
   call the site.
5. **Site secrets:** Cloudflare → Workers & Pages → the getnornir project → Settings → Variables and secrets
   (Production). Add each as *Secret*, never in chat or in GitHub files:

   | Name | Value |
   |---|---|
   | `RESEND_API_KEY` | the `re_…` key from step 3 |
   | `NOTIFY_TOKEN` | the secret from step 4 |
   | `MAIL_FROM` (optional) | e.g. `Nornir Windfield <models@getnornir.com>` (this is the default) |

   `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` are the same ones as in PAYMENTS_SETUP.md. After adding the secrets,
   redeploy (any push does it).
6. **GitHub secret:** github.com/NornirSea/nornir-les → Settings → Secrets and variables → Actions → New repository
   secret. Name `NOTIFY_TOKEN`, with the same value as step 4.
7. **Database:** in Supabase → SQL editor, paste and run `supabase/reports.sql` once.
8. **Test:** order a small model while signed in. When it finishes, the email arrives with the report attached.
