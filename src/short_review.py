"""YouTube only. Dispatch with the exact digest of a reviewed final edit."""
import json, os, tempfile, sys
from pathlib import Path
from .crosspost import State, YouTube, Veto, enabled, media_check, sha256, youtube_publish
import requests
from urllib.parse import urlsplit

def run():
    record = json.loads(Path('content/crosspost/visibility.json').read_text())
    mode = os.environ['MODE']
    if mode == 'preview':
        print(record['title'], record['youtube_description'], record['sha256'], sep='\n')
        return
    if mode not in ('verify','private','public'):
        raise Veto('Unknown mode')
    if mode != 'verify' and (os.getenv('APPROVED_SHA') != record['sha256'] or not enabled('YOUTUBE_UPLOAD_ENABLED')):
        raise Veto('Approve the exact finished edit and enable YouTube uploads first.')
    if mode == 'public' and not enabled('YOUTUBE_PUBLIC_APPROVED'):
        raise Veto('Public release remains disabled.')
    client = YouTube()
    client.check()
    if mode == 'verify':
        return
    state = State(record['sha256'])
    prior = state.data['youtube']
    if prior.get('status') in ('upload_pending','publish_pending'):
        raise Veto('Reconcile pending write in Studio.')
    if mode == 'public':
        if not prior.get('video_id') or prior.get('status') != 'uploaded_private':
            raise Veto('A successful private upload is required first.')
        status = client.video_status(prior['video_id'])
        if status.get('uploadStatus') != 'processed' or status.get('privacyStatus') != 'private':
            raise Veto('Check private video processing in Studio.')
        youtube_publish(client,None,record,state,public=True)
        return
    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp)/'short.mp4'
        if not prior.get('video_id'):
            url = os.environ['VISIBILITY_VIDEO_URL']
            u = urlsplit(url)
            if u.scheme != 'https' or u.hostname != record['source_host'] or u.username or u.password or u.port not in (None,443):
                raise Veto('Unexpected media host.')
            with requests.get(url,stream=True,allow_redirects=False,timeout=(10,60)) as response:
                if response.status_code != 200:
                    raise Veto('Refresh the signed final edit URL.')
                with video.open('wb') as f:
                    for block in response.iter_content(65536):
                        f.write(block)
                        if f.tell()>100*1024*1024:
                            raise Veto('Media too large.')
            if sha256(video) != record['sha256']:
                raise Veto('Wrong edit.')
            media_check(video)
        youtube_publish(client,video,record,state)
        if client.video_status(state.data['youtube']['video_id']).get('privacyStatus')!='private':
            raise Veto('Check visibility immediately.')

if __name__ == '__main__':
    try: run()
    except Veto as err: sys.exit(str(err))
    except Exception: sys.exit('Check setup and receipts. Source URL withheld.')
