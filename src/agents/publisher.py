"""Official Instagram publishing (Unified Login and legacy Instagram Login)."""
import os, re, time, subprocess
import requests
from ..common import *
def safe_request(method,url,headers=None,params=None,data=None,json_body=None,timeout=60):
    try: 
        response=requests.request(method,url,headers=headers,params=params,data=data,json=json_body,timeout=timeout)
    except requests.RequestException: raise Veto('External service network error; check logs and reconcile any pending post.') from None
    return response
def as_json(response,label):
    if not response.ok:
        try:
            err=response.json().get('error',{})
            code=err.get('code','') if isinstance(err,dict) else ''
        except ValueError: code=''
        raise Veto(f'{label} failed (HTTP {response.status_code}, code {code}).')
    try: return response.json()
    except ValueError: raise Veto(f'{label} returned invalid JSON.') from None

class Instagram:
    def __init__(self, allow_discovery=False):
        self.token=os.getenv('IG_ACCESS_TOKEN','');self.id=os.getenv('IG_USER_ID','');self.username=os.getenv('IG_USERNAME','').lstrip('@')
        version=os.getenv('IG_GRAPH_VERSION','v27.0')
        self.login_mode=os.getenv('IG_LOGIN_MODE','unified').lower().strip()
        if self.login_mode not in ('unified','instagram'):
            raise Veto('Invalid IG_LOGIN_MODE. Use unified for new Meta apps.')
        if not self.token or not self.username or (not self.id and not allow_discovery) or (self.id and not self.id.isdigit()) or not re.fullmatch(r'v\d+\.\d+',version):
            raise Veto('Instagram token, target username, account ID or API version missing/invalid.')
        host='graph.facebook.com' if self.login_mode=='unified' else 'graph.instagram.com'
        self.base='https://'+host+'/'+version
        self.headers={'Authorization':'Bearer '+self.token}
    def req(self,method,path,fields=None,data=None):
        return as_json(safe_request(method,self.base+'/'+path,headers=self.headers,params=fields,data=data),'Instagram '+path.rsplit('/',1)[-1])
    def check(self):
        if self.login_mode=='unified':
            # Unified Login uses a business-integration token, not an Instagram user token.
            result=self.req('GET','me/assigned_instagram_accounts',{'fields':'id,username','limit':100})
            rows=result.get('data',[])
            if not isinstance(rows,list): raise Veto('Could not inspect authorized Instagram accounts.')
            matches=[str(r.get('id','')) for r in rows if isinstance(r,dict) and str(r.get('username','')).lower()==self.username.lower() and str(r.get('id','')).isdigit()]
            if len(matches)!=1 or (self.id and self.id!=matches[0]):
                raise Veto('Token is not assigned to the expected Instagram account.')
            self.id=matches[0]
        else:
            result=self.req('GET','me',{'fields':'user_id,username'})
            rows=result.get('data',[result])
            if not isinstance(rows,list) or len(rows)!=1 or not isinstance(rows[0],dict): raise Veto('Could not inspect Instagram account.')
            me=rows[0]; actual=str(me.get('user_id',''))
            if not actual.isdigit() or (self.id and actual!=self.id) or str(me.get('username','')).lower()!=self.username.lower():
                raise Veto('Token belongs to an unexpected Instagram account.')
            self.id=actual
        limit=self.req('GET',self.id+'/content_publishing_limit',{'fields':'config,quota_usage'})
        if not limit.get('data'): raise Veto('Publishing quota could not be verified.')
        q=limit['data'][0];usage=q.get('quota_usage');total=q.get('config',{}).get('quota_total')
        if not isinstance(usage,int) or not isinstance(total,int) or usage>=total: raise Veto('Instagram publishing quota is unavailable or exhausted.')
    def create(self,url,caption):
        result=self.req('POST',self.id+'/media',data={'media_type':'REELS','video_url':url,'caption':caption,'share_to_feed':'true'})
        if not str(result.get('id','')).isdigit(): raise Veto('Invalid Instagram container ID.')
        return str(result['id'])
    def wait(self,container):
        for i in range(10):
            status=self.req('GET',container,{'fields':'status_code'}).get('status_code')
            if status=='FINISHED': return
            if status in ('ERROR','EXPIRED','PUBLISHED'): raise Veto('Unexpected Instagram container status '+str(status))
            time.sleep(20)
        raise Veto('Instagram processing timed out before publishing.')
    def publish(self,container):
        result=self.req('POST',self.id+'/media_publish',data={'creation_id':container})
        if not str(result.get('id','')).isdigit(): raise Veto('Instagram did not return a reliable media ID; reconcile pending post.')
        return str(result['id'])
    def metrics(self,media_id):
        basic=self.req('GET',media_id,{'fields':'like_count,comments_count'})
        try:
            insights=self.req('GET',media_id+'/insights',{'metric':'reach,views,saved,shares'})
            for row in insights.get('data',[]):
                if row.get('values'): basic[row['name']]=row['values'][0]['value']
        except Veto: pass
        return basic

