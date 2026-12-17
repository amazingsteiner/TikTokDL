import concurrent.futures as cf
import hashlib,json,os,pathlib,re,shutil,threading,time,zipfile
import requests
BASE='https://zimplug-review-ingest.makwatatino.workers.dev'
AUD='zimplug-private-r2-ingest-v1'
LIMIT=3_000_000_000
root=pathlib.Path('staging');root.mkdir(exist_ok=True)
catalog=json.loads(pathlib.Path('final-report/catalog.json').read_text())
report=json.loads(pathlib.Path('final-report/report.json').read_text())
assert len(catalog)==report['selected_media']==650 and report['selected_accounts']==130
assert all(x.get('status')=='review_only' for x in catalog)
selected={(x['source_type'],str(x['id'])):x for x in catalog}
assert len(selected)==650
files={};seen=set()
for archive in sorted(pathlib.Path('final-packs').rglob('zimplug-review-*.zip')):
    with zipfile.ZipFile(archive) as z:
        rows=json.loads(z.read('manifest.json'))
        for x in rows:
            ident=(x['source_type'],str(x['id']))
            assert ident in selected and ident not in seen
            ref=selected[ident]
            assert ref['asset_sha256']==x['asset_sha256']
            seen.add(ident)
            for field in ('video','image','thumbnail'):
                name=x.get(field)
                if not name:continue
                assert re.fullmatch(r'[A-Za-z0-9._-]{1,150}\.(mp4|webp|jpg|jpeg|png)',name)
                assert name not in files
                p=root/name
                with z.open(name) as src,p.open('wb') as dst:shutil.copyfileobj(src,dst)
                with p.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
                if field!='thumbnail':assert digest==ref['asset_sha256'],name
                files[name]={'name':name,'bytes':p.stat().st_size,'sha256':digest}
assert len(seen)==650 and len(files)==1294,(len(seen),len(files))
p=root/'catalog.json'
p.write_text(json.dumps({'publication':'review_only_unverified_reuse','items':catalog,'count':650},ensure_ascii=False,separators=(',',':')))
files[p.name]={'name':p.name,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
total=sum(f['bytes'] for f in files.values())
assert total<=LIMIT and all(0<f['bytes']<=60_000_000 for f in files.values())
print('UPLOAD_PLAN',len(files),total,flush=True)
plan=json.dumps({'items':650,'files':sorted(files.values(),key=lambda x:x['name'])},separators=(',',':')).encode()
lock=threading.Lock();token='';renew_at=0
def auth(refresh=False):
    global token,renew_at
    with lock:
        if refresh or time.monotonic()>=renew_at:
            r=requests.get(os.environ['ACTIONS_ID_TOKEN_REQUEST_URL'],params={'audience':AUD},headers={'Authorization':'Bearer '+os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']},timeout=30)
            r.raise_for_status()
            token=r.json()['value'];renew_at=time.monotonic()+180
        return 'Bearer '+token
def put(path,payload,length):
    for attempt in range(5):
        try:
            h={'Authorization':auth(),'Content-Length':str(length)}
            if isinstance(payload,pathlib.Path):
                with payload.open('rb') as f:r=requests.put(BASE+path,data=f,headers=h,timeout=(30,180))
            else:r=requests.put(BASE+path,data=payload,headers=h,timeout=(30,180))
            if r.status_code==401 and attempt<2:auth(True);time.sleep(2);continue
            if r.status_code in (429,500,502,503,504):raise requests.RequestException('Retryable HTTP '+str(r.status_code))
            if not r.ok:raise ValueError('Upload rejected '+str(r.status_code)+' '+r.text[:200])
            return r.json()
        except requests.RequestException:
            if attempt==4:raise
            time.sleep(2**attempt)
    raise RuntimeError('Request retries exhausted')
result=put('/plan',plan,len(plan));assert result.get('ok') and result['files']==len(files) and result['bytes']==total
def send(f):
    from urllib.parse import quote
    result=put('/object/'+quote(f['name'],safe=''),root/f['name'],f['bytes'])
    assert result.get('ok') and result['bytes']==f['bytes'] and result['sha256']==f['sha256'],f['name']
    return f
# Upload the catalogue only after its complete set of media is present.
done=[]
with cf.ThreadPoolExecutor(max_workers=5) as ex:
    for future in cf.as_completed([ex.submit(send,f) for n,f in files.items() if n!='catalog.json']):
        done.append(future.result())
        if len(done)%50==0:print('R2_VERIFIED_OBJECTS',len(done),flush=True)
done.append(send(files['catalog.json']))
assert len(done)==len(files)
pathlib.Path('r2-upload-report.json').write_text(json.dumps({'items':650,'objects':len(done),'bytes':total,'storage_budget':LIMIT,'publication':'private_review','verified':True,'files':done},indent=2))
print('R2_UPLOAD_COMPLETE',650,len(done),total,flush=True)
