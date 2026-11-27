# Instagram setup

You do steps 1–4 one time. After that, GitHub Actions renders and publishes the reels.

Meta changes its developer screens often, so the names below can be a little different.

## 1. Make the Instagram account a professional account

The Instagram API can only publish to **Business** or **Creator** accounts.

Instagram app → **Settings and activity** → **Account type and tools** →
**Switch to professional account** → pick **Creator** (or Business).

Use a separate account for the experiment, so a mistake cannot affect your personal account.

## 2. Make a Meta app and get a token

1. Go to <https://developers.facebook.com/apps> → **Create app**.
2. Pick the use case for managing messaging and content on **Instagram**.
3. In the app dashboard, open **Instagram → API setup with Instagram business login**.
4. Under **Generate access tokens**, click **Add account** and log in with the Instagram account from step 1.
5. Copy two values:
   - the **Instagram user ID** (a long number), and
   - the **access token**.

The app must ask for these permissions: `instagram_business_basic` and
`instagram_business_content_publish`. While the app is in development mode, it
works for accounts that have a role on the app (you). App Review is only
necessary if other people's accounts will use the app.

Check the token on your computer:

```bash
IG_USER_ID=... IG_ACCESS_TOKEN=... python -m reelmaker whoami
```

## 3. Add the secrets to GitHub

Repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Name | Value |
|---|---|
| `IG_USER_ID` | the Instagram user ID |
| `IG_ACCESS_TOKEN` | the access token |

## 4. Turn on GitHub Pages

Instagram downloads each video from a public URL. The workflow puts the MP4 on
GitHub Pages for this.

Repo → **Settings → Pages → Build and deployment → Source: GitHub Actions**.

(Free GitHub plans need a public repository for Pages. This repository is public.)

## 5. Post

**Review first (recommended):**
Actions → **instagram reels** → **Run workflow** → topic `next`, publish **off**.
Download the `reel` artifact, watch the video, and read the caption.

**Publish:** run it again with publish **on**. The job summary shows the Instagram link.

**Automatic:** Repo → Settings → Secrets and variables → Actions → **Variables** →
add `AUTO_PUBLISH` = `true`. Then the workflow publishes the next part every
Tuesday, Thursday and Saturday at 10:41 New York time. Delete the variable to stop.

The workflow never posts the same part two times: it reads the captions on the
account and skips parts that are already there.

## Keep the token alive

Long-lived tokens expire after 60 days. Before that, run:

```bash
IG_USER_ID=... IG_ACCESS_TOKEN=... python -m reelmaker refresh-token
```

and save the new token as the `IG_ACCESS_TOKEN` secret.

## Rules the bot follows

Meta permits publishing through the API. It does not permit automated likes,
follows or comments. This project only publishes your own reels. Reply to
comments yourself, or ask for a separate "reply to comments on my posts"
feature, which uses Meta's comment-moderation permission.

## Troubleshooting

| Error | Cause |
|---|---|
| `missing environment variables` | The secrets are not set (step 3). |
| `Content-Type 'text/html'` / `HTTP 404` | GitHub Pages is not on, or not deployed yet (step 4). |
| `container ... ERROR` | Instagram could not process the video. Check the job log for `status`. |
| error code 190 | The token expired. Make a new one (step 2) or refresh it. |
| error subcode 2207042 | The account hit its daily publishing limit. Try again tomorrow. |
