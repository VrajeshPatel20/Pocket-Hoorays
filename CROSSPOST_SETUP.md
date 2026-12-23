# Pocket Hoorays: Instagram + YouTube

The cross-platform workflow is separate from the old animation pipeline. It consumes one approved, checksum-locked vertical MP4 and platform-specific metadata. The first pilot is the already published career Reel, so only YouTube receives a private upload. No schedule, public YouTube release or paid video generation is enabled by default.

## 1. Google Cloud

1. Go to https://console.cloud.google.com/ and create/select a Pocket Hoorays project.
2. Enable **YouTube Data API v3** in APIs & Services > Library.
3. In Google Auth Platform, configure Branding, Audience (External; add your own Google account as a test user if in Testing), and Data Access.
4. Create an OAuth client under Clients, type **Desktop app**. Download its JSON outside the repository. Do not commit it.
5. On your Mac, from the updated repository, with GitHub CLI installed and authenticated:

```bash
gh auth login
python3 -m venv ~/.venvs/pocket-hoorays-oauth
source ~/.venvs/pocket-hoorays-oauth/bin/activate
pip install google-auth-oauthlib requests
python tools/authorize_youtube.py ~/Downloads/client_secret.json
```

Use the real downloaded file name. Choose the Google account and the **Pocket Hoorays** channel during Google authorization. The helper verifies @PocketHooray before writing the three GitHub secrets via stdin. The API may require additional consent configuration or verification. Never paste credentials in chat, commit them, or give them to third-party token sites.

Optional after initial success: run the helper with `--comments` to grant the broader YouTube permission required for a top-level CTA comment; the default does not request it. External OAuth apps in Testing usually issue refresh tokens that expire after seven days. Move to an appropriate production consent configuration and obtain fresh consent for durable use; this is distinct from the YouTube API compliance audit.

## 2. GitHub settings

Repository: https://github.com/VrajeshPatel20/Pocket-Hoorays

Existing Instagram secrets: IG_ACCESS_TOKEN, IG_USER_ID. Existing variable IG_USERNAME must be pockethooray. Retain the verified API version and login mode.
New YouTube secrets (written by the helper): YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN.
New YouTube variable (written by helper): YOUTUBE_CHANNEL_ID.

Set the secret CROSSPOST_VIDEO_URL to a current signed HTTPS download URL for the *exact* approved HeyGen video; the older APPROVED_REEL_URL secret is used as a fallback. Expired links must be refreshed for the same asset. The URL and credentials are not logged. A SHA-256 mismatch stops the workflow.
Add an Instagram link to the YouTube channel profile in YouTube Studio. Shorts description and comment URLs are not clickable; use the handle and the profile link CTA.

## 3. Safe first test

1. Actions > Pocket Hoorays Cross-Platform Studio > Run workflow. Leave manifest as career-pilot.
2. Run mode **preview** (no network, prints title and captions).
3. Run **verify** (read-only checks both destination accounts).
4. Create repository variable YOUTUBE_UPLOAD_ENABLED = true. Leave CROSSPOST_ENABLED, YOUTUBE_PUBLIC_APPROVED and YOUTUBE_COMMENTS_ENABLED unset/false.
5. Run **youtube-private**. Inspect the private Short in YouTube Studio. The already-live Instagram Reel is not republished. A pending write deliberately locks future uploads until reconciled; never delete a pending receipt simply to force a retry.
6. Review video, sound, labeling, caption and cover. The media gate checks vertical H.264/AAC, stream timing, corruption, silence and prolonged near-static freezes, not lip-sync quality or viewer engagement. A failed gate requires revision and a newly approved file; there is no automatic regeneration or paid retry.

## 4. Public and recurring posting (not enabled)

Videos uploaded from newer unaudited YouTube API projects are restricted to private visibility. Request the API compliance audit and verify that public upload is permitted. After review enable YOUTUBE_PUBLIC_APPROVED=true and CROSSPOST_ENABLED=true explicitly. Run both with the same approved manifest to make the existing private video public (not upload it twice), then publish Instagram only if there is no previous receipt. Existing pilot Reel cannot be reuploaded through this workflow. Optional YOUTUBE_COMMENTS_ENABLED=true requires the additional consent from step 1. You can pin the CTA comment manually in Studio.

For a new video create a uniquely named manifest in content/crosspost with exact SHA-256, human approval, independent agent review note, platform text, and AI disclosure. `shasum -a 256 video.mp4` gets the checksum. Each approved asset has separate per-platform receipts in state/crosspost; public repository receipts contain IDs only. Use the same manifest and source for retries. If one platform succeeds and the other fails, reconcile any pending receipts before continuing. Never publish an asset without authorization.

Three daily posts are the eventual target, not an active schedule. The reusable workflow allows a future approved content queue to invoke it. A reliable queue, AI presenter generation API and review/approval stage still need integration and budget validation before recurring publishing is activated. Existing manual Instagram workflow remains unchanged. GitHub standard public hosted runners and YouTube Data API have free usage subject to their policies and quotas; video generation is separate.

Official documentation:
- https://developers.google.com/youtube/v3/docs/videos/insert
- https://developers.google.com/youtube/v3/guides/uploading_a_video
- https://developers.google.com/identity/protocols/oauth2/native-app
- https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
