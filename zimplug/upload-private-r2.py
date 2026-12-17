import concurrent.futures as cf, hashlib, json, mimetypes, os, pathlib, re, tempfile, zipfile
import boto3
from botocore.config import Config

account=os.environ['CF_ACCOUNT_ID']
bucket=os.environ['R2_BUCKET']
prefix='zimplug-review/v1/'
if not re.fullmatch(r'[a-f0-9]{32}',account): raise SystemExit('Invalid Cloudflare account ID')
if not re.fullmatch(r'[a-z0-9][a-z0-9-]{1,61}[a-z0-9]',bucket): raise SystemExit('Invalid R2 bucket name')
s3=boto3.client('s3',endpoint_url=f'https://{account}.r2.cloudflarestorage.com',
 aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],
 region_name='auto',config=Config(signature_version='s3v4',retries={'max_attempts':5,'mode':'standard'}))
report=json.loads(pathlib.Path('final-report/report.json').read_text())
catalog=json.loads(pathlib.Path('final-report/catalog.json').read_text())
assert report['selected_media']==len(catalog)==650 and report['selected_accounts']==130
assert all(x.get('status')=='review_only' for x in catalog), 'Unexpected publication status'
assert len({(x['source_type'],str(x['id'])) for x in catalog})==650
selected={str(x['id']):x for x in catalog}
seen=set(); uploaded=[]; all_objects=set()
def send(task):
    path,key,ctype,expected=task
    with path.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    if expected and digest!=expected: raise ValueError(f'Checksum mismatch: {path.name}')
    size=path.stat().st_size
    s3.upload_file(str(path),bucket,key,ExtraArgs={'ContentType':ctype,'CacheControl':'private, no-store','Metadata':{'sha256':digest,'publication':'review-only'}})
    h=s3.head_object(Bucket=bucket,Key=key)
    if h['ContentLength']!=size or h['Metadata'].get('sha256')!=digest: raise ValueError(f'Upload verification failed: {path.name}')
    return {'key':key,'bytes':size,'sha256':digest}
archives=sorted(pathlib.Path('final-packs').rglob('zimplug-review-*.zip'))
assert archives,'No review archives'
for archive in archives:
    with tempfile.TemporaryDirectory() as td, zipfile.ZipFile(archive) as z:
        root=pathlib.Path(td); rows=json.loads(z.read('manifest.json')); tasks=[]
        for x in rows:
            ident=str(x['id']); ref=selected.get(ident)
            assert ref and ref.get('asset_sha256')==x.get('asset_sha256')
            if ident in seen: raise ValueError(f'Duplicate item: {ident}')
            seen.add(ident)
            for field in ('video','image','thumbnail'):
                name=x.get(field)
                if not name: continue
                if not re.fullmatch(r'[A-Za-z0-9._-]+\.(mp4|webp|jpg|jpeg|png)',name): raise ValueError('Unexpected media filename')
                key=prefix+'media/'+name
                if key in all_objects: continue
                all_objects.add(key)
                f=root/name
                with z.open(name) as src,f.open('wb') as dst:
                    import shutil
                    shutil.copyfileobj(src,dst)
                tasks.append((f,key,mimetypes.guess_type(name)[0] or 'application/octet-stream',x.get('asset_sha256') if field in ('video','image') else None))
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            uploaded.extend(ex.map(send,tasks))
    print('VERIFIED_ITEMS',len(seen),'VERIFIED_OBJECTS',len(uploaded),flush=True)
assert len(seen)==650
# Manifest remains private; no public ACL or release is created.
manifest={'publication':'review_only_unverified_reuse','prefix':prefix,'count':len(seen),'items':catalog}
body=json.dumps(manifest,ensure_ascii=False).encode()
s3.put_object(Bucket=bucket,Key=prefix+'catalog.json',Body=body,ContentType='application/json',CacheControl='private, no-store')
assert s3.head_object(Bucket=bucket,Key=prefix+'catalog.json')['ContentLength']==len(body)
pathlib.Path('r2-upload-report.json').write_text(json.dumps({'items':len(seen),'objects':len(uploaded)+1,'bytes':sum(x['bytes'] for x in uploaded)+len(body),'publication':'private_review','verified':True,'objects_verified':uploaded},indent=2))
print('R2_UPLOAD_COMPLETE',len(seen),len(uploaded)+1,flush=True)
