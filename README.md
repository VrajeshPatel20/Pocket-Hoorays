# Pocket Hoorays

An automated, six-role studio for short, wholesome animated Instagram Reels. Two original felt-puppet characters, Berry and Pea, act out funny or uplifting micro-stories instead of displaying static motivational quotes.

## Pipeline

| Role | Independent responsibility |
| --- | --- |
| Performance Analyst | Reviews mature posts, measures likes and comments, and feeds theme preferences into the next cycle. |
| Content Strategist | Invents a new three-beat narrative, dialogue, hook, caption and theme. |
| AI Video Generator / Visual Director | Critiques story feasibility, chooses a stage and revises choreography; can veto. |
| Audio & Editing | Independently critiques and revises the dialogue; chooses music mood; can veto. |
| Quality Control | Validates originality, dialogue, rendered media, actual character movement and three sampled frames; independent vision review must score at least 80/100. |
| Automated Publisher | Deterministic verification, public transfer, Instagram upload and receipt handling via the official API; cannot bypass QC. |

Creative and review roles use separate Groq calls and prompts; the analyst uses independent model advice when mature performance data exists. Publisher intentionally uses deterministic logic, not AI judgment. Every role records reasons in `review.json` and live ledger. Any rejected review or service failure stops publishing. No metered fallback and no catch-up burst.

The renderer creates an original 12–24-second vertical animation with three adaptive four-to-eight-second beats (driven by the measured speech duration), two distinct voices, talking poses, jumps, expressive reactions, captions, music, and action sound accents. It uses a reusable character pose bank and four AI-generated settings, CPU rendering, and original synthesized music. It is **pose-based animation**, not a metered text-to-video generator, full limb articulation or phoneme-accurate lip sync. Story dialogue and choreography vary automatically; art assets recur intentionally. Live Groq voice and model behavior require validation with an authorized free key. Local offline preview uses rough Flite guide voices, not production voice quality. Captions dynamically wrap and select a readable font using measured text bounds before voice generation. Voice timing is measured before rendering; scenes expand to keep the full dialogue and only apply a small pitch-preserving speedup if needed. Vision QC reviews two compact evidence boards with nine actual frames sampled across the three scenes (one full frame per scene, and two motion crops per scene) (not the entire clip or audio); duplicate scripts are checked against prior entries but this cannot guarantee worldwide originality.

## Cost and scheduling

- Public repository standard GitHub-hosted runners: intended zero compute charge. Schedule at minute 17 of every hour, 24 theoretical opportunities/day. Scheduled jobs may be delayed or dropped. Inactivity can disable public repository workflows. Daily rolling maximum 24 successful posts, no replay of missed slots.
- Groq free plan: default creative `openai/gpt-oss-20b`, review `openai/gpt-oss-120b`, visual QC `qwen/qwen3.8-27b` and Orpheus English speech. Up to 24 strategist calls, 48 director/editor calls, 24 vision calls and 72 separate voice requests per day, plus analyst calls when eligible. Free limits and models can change; confirm the quotas and current model names in your console. If rate limited or unavailable, fail closed. Do not activate paid billing.
- Voice, captions, scene animation and music are combined with FFmpeg. No subscription to a video generator is needed.
- The official Instagram API with Unified Login is used (legacy Instagram Login is optional for existing apps), not browser bots. High publishing frequency does not guarantee reach and can be unsuitable for a new account; monitor account status, post quality and rate limits.

## Setup for the selected repository

Repository: https://github.com/VrajeshPatel20/Pocket-Hoorays

The project is ready to upload but is not a live deployment until the repository is updated, a preview runs successfully, and the new Instagram account is authorized. The repo is public: source, reusable artwork, ledger, and generated transfer assets are visible. Never commit credentials or private data.

### 1. Upload project

Clone the existing repository (which contains its starter README) and copy the extracted project into it, including the hidden `.github` and `.env.example` files. From the project extraction directory, on a machine already authenticated to your GitHub account:

```sh
git clone https://github.com/VrajeshPatel20/Pocket-Hoorays.git ../Pocket-Hoorays
cp -R . ../Pocket-Hoorays/
cd ../Pocket-Hoorays
git add .
git commit -m "Initialize Pocket Hoorays animated reel studio"
git push origin main
```

Make sure Actions is enabled, the workflow can write repository contents on the default branch, and review the uploaded files. Do not change unrelated repository protections. An authorized GitHub connection to Codex can alternatively perform the upload.

### 2. Add a free Groq key

