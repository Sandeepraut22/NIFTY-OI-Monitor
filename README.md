# NIFTY OI Monitor — GitHub starter

This project adapts the supplied Kotak Neo option-chain approach into a scheduled collector and a Streamlit dashboard.

## What it does
- NIFTY option chain only; nearest expiry; up to 40 strikes returned by the API.
- Displays ATM ± 8 strikes (17 strikes total).
- Shows CE/PE current OI, previous-day OI and day OI change.
- Appends a history row on each successful collector run. History sums day OI change over the 17 displayed strikes.
- Market-window check: weekdays 09:15–15:00 India time.

## Important limitations
- GitHub Actions is not an always-on server. Its 5-minute cron is best-effort and can be delayed or skipped; it is not suitable if exact 5-minute timing is essential.
- The workflow runs on UTC cron. `*/5 3-9 * * 1-5` covers 09:00–15:00 IST approximately; the Python market-window check filters runs to 09:15–15:00 IST. GitHub Actions may still run late.
- The dashboard updates from files committed to this repository. Use a **public repository only if you are comfortable making the OI data public**. Do not put credentials in the repository.
- Free Streamlit/GitHub availability and quotas can change. This is a no-paid-hosting attempt, not a guaranteed always-on free service.
- The collector uses the Consumer-Key-only NeoAPI initialization stated by the user. The SDK/API response must still be tested in GitHub Actions; the uploaded files do not prove that this constructor and option-chain call succeed in a fresh cloud runner.

## Setup
1. Create a GitHub repository and upload all files/folders in this project.
2. In GitHub: **Settings → Secrets and variables → Actions → New repository secret**. Name it `KOTAK_CONSUMER_KEY`; paste the key there. Never place it in code, README, screenshots or chat.
3. Open **Actions → NIFTY OI collection → Run workflow** for a first manual test.
4. Check the run log. If successful, it should commit `live_data.json` and `oi_history.csv`.
5. Deploy `app.py` on Streamlit Community Cloud, selecting this repository and `app.py` as the main file.
6. Open the Streamlit app URL on your mobile.

## If the workflow fails
Open the failed Actions run and copy only the error text (remove any keys/tokens). SDK version or response-format differences may need adjustment. Do not share credentials.

## Excel
The supplied Windows Excel automation script is separate. It uses Excel COM and therefore must run on a Windows PC with Excel installed; it cannot run inside GitHub Actions/Linux. A later local importer can be added to load the cloud CSV/JSON into Excel when your PC is on.
