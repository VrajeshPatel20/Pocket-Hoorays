from collections import defaultdict
from ..common import *

def run(ledger,client=None,slot=None,model=None):
    history=ledger['entries']; eligible=[e for e in history.values() if e.get('status')=='published' and e.get('media_id')]
    # Pull mature outcomes at most daily, from up to 48 posts; no other accounts accessed.
    today=(slot or slot_now())[:10]
    refreshed=False
    if client and eligible and ledger.get('metrics_date')!=today:
        for e in [x for x in eligible if (utcnow()-datetime.fromisoformat(x['published_at'])).total_seconds()>12*3600][-48:]:
            try:
                m=client.metrics(e['media_id'])
                if isinstance(m.get('like_count'),int) and isinstance(m.get('comments_count'),int):
                    e['metrics']={k:v for k,v in m.items() if k in ('like_count','comments_count','reach','views','saved','shares') and isinstance(v,int)}
                    e['metrics_date']=today
            except Veto: continue
        ledger['metrics_date']=today; refreshed=True
    stats=defaultdict(list)
    for e in eligible:
        m=e.get('metrics')
        if m and 'like_count' in m:
            interactions=m['like_count']+2*m.get('comments_count',0)
            stats[e['theme']].append(interactions)
    # Consistent comparison basis across all measured posts: likes + 2*comments.
    favored=sorted((k for k in stats if len(stats[k])>=3),key=lambda k:sum(stats[k])/len(stats[k]),reverse=True)[:3]
    report={'posts_measured':sum(map(len,stats.values())),'favored_themes':favored,'refreshed':refreshed,'note':'Favor measured themes modestly; preserve exploration. No fabricated metrics.'}
    rationale='Compared mature engagement (likes + 2×comments) for themes; cold-start rotation if insufficient data.'
    if model and model.live and favored:
        # Separate analysis agent call. It may recommend a subset, never fabricate metrics.
        try:
            d=model.ask('Performance Analyst','Review the aggregate sample sizes and mean weighted interactions. Recommend 0 to 3 of the eligible themes, balancing exploration and exploitation; do not invent statistics. Return {"favored_themes": ["theme"], "rationale":"..."}',{'scores':{k:{'count':len(v),'mean_interactions':round(sum(v)/len(v),2)} for k,v in stats.items()},'eligible':favored})
            choices=d.get('favored_themes')
            if isinstance(choices,list) and len(choices)<=3 and all(isinstance(x,str) and x in favored for x in choices) and isinstance(d.get('rationale'),str):
                report['favored_themes']=list(dict.fromkeys(choices));rationale=d['rationale'][:500]
        except Veto:
            rationale+=' Model unavailable; use measured deterministic feedback only.'
    return report,opinion('Performance Analyst',rationale,**report)
