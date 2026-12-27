# Hosting on Render and Supabase

Render runs the app and Supabase keeps its data. [`render.yaml`](../render.yaml) runs everything as one web service, and [`w2/site.py`](../w2/site.py) serves the built UI at `/` and the API under `/api`. Friends need one link and no shared Wi-Fi. `RUN_DEMO.cmd` still works as before and saves to a local file.

## Set up Supabase

1. Create a project in the [Supabase dashboard](https://supabase.com/dashboard). Singapore is closest to the Render server. The free plan allows two active projects.
2. Open **SQL Editor**, paste [`supabase/setup.sql`](../supabase/setup.sql) and run it.
3. Copy the project URL (`https://….supabase.co`) and, under **Settings > API Keys**, a **secret key** (`sb_secret_…`).

The secret key opens everything in that project. Paste it only into Render, never into chat, code or GitHub. Use a separate project, not one that holds another app's data.

## Deploy on Render

1. Push the branch to GitHub.
2. In the [Render dashboard](https://dashboard.render.com), choose **New > Blueprint**, connect the repository and pick the branch.
3. Fill in `SUPABASE_URL` and `SUPABASE_SECRET_KEY` when asked, check the plan shown, then apply it. The first build takes a few minutes.
4. Check that the log says `Saving to Supabase`.
5. Open the `onrender.com` address, sign up, create a group and share its invite link.

If the repository isn't listed, its owner may need to give Render access to it on GitHub. Render asks for the two values only the first time. Change them later under the service's **Environment** tab.

Later pushes don't deploy on their own. Use **Manual Deploy**. Someone using the app during a deploy may be asked to try their last action again.

## How data is saved

The app still runs on the hand-written structures in memory. Supabase replaces only the save file ([`w2/supabase.py`](../w2/supabase.py)):

- `hangout_state` has one row with the same JSON as the local file. Every change saves it before the app answers.
- `hangout_media` has one row per photo, voice message or file.

If a save fails, the change is undone and the app asks the person to try again. If two servers overlap during a deploy, the second one to save reloads first, so neither overwrites the other.

Without the two Supabase values the app saves to Render's own disk, which is **erased** whenever a free service restarts, redeploys or sleeps.

## Staying awake

A free Render service sleeps after 15 minutes without requests. `keep_awake` in `w2/site.py` visits the app every 5 minutes and also makes a small Supabase query, because free Supabase projects pause after about a week of low activity.

- If the app stops anyway, the next visitor waits about a minute.
- Staying on all month uses up to 744 of the 750 free hours each Render workspace gets, so don't run a second free service beside it.
- If Supabase does pause, resume the project in its dashboard, then restart the Render service.

## Before sharing the link

- Anyone with the address can sign up, and signed-in people can search all usernames. Share it only with friends.
- A forgotten password can't be reset, because the app has no email addresses.
- Keep it to one instance and one worker, because one running copy holds all the data in memory.

## Try the hosted setup on the laptop

```sh
cd frontend && npm run build && cd ..
python -m uvicorn --factory w2.site:create_site --port 10000
```