Create a key on the [Groq Console](https://console.groq.com/keys). In GitHub Settings → Secrets and variables → Actions, create repository secret `GROQ_API_KEY`. Keep credentials in Secrets only, not chat or source control.

### 3. Authorize your separate Instagram account

Create Pocket Hoorays on Instagram and choose a public professional Creator or Business account (handle availability is not verified). Suggested bio: “Tiny characters. Big little wins. A little joy in every scroll. Original AI-assisted animation.”

In [Meta for Developers](https://developers.facebook.com/apps/), create a business-owned app with the **Manage messaging & content on Instagram** use case. New apps must use **API setup with Unified login**. Meta requires a business portfolio to own the app; a separate Facebook Page is not required. Configure the login with the Instagram account asset and the required permissions; keep `instagram_basic` and `instagram_content_publish`, plus the required default `instagram_manage_messages` and optionally `instagram_manage_insights` for the analyst. Remove unnecessary ad or comment permissions and share only Pocket Hoorays. Follow Meta's current dashboard requirements.

For your own account, Meta's [Unified Login guide](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started) describes generating a test token in Development mode: add the professional account as an Instagram Tester, accept the tester invite on instagram.com (Settings → Website permissions → Apps and websites → Tester Invites), and generate the token in the developer dashboard. Store the Business Integration System User Access Token directly in GitHub Secrets. Check the configured token expiration. App Review or verification may be required for broader access; do not bypass Meta's requirements. This project uses polling, not messaging webhooks. No app secret, password, or OAuth login server is needed by this publisher when a dashboard-issued token works for your own test account.

The first **verify** run can discover your Instagram account ID from the exact username and the token's assigned accounts. Then set the ID in the GitHub secret before live publishing. Only the dedicated account should be shared. The older Instagram Login path remains optional for already eligible applications (`IG_LOGIN_MODE=instagram`), with an Instagram user token and legacy permissions.

In repository Settings → Secrets and variables → Actions:

| Secret | Value |
| --- | --- |
| GROQ_API_KEY | Free Groq key |
| IG_ACCESS_TOKEN | Unified Login Business Integration System User Access Token for dedicated account |
| IG_USER_ID | Instagram professional account ID (discover with verify first) |

| Variable | Value |
| --- | --- |
| IG_USERNAME | Exact username, without @ |
| IG_LOGIN_MODE | unified (default for new Meta apps) |
| IG_GRAPH_VERSION | API version supported by the Meta dashboard; current project default v27.0 |
| BRAND_NAME | Pocket Hoorays (default) |
| PUBLISH_ENABLED | false (default; do not enable before approval) |
| VOICE_ENABLED | true (default; required for live stories) |
| CONTENT_FORMAT | story (default; only live format) |

The workflow receives GitHub's short-lived token automatically. Do not add a personal access token or Instagram password.

### 4. Verify before launch

Open Actions → Hourly Reel Studio → Run workflow.

1. Run **preview**. With a Groq key, this executes independent reviewers, speech and final QC without an Instagram call. Without a key, it renders offline and uses guide voices; it does not claim model approval. Review reel.mp4, caption.txt and review.json in the one-day artifact. Confirm the resulting story is engaging and voices sound good before authorizing live publication.
2. Run **verify** to check the account identity and quota. This is read-only; if IG_USER_ID is not yet set, the job prints the verified ID to add as a secret. Rerun verify after setting it.
3. If a creative candidate is vetoed, the studio feeds the reason back to the strategist and runs independent reviews again (up to three candidates and two rendered videos per run; live voice budget is bounded, with no regeneration on operational/API errors; one same-evidence compression retry on request-size errors and one provider-approved short rate-limit wait). Only an approved candidate becomes reel.mp4; rejected drafts are retained separately in manual preview artifacts. When you explicitly approve content, account and frequency, set `PUBLISH_ENABLED=true` and run **publish** once. This creates a real public Reel. Confirm the media ID and appearance. The hourly workflow then attempts a Reel at minute 17, vetoing low-quality or failed runs.
4. To stop, set PUBLISH_ENABLED=false or disable the workflow.

A live publish stores a pending receipt and pushes the ledger before calling media_publish. If the result is ambiguous, the workflow stops with `publish_pending`. Do not automatically retry. Inspect the exact Instagram account/container status, then reconcile the ledger to published (with actual media ID and time) or failed (only if definitively not posted). Delete stale temporary transfer assets only after confirming they are no longer needed.

## Local preview

Python 3.12, FFmpeg with Flite support, and dependencies:

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.main --offline --mode preview
```

Offline never contacts the model or publisher, even if a key is present. `--mode preview` without `--offline` uses Groq if a key is configured, but never publishes. Output is under `output/`. Legacy quote preview remains available for development only with `CONTENT_FORMAT=quote`; it is disallowed in live mode. Cloudflare fresh-art options pertain to that legacy preview only.

## References

- GitHub Actions: https://docs.github.com/en/actions/concepts/billing-and-usage
- Scheduled workflows: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows
- Groq quotas: https://console.groq.com/docs/rate-limits
- Groq vision: https://console.groq.com/docs/vision
- Meta Instagram API: https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login/get-started