class GitHubTransport:
    def __init__(self):
        self.repo=os.getenv('GITHUB_REPOSITORY','');self.token=os.getenv('GH_TOKEN','')
        if not self.token or not re.fullmatch(r'[\w.-]+/[\w.-]+',self.repo): raise Veto('GitHub temporary media hosting not configured.')
        self.api='https://api.github.com/repos/'+self.repo
        self.headers={'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2026-03-10'}
    def req(self,method,path,**kwargs): return safe_request(method,self.api+path,headers=self.headers,**kwargs)
    def upload(self,video,slot):
        if as_json(self.req('GET',''),'GitHub repository').get('private') is not False: raise Veto('Public repository required for Instagram video transfer.')
        resp=self.req('GET','/releases/tags/reel-transfer')
        if resp.status_code==404:
            release=as_json(self.req('POST','/releases',json_body={'tag_name':'reel-transfer','name':'Temporary reel transfer','draft':False,'prerelease':True,'body':'Transient generated video files only. Assets are removed after successful publishing.'}),'GitHub release creation')
        else: release=as_json(resp,'GitHub transfer release')
        if not release.get('id'): raise Veto('Missing transfer release.')
        name='reel-'+slot.replace(':','').replace('T','-')+'.mp4'
        raw=release['upload_url'].split('{',1)[0]
        if not raw.startswith('https://uploads.github.com/'): raise Veto('Unexpected upload endpoint.')
        result=as_json(safe_request('POST',raw,headers={**self.headers,'Content-Type':'video/mp4'},params={'name':name},data=video.read_bytes(),timeout=120),'GitHub video upload')
        url=result.get('browser_download_url','')
        if not url.startswith('https://github.com/'): raise Veto('No public media URL.')
        # Asset is intended for public Instagram publication; verify unauthenticated availability.
        r=safe_request('HEAD',url,timeout=45)
        if not r.ok: raise Veto('Public video failed accessibility check.')
        return result['id'],url
    def delete(self,asset_id):
        r=self.req('DELETE','/releases/assets/'+str(asset_id))
        if r.status_code not in (204,404): print('Warning: temporary release asset needs manual cleanup.')

def caption(plan):
    return plan['caption']+'\n\nOriginal fictional AI-assisted animation.\n#PocketHoorays #GoodVibes #AnimatedStories #AIAnimation'

def run(client,transport,plan,report,video,slot,entry,checkpoint):
    if report.get('decision')!='approve' or report.get('mode')!='model + deterministic checks': raise Veto('Publish requires independent model QC approval.')
    client.check()
    asset_id=None
    try:
        asset_id,url=transport.upload(video,slot)
        container=client.create(url,caption(plan)); client.wait(container)
    except Veto:
        if asset_id is not None: transport.delete(asset_id)
        raise
    # Durable write BEFORE the irreversible POST. Any uncertain attempt locks live posting.
    entry.update(status='publish_pending',container_id=container,transfer_asset_id=asset_id)
    checkpoint()
    media_id=client.publish(container)
    entry.update(status='published',media_id=media_id,published_at=utcnow().isoformat())
    checkpoint()
    try: transport.delete(asset_id)
    except Veto: print('Warning: published successfully but temporary asset cleanup needs attention.')
    return opinion('Automated Publisher','Instagram returned a media ID; publishing receipt saved.',media_id=media_id)
