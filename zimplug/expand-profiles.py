import os, pathlib, json, re, subprocess, concurrent.futures as cf
cfg=json.loads(pathlib.Path('zimplug/profile-expansion.json').read_text())
profiles=cfg['profiles'][int(os.environ['PROFILE_SHARD'])::int(os.environ['PROFILE_SHARDS'])]
known=set(cfg['existingIds'])
def discover(a):
    if a['remaining']<=0: return [],None
    url='https://www.tiktok.com/@'+a['handle']
    try:
        p=subprocess.run(['yt-dlp','--flat-playlist','--playlist-end','18','--skip-download','--dump-single-json','--socket-timeout','20','--retries','0','--extractor-retries','0',url],capture_output=True,text=True,timeout=70,check=True)
        obj=json.loads(p.stdout)
        rows=[]
        for e in obj.get('entries',[]) or []:
            if not isinstance(e,dict): continue
            id=str(e.get('id',''))
            if not re.fullmatch(r'[0-9]{15,25}',id) or id in known: continue
            src=e.get('webpage_url') or e.get('url') or ''
            if '/photo/' in src: continue
            if e.get('duration') and e['duration']>180: continue
            rows.append({'id':id,'url':url+'/video/'+id,'handle':a['handle'],'business':a['business'],'category':a['category'],'permission':'unverified','source_type':'TikTok','status':'review_only'})
            if len(rows)>=a['remaining']: break
        return rows,None
    except Exception as e: return [],{'handle':a['handle'],'error':str(e)[:200]}
with cf.ThreadPoolExecutor(max_workers=4) as ex:
    result=list(ex.map(discover,profiles))
rows=[];errors=[];seen=set(known)
for records,err in result:
    if err: errors.append(err)
    for r in records:
        if r['id'] not in seen: rows.append(r);seen.add(r['id'])
pathlib.Path('zimplug/profile-discovered.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
pathlib.Path('zimplug-output').mkdir(exist_ok=True)
pathlib.Path('zimplug-output/discovery-errors.json').write_text(json.dumps(errors,indent=2))
print('DISCOVERED',len(rows),'PROFILE_ERRORS',len(errors))
if rows:
    env=dict(os.environ,SOURCE_MANIFEST='zimplug/profile-discovered.json',SHARD='0',SHARDS='1')
    subprocess.run(['python','zimplug/process-shard.py'],env=env,check=True)
else:
    pathlib.Path('zimplug-output/manifest.json').write_text('[]')
    raise SystemExit('No new video candidates')
