# Information Technology — Daily World News Repository

An information repository and bot that collects **daily news from countries
around the world** — what is happening, the important stories, and the
surprising ones — and delivers a daily digest automatically, including by
email.

## தமிழ் சுருக்கம்

உலகத்தில் உள்ள அனைத்து நாடுகளிலும் தினந்தோறும் நிகழும் முக்கியமான மற்றும்
ஆச்சரியப்படுத்தக்கூடிய செய்திகளைத் தானாகவே சேகரித்து, தினசரி தொகுப்பாக
(digest) உருவாக்கி, மின்னஞ்சல் மூலம் அனுப்பும் செயலி / bot இது.
செய்திகள் பொது RSS feeds-இல் இருந்து தலைப்புகளும் இணைப்புகளும் மட்டுமே
எடுக்கப்படுகின்றன; முழு கட்டுரைகள் அல்ல.

## How it works

1. `news_bot.py` fetches public RSS feeds grouped by region
   (Global, Asia, Europe, Americas, Africa, Middle East, Oceania,
   Science & Technology). No API key is required.
2. Headlines are deduplicated and ranked with simple keyword/source
   scoring so important (elections, disasters, conflicts, economy…) and
   surprising (records, discoveries, rare events…) stories surface first.
3. A daily digest is written to `digests/YYYY-MM-DD.md` and `.html`,
   grouped by region with a "Top stories" section.
4. If email secrets are configured, the digest is emailed automatically.
   If they are missing, email is skipped with a notice (the run still
   succeeds and the digest is saved).
5. GitHub Actions (`.github/workflows/daily-news.yml`) runs the bot every
   day at **02:30 UTC = 08:00 IST**, uploads the digest as an artifact,
   and commits it back into `digests/`.

Sources are RSS headlines and short summaries with links to the original
articles — this project does not republish full articles.

## Run locally

```bash
python3 news_bot.py                 # writes digests/<today>.md/.html
python3 news_bot.py --email         # also emails if SMTP env vars are set
python3 news_bot.py --limit 5       # fewer headlines per region
```

Only the Python standard library is used; nothing to install.

## Email delivery setup (GitHub Secrets)

Add these under **Settings → Secrets and variables → Actions** in the
repository. Never commit secrets to this public repository.

| Secret | Meaning | Example |
| --- | --- | --- |
| `NEWS_EMAIL_TO` | Address that receives the daily digest | `you@example.com` |
| `SMTP_HOST` | SMTP server host | `smtp.gmail.com` |
| `SMTP_PORT` | SMTP port (STARTTLS) | `587` |
| `SMTP_USER` | SMTP login user | `you@example.com` |
| `SMTP_PASSWORD` | SMTP password / app password | *(secret)* |
| `SMTP_FROM` | From address (optional; defaults to `SMTP_USER`) | `you@example.com` |

For Gmail, create an **App Password** (Google Account → Security →
App passwords) and use it as `SMTP_PASSWORD`.

## Files

- `news_bot.py` — the bot (fetch, rank, digest, email)
- `.github/workflows/daily-news.yml` — daily schedule (08:00 IST)
- `digests/` — generated daily digests (`latest.md` is the newest)


## App (PWA)

Open `index.html` through GitHub Pages (or any static host) and install it
from the browser menu / install button. Files: `index.html`,
`manifest.webmanifest`, `service-worker.js`, `icon.svg`.

## News format

Only three English titles are used: **World News** (important world news
with country names), **Science News** (science, research and discoveries),
and **Study News** (education news). Displayed news content is in Tamil in
the app/email edition, with no blue links or URLs.
