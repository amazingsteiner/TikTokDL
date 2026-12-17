import os, pathlib, json, re, subprocess, concurrent.futures as cf
known={str(x['id']) for x in json.loads(pathlib.Path('prior/all-validated.json').read_text())}
profiles=json.loads(pathlib.Path('zimplug/topup-profiles.json').read_text())
direct=json.loads(pathlib.Path('zimplug/topup-direct.json').read_text())
existing={x['handle'] for x in profiles}
for x in direct:
    if x['category']=='Education' and x['handle'] not in existing:
        profiles.append(dict(handle=x['handle'],business=x['business'],category=x['category'],remaining=4))
        existing.add(x['handle'])
shard=int(os.environ['TOPUP_SHARD']); shards=int(os.environ['TOPUP_SHARDS'])
mine=profiles[shard::shards];handles={x['handle'] for x in mine}
def discover(a):
    url='https://www.tiktok.com/@'+a['handle']
    rows=[];local=set(known)
    for x in direct:
        if x['handle']==a['handle'] and x['id'] not in local:
            rows.append(x);local.add(x['id'])
    try:
        p=subprocess.run(['yt-dlp','--flat-playlist','--playlist-end','35','--skip-download','--dump-single-json','--socket-timeout','20','--retries','0','--extractor-retries','0',url],capture_output=True,text=True,timeout=85,check=True)
        obj=json.loads(p.stdout)
        for e in obj.get('entries',[]) or []:
            if not isinstance(e,dict):continue
            id=str(e.get('id',''))
            if not re.fullmatch(r'[0-9]{15,25}',id) or id in local:continue
            if '/photo/' in (e.get('webpage_url') or e.get('url') or ''):continue
            if e.get('duration') and e['duration']>180:continue
            rows.append({'id':id,'url':url+'/video/'+id,'handle':a['handle'],'business':a['business'],'category':a['category'],'permission':'unverified','source_type':'TikTok','status':'review_only'})
            local.add(id)
            if len(rows)>=a['remaining']:break
        return rows[:a['remaining']],None
    except Exception as e:return rows[:a['remaining']],{'handle':a['handle'],'error':str(e)[:200]}
with cf.ThreadPoolExecutor(max_workers=4) as ex: result=list(ex.map(discover,mine))
rows=[];errors=[];seen=set(known)
for rr,e in result:
    if e:errors.append(e)
    for x in rr:
        if x['id'] not in seen:rows.append(x);seen.add(x['id'])
pathlib.Path('zimplug/topup-discovered.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
pathlib.Path('zimplug-output').mkdir(exist_ok=True)
pathlib.Path('zimplug-output/discovery-errors.json').write_text(json.dumps(errors,indent=2))
print('TOPUP_DISCOVERED',len(rows),'PROFILE_ERRORS',len(errors))
if rows:
    subprocess.run(['python','zimplug/process-shard.py'],env=dict(os.environ,SOURCE_MANIFEST='zimplug/topup-discovered.json',SHARD='0',SHARDS='1'),check=True)
else:
    pathlib.Path('zimplug-output/manifest.json').write_text('[]')
