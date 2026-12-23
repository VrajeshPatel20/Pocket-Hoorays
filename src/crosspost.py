"""Publish one reviewed, checksum-locked MP4 to official platform APIs.

No video generation, external calls in preview, or retry of ambiguous writes.
Run from the repo root. State records contain only non-secret identifiers.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

import requests
from .agents.publisher import Instagram, GitHubTransport
from .common import Veto, read_json, write_json, utcnow

CAREER_PILOT_SHA = '2a6330429f10d151a09603f4140ceb10d9c06fb62ef33532630e279803e17a40'
MAX_BYTES = 100 * 1024 * 1024
YT_API = 'https://youtube.googleapis.com/youtube/v3/'
UPLOAD_API = 'https://www.googleapis.com/upload/youtube/v3/videos'
YT_SCOPES = ('https://www.googleapis.com/auth/youtube.upload',
             'https://www.googleapis.com/auth/youtube.readonly')
COMMENT_SCOPE = 'https://www.googleapis.com/auth/youtube.force-ssl'
MODES = ('preview', 'verify', 'youtube-private', 'instagram', 'both')


def enabled(key):
    return os.getenv(key, '').lower().strip() == 'true'


def manifest_for(name):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}', name):
        raise Veto('Invalid manifest name.')
    return read_json(Path('content/crosspost') / (name + '.json'))


def validate_manifest(m):
    if not isinstance(m, dict) or m.get('approved') is not True:
        raise Veto('An explicitly approved production manifest is required.')
    if m.get('ai_generated') is not True or m.get('made_for_kids') is not False:
        raise Veto('Educational presenter pilot requires explicit AI and audience labels.')
    if not re.fullmatch(r'[a-f0-9]{64}', str(m.get('sha256', ''))):
        raise Veto('Missing exact video SHA-256.')
    if not str(m.get('review_note', '')).strip():
        raise Veto('Document the completed independent reviews and final approval.')
    for key, length in [('title', 100), ('instagram_caption', 2200), ('youtube_description', 5000), ('youtube_comment', 1000)]:
        s = m.get(key)
        if not isinstance(s, str) or not s.strip() or len(s) > length or '<' in s or '>' in s:
            raise Veto('Missing or invalid reviewed ' + key + '.')
    for key in ('youtube_description', 'youtube_comment'):
        if '@pockethooray' not in m[key].lower():
            raise Veto('YouTube metadata must direct users to the correct Instagram handle.')
    if 'ai-generated' not in m['instagram_caption'].lower() or 'ai-generated' not in m['youtube_description'].lower():
        raise Veto('Both captions must disclose the AI presenter.')
    return m


def sha256(path):
    d = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            d.update(chunk)
    return d.hexdigest()


def get_source(m, path):
    # Signed URL is only supplied by the repository secret; never show it in logs.
    url = os.getenv('CROSSPOST_VIDEO_URL') or os.getenv('APPROVED_REEL_URL') or ''
    parts = urlsplit(url)
    if (parts.scheme != 'https' or parts.hostname not in ('heygen-product.s3.amazonaws.com', 'files.heygen.ai')
            or parts.username or parts.password or parts.port not in (None, 443)):
        raise Veto('Set CROSSPOST_VIDEO_URL to the approved, current HeyGen download URL.')
    try:
        with requests.get(url, stream=True, allow_redirects=False, timeout=(15, 60)) as r:
            if r.status_code != 200:
                raise Veto(f'Approved video download failed (HTTP {r.status_code}); refresh the signed URL.')
            size = 0
            with path.open('wb') as f:
                for chunk in r.iter_content(65536):
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise Veto('Approved asset is too large.')
                    f.write(chunk)
    except requests.RequestException:
        raise Veto('Approved file download failed; no publication attempted.') from None
    if sha256(path) != m['sha256']:
        raise Veto('Video checksum does not match the approved manifest.')
    return path


def media_check(path):
    """Check the exact encoded file; this is not a semantic lip-sync test."""
    try:
        probe = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                               capture_output=True, text=True, timeout=45, check=True)
        obj = json.loads(probe.stdout)
        v = next(x for x in obj['streams'] if x['codec_type'] == 'video')
        a = next(x for x in obj['streams'] if x['codec_type'] == 'audio')
        d = float(obj['format']['duration'])
        if (v['codec_name'] != 'h264' or a['codec_name'] != 'aac' or
                not 3 <= d <= 90 or v['width'] < 540 or v['height'] < 960 or
                abs(v['width'] / v['height'] - 9/16) > 0.02):
            raise Veto('Expected a 3–90-second vertical H.264/AAC MP4.')
        if abs(float(v['start_time']) - float(a['start_time'])) > .15 or abs(float(v['duration']) - float(a['duration'])) > .25:
            raise Veto('Encoded audio/video timing mismatch.')
        # Decode every frame/audio sample. Reject prolonged near-static freeze or corrupt frames.
        scan = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-v', 'info', '-xerror', '-i', str(path),
                               '-vf', 'scale=180:320,freezedetect=n=-50dB:d=1.2', '-af', 'silencedetect=n=-55dB:d=2',
                               '-f', 'null', '-'], capture_output=True, text=True, timeout=160, check=True)
        if 'freeze_start:' in scan.stderr or 'freeze_duration:' in scan.stderr:
            raise Veto('Potential frozen video detected. Visually inspect, revise, and approve a new checksum.')
        # Entirely silent or nearly silent audio is not an approved educational talking video.
        silences = [float(x) for x in re.findall(r'silence_duration:\s*([\d.]+)', scan.stderr)]
        if sum(silences) >= d * .8:
            raise Veto('Video audio is predominantly silent.')
        print(f'Encoded media check passed: {v["width"]}x{v["height"]}, {d:.2f}s, H.264/AAC.', flush=True)
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
        raise Veto('Encoded media could not be decoded or validated.') from None


class YouTube:
    def __init__(self):
        self.id = None
        self.handle = os.getenv('YOUTUBE_HANDLE', '@PocketHooray').lower().lstrip('@')
        if self.handle != 'pockethooray':
            raise Veto('YouTube publishing restricted to @PocketHooray.')
        values = [os.getenv(n, '') for n in ('YOUTUBE_CLIENT_ID', 'YOUTUBE_CLIENT_SECRET', 'YOUTUBE_REFRESH_TOKEN')]
        if not all(values):
            raise Veto('YouTube OAuth credentials are missing. Complete Google Cloud setup first.')
        raw = self.call('POST', 'https://oauth2.googleapis.com/token', data=dict(
            client_id=values[0], client_secret=values[1], refresh_token=values[2], grant_type='refresh_token'))
        token = self.json(raw, 'OAuth refresh').get('access_token')
        if not isinstance(token, str) or not token:
            raise Veto('OAuth refresh returned no access token.')
        self.headers = {'Authorization': 'Bearer ' + token}

    @staticmethod
    def call(method, url, **kw):
        try:
            return requests.request(method, url, allow_redirects=False, timeout=kw.pop('timeout', (15, 90)), **kw)
        except requests.RequestException:
            raise Veto('YouTube API network error. Reconcile pending writes before retrying.') from None

    @staticmethod
    def json(r, context):
        if not 200 <= r.status_code < 300:
            raise Veto(f'YouTube {context} failed (HTTP {r.status_code}).')
        try:
            return r.json()
        except ValueError:
            raise Veto(f'YouTube {context} returned invalid JSON.') from None

    def req(self, method, path, **kw):
        return self.json(self.call(method, YT_API + path, headers=self.headers, **kw), path)

    def check(self):
        items = self.req('GET', 'channels', params={'part': 'id,snippet', 'mine': 'true', 'maxResults': 50}).get('items', [])
        matches = [x for x in items if str(x.get('snippet', {}).get('customUrl', '')).lower().lstrip('@') == self.handle]
        expect = os.getenv('YOUTUBE_CHANNEL_ID', '').strip()
        if len(items) != 1 or len(matches) != 1 or (expect and matches[0].get('id') != expect):
            raise Veto('OAuth credential is not bound to the expected Pocket Hoorays YouTube channel. Select the brand channel during consent.')
        self.id = matches[0]['id']
        if not re.fullmatch(r'UC[A-Za-z0-9_-]{22}', self.id):
            raise Veto('YouTube returned an invalid channel ID.')
        print('Verified YouTube destination @' + self.handle + ' (' + self.id + ')', flush=True)

    def upload_private(self, video, m):
        size = video.stat().st_size
        metadata = {'snippet': {'title': m['title'], 'description': m['youtube_description'], 'categoryId': '27',
                                'defaultLanguage': 'en', 'defaultAudioLanguage': 'en'},
                    'status': self.status('private')}
        r = self.call('POST', UPLOAD_API, params={'part': 'snippet,status', 'uploadType': 'resumable'},
                      headers={**self.headers, 'X-Upload-Content-Type': 'video/mp4',
                               'X-Upload-Content-Length': str(size)}, json=metadata)
        if r.status_code not in (200, 201):
            raise Veto(f'YouTube upload session failed (HTTP {r.status_code}).')
        session = r.headers.get('Location', '')
        u = urlsplit(session)
        if u.scheme != 'https' or u.hostname not in ('www.googleapis.com', 'youtube.googleapis.com') or not u.path.startswith('/upload/youtube/v3/videos') or u.username or u.password:
            raise Veto('YouTube returned an unexpected upload session URI.')
        # The resumable session is never persisted to a public repository or printed.
        # One bounded upload; query the same session after ambiguity, not a new insert.
        with video.open('rb') as f:
            try:
                response = self.call('PUT', session, headers={**self.headers, 'Content-Type':'video/mp4', 'Content-Length':str(size)}, data=f, timeout=(15, 180))
            except Veto:
                response = self.call('PUT', session, headers={**self.headers, 'Content-Length':'0', 'Content-Range':f'bytes */{size}'}, data=b'')
        if response.status_code == 308:
            raise Veto('YouTube upload incomplete. Do not start another upload until reconciled.')
        result = self.json(response, 'video upload')
        video_id = str(result.get('id', ''))
        if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
            raise Veto('YouTube did not return a reliable video ID.')
        return video_id

    @staticmethod
    def status(privacy):
        return {'privacyStatus': privacy, 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}

    def video_status(self, video_id):
        items = self.req('GET', 'videos', params={'part':'status,snippet', 'id':video_id}).get('items', [])
        if len(items) != 1 or items[0].get('snippet', {}).get('channelId') != self.id:
            raise Veto('YouTube receipt not found on the verified target channel.')
        return items[0]['status']

    def publish(self, video_id):
        if self.video_status(video_id).get('privacyStatus') == 'public':
            return
        self.req('PUT', 'videos', params={'part':'status'}, json={'id':video_id, 'status':self.status('public')})
        if self.video_status(video_id).get('privacyStatus') != 'public':
            raise Veto('YouTube video remains private. Verify project compliance approval; no public upload claimed.')

    def comment(self, video_id, text):
        result = self.req('POST', 'commentThreads', params={'part':'snippet'}, json={'snippet': {
            'videoId':video_id, 'topLevelComment': {'snippet': {'textOriginal':text}}}})
        if not result.get('id'):
            raise Veto('YouTube comment receipt missing; do not automatically retry.')
        return result['id']


class State:
    def __init__(self, digest, push=True):
        self.path = Path('state/crosspost') / (digest + '.json')
        self.data = read_json(self.path) if self.path.exists() else {'sha256':digest, 'youtube':{}, 'instagram':{}}
        if self.data['sha256'] != digest:
            raise Veto('Unexpected receipt checksum.')
        self.push = push
        # Manually published on @PocketHooray. Both edits belong to this story.
        if digest in {
            '552177cde89e74e71127e63c895cf6d14eb0f652e0e8fd7294651daec7e70059',
            '00235dfb5bece8dc83d5a9f061b4f920571d00dacc28da15c5c206cc22187c95',
        } and not self.data['youtube']:
            self.data['youtube'] = {'status': 'published', 'video_id': 'SwYQtA6_VeA',
                                    'source': 'manual', 'comment_status': 'manual'}
        # Migration: the original career Reel is already live; never upload it again.
        old = Path('state/approved-career-reel.json')
        if old.exists():
            prior = read_json(old)
            if prior.get('sha256') == digest and not self.data['instagram']:
                if prior.get('status') == 'published' and str(prior.get('media_id', '')).isdigit():
                    self.data['instagram'] = {'status':'published','media_id':str(prior['media_id']),'from_legacy_receipt':True}
                else:
                    raise Veto('The original Instagram receipt is pending; reconcile before cross-posting this MP4.')

    def checkpoint(self, platform, **fields):
        self.data[platform].update(fields, updated_at=utcnow().isoformat())
        write_json(self.path, self.data)
        if self.push:
            # Before any irreversible action, ensure durable state exists on default branch.
            for cmd in (['git','config','user.name','crosspost-studio[bot]'],
                        ['git','config','user.email','crosspost-studio[bot]@users.noreply.github.com'],
                        ['git','add',str(self.path)], ['git','commit','-m','Record cross-platform publication checkpoint'],
                        ['git','push','origin','HEAD']):
                try:
                    subprocess.run(cmd, check=True, timeout=60, capture_output=True)
                except subprocess.SubprocessError:
                    raise Veto('Could not persist publication checkpoint; halt and reconcile before retrying.') from None


def instagram_publish(client, transport, video, m, state):
    prior = state.data['instagram']
    if prior.get('status') == 'published':
        print('Instagram already published; skipping duplicate.', flush=True)
        return
    if prior.get('status') == 'publish_pending':
        raise Veto('Instagram has a pending publication. Reconcile before retrying.')
    if m['sha256'] == CAREER_PILOT_SHA:
        raise Veto('The career pilot was already published on Instagram; its legacy receipt must be reconciled before any Instagram action.')
    asset = None
    try:
        asset, url = transport.upload(video, 'crosspost-' + m['sha256'][:20]+'-'+os.getenv('GITHUB_RUN_ID','manual'))
        # Updated official Meta label, not only a caption disclaimer.
        payload = {'media_type':'REELS','video_url':url,'caption':m['instagram_caption'],'share_to_feed':'true','is_ai_generated':'true'}
        container = str(client.req('POST', client.id+'/media', data=payload).get('id', ''))
        if not container.isdigit():
            raise Veto('Instagram creation container not returned.')
        client.wait(container)
    except Veto:
        if asset is not None:
            transport.delete(asset)
        raise
    state.checkpoint('instagram', status='publish_pending', container_id=container, transfer_asset_id=asset)
    media_id = client.publish(container)
    state.checkpoint('instagram', status='published', media_id=media_id)
    print('Instagram publish receipt: '+media_id, flush=True)
    try:
        result = client.req('GET', media_id, {'fields':'permalink,is_ai_generated'})
        if result.get('permalink'): print('Instagram Reel: '+result['permalink'], flush=True)
        if result.get('is_ai_generated') is not True:
            print('WARNING: Confirm the AI info label in Instagram manually.', flush=True)
    except Veto:
        print('Instagram media confirmed; label/permalink lookup failed.', flush=True)
    try: transport.delete(asset)
    except Veto: print('Temporary transfer cleanup pending.', flush=True)


def youtube_publish(client, video, m, state, public=False):
    prior = state.data['youtube']
    status = prior.get('status')
    if status in ('upload_pending', 'publish_pending'):
        raise Veto('YouTube has a pending write. Inspect YouTube Studio before retrying.')
    video_id = prior.get('video_id')
    if not video_id:
        state.checkpoint('youtube', status='upload_pending')
        video_id = client.upload_private(video, m)
        state.checkpoint('youtube', status='uploaded_private', video_id=video_id)
    actual = client.video_status(video_id).get('privacyStatus')
    if not public:
        print('YouTube receipt exists; visibility is '+str(actual)+'. No public change requested.', flush=True)
        print('YouTube Studio video ID: '+video_id, flush=True)
        return
    if actual != 'public':
        state.checkpoint('youtube', status='publish_pending', video_id=video_id)
        client.publish(video_id)
    if state.data['youtube'].get('status') != 'published':
        state.checkpoint('youtube', status='published', video_id=video_id)
    print('YouTube public: https://www.youtube.com/shorts/'+video_id, flush=True)
    if enabled('YOUTUBE_COMMENTS_ENABLED'):
        cs = state.data['youtube'].get('comment_status')
        if cs == 'pending':
            print('Comment write pending; reconcile manually. No duplicate comment.', flush=True)
        elif cs not in ('posted', 'manual'):
            state.checkpoint('youtube', comment_status='pending')
            try:
                cid = client.comment(video_id, m['youtube_comment'])
            except Veto:
                print('Video public; comment failed. Inspect manually (no automated retry).', flush=True)
            else:
                state.checkpoint('youtube', comment_status='posted', comment_id=cid)
                print('Instagram CTA comment posted (pin manually if desired).', flush=True)


def run(mode, name):
    m = validate_manifest(manifest_for(name))
    if mode == 'preview':
        print('Approved manifest: '+name+'; SHA-256 '+m['sha256'])
        print('YouTube title: '+m['title']+'\nYouTube description:\n'+m['youtube_description']+'\nYouTube comment:\n'+m['youtube_comment']+'\nInstagram caption:\n'+m['instagram_caption'])
        print('Preview only; no network or publication.')
        return
    if mode not in MODES:
        raise Veto('Unknown mode.')
    if mode in ('youtube-private','both') and not enabled('YOUTUBE_UPLOAD_ENABLED'):
        raise Veto('Set YOUTUBE_UPLOAD_ENABLED=true after OAuth setup and explicit test approval.')
    if mode in ('instagram','both') and not enabled('CROSSPOST_ENABLED'):
        raise Veto('Public publishing not enabled; set CROSSPOST_ENABLED only after review.')
    if mode == 'both' and not enabled('YOUTUBE_PUBLIC_APPROVED'):
        raise Veto('Public YouTube publishing requires verified compliance approval; gate is closed.')
    yt = YouTube() if mode in ('youtube-private','both','verify') else None
    ig = Instagram() if mode in ('instagram','both','verify') else None
    if yt: yt.check()
    if ig:
        if ig.username.lower() != 'pockethooray':
            raise Veto('Instagram publishing restricted to @pockethooray.')
        ig.check()
        print('Verified Instagram @'+ig.username, flush=True)
    if mode == 'verify':
        print('Read-only account verification complete. No publication attempted.', flush=True)
        return
    if os.getenv('GITHUB_ACTIONS') != 'true':
        raise Veto('Publishing must run within the authenticated GitHub Actions workflow.')
    state = State(m['sha256'])
    if yt and state.data['youtube'].get('status') in ('upload_pending','publish_pending'):
        raise Veto('YouTube receipt is pending. Reconcile before any new write.')
    if ig and state.data['instagram'].get('status') == 'publish_pending':
        raise Veto('Instagram receipt is pending. Reconcile before any new write.')
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder)/'approved.mp4'
        get_source(m,p); media_check(p)
        # YouTube public success precedes Instagram in both-mode. Each platform has a separate durable receipt.
        if yt: youtube_publish(yt, p, m, state, public=mode=='both')
        if ig: instagram_publish(ig, GitHubTransport(), p, m, state)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--mode', choices=MODES, default='preview'); p.add_argument('--manifest',default='career-pilot')
    args = p.parse_args()
    try: run(args.mode,args.manifest)
    except Veto as e:
        print('STOPPED: '+str(e), flush=True); return 2
    except (OSError, ValueError, KeyError, TypeError):
        print('STOPPED: malformed manifest, receipt, or runtime configuration.', flush=True); return 2
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
