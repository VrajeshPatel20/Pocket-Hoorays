"""Run locally on your Mac, never in public CI. Writes OAuth credentials directly to GitHub secrets."""
import argparse
import json
import re
import subprocess
from pathlib import Path

REPO = "VrajeshPatel20/Pocket-Hoorays"
HANDLE = "pockethooray"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]
COMMENTS = "https://www.googleapis.com/auth/youtube.force-ssl"


def gh(*args, value=None):
    try:
        p = subprocess.run(["gh", *args], input=value, text=True, capture_output=True, check=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        raise SystemExit("GitHub CLI command failed. Authenticate with gh auth login and verify repository access.") from None
    return p.stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client_json", type=Path, help="Google Cloud Desktop OAuth client JSON (keep outside Git repo)")
    parser.add_argument("--comments", action="store_true", help="Request additional YouTube comment permissions; optional")
    args = parser.parse_args()
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import AuthorizedSession
    except ImportError:
        raise SystemExit("Install google-auth-oauthlib and requests in a local Python virtual environment.") from None
    gh("auth", "status")
    repo = json.loads(gh("repo", "view", REPO, "--json", "nameWithOwner,viewerPermission"))
    if repo.get("nameWithOwner", "").casefold() != REPO.casefold() or repo.get("viewerPermission") not in ("ADMIN", "MAINTAIN", "WRITE"):
        raise SystemExit("Unexpected repository or insufficient write access.")
    try:
        config = json.loads(args.client_json.read_text())
        if not config.get("installed"):
            raise SystemExit("Create a Desktop app OAuth client, not a Web application.")
        flow = InstalledAppFlow.from_client_config(config, scopes=SCOPES + ([COMMENTS] if args.comments else []))
        credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
        response = AuthorizedSession(credentials).get(
            "https://youtube.googleapis.com/youtube/v3/channels",
            params={"part":"id,snippet", "mine":"true", "maxResults":50}, timeout=30)
        response.raise_for_status()
        items = response.json()["items"]
        matches = [x for x in items if str(x.get("snippet",{}).get("customUrl","")).lower().lstrip("@") == HANDLE]
        if len(items) != 1 or len(matches) != 1 or not re.fullmatch(r"UC[A-Za-z0-9_-]{22}",matches[0].get("id","")):
            raise SystemExit("Wrong channel. Select the Pocket Hoorays brand channel during consent. Nothing written.")
        if not credentials.refresh_token:
            raise SystemExit("No offline refresh token returned. Check consent and try again.")
        cid = matches[0]["id"]
    except SystemExit:
        raise
    except Exception:
        raise SystemExit("OAuth or channel verification failed. No credentials printed. Check Cloud consent/test users and API enablement.") from None
    print(f"Verified YouTube channel @{HANDLE}: {cid}")
    if input(f"Store OAuth credentials securely in {REPO} GitHub Actions Secrets? Type YES: ").strip() != "YES":
        raise SystemExit("Canceled; no secrets written.")
    for name, value in (("YOUTUBE_CLIENT_ID",credentials.client_id),
                        ("YOUTUBE_CLIENT_SECRET",credentials.client_secret),
                        ("YOUTUBE_REFRESH_TOKEN",credentials.refresh_token)):
        if not value:
            raise SystemExit("Missing OAuth credential.")
        gh("secret","set",name,"--repo",REPO,value=value)
    gh("variable","set","YOUTUBE_CHANNEL_ID","--repo",REPO,"--body",cid)
    print("Configured YouTube credentials and channel ID. Public and optional comment gates remain disabled. Run verify next.")


if __name__ == "__main__":
    main()
