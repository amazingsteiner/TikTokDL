import concurrent.futures as cf, hashlib, json, pathlib, subprocess, shutil, os
import av, imageio_ffmpeg, urllib.request, io
FFMPEG=imageio_ffmpeg.get_ffmpeg_exe()
from PIL import Image
ROOT=pathlib.Path('zimplug-output'); ROOT.mkdir(exist_ok=True)
sources=json.loads(pathlib.Path(os.environ['SOURCE_MANIFEST']).read_text())
sources=sources[int(os.environ.get('SHARD','0'))::int(os.environ.get('SHARDS','1'))]
def run(cmd,timeout=100):
    return subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=timeout)
def process(s):
    id=s['id']; raw=ROOT/(id+'.source.mp4'); out=ROOT/(id+'.mp4'); thumb=ROOT/(id+'.webp')
    try:
        run(['yt-dlp','--no-overwrites','--socket-timeout','15','--retries','0','--extractor-retries','0','--format','b[ext=mp4]','-o',str(raw),s['url']],65)
        with av.open(str(raw)) as c:
            assert c.streams.video and next(c.decode(video=0),None) is not None
        run([FFMPEG,'-y','-v','error','-threads','2','-i',str(raw),'-vf','scale=480:-2:force_original_aspect_ratio=decrease:force_divisible_by=2,fps=24','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','29','-maxrate','550k','-bufsize','1100k','-c:a','aac','-b:a','64k','-movflags','+faststart',str(out)],120)
        run([FFMPEG,'-y','-v','error','-ss','0','-i',str(out),'-frames:v','1','-vf','scale=360:-2','-c:v','libwebp','-quality','72',str(thumb)],30)
        with av.open(str(out)) as c:
            v=c.streams.video[0]
            assert next(c.decode(video=0),None) is not None
            w,h=v.width,v.height
        with Image.open(thumb) as im: im.verify()
        return dict(s,video=out.name,thumbnail=thumb.name,sha256=hashlib.sha256(raw.read_bytes()).hexdigest(),source_bytes=raw.stat().st_size,bytes=out.stat().st_size,width=w,height=h)
    except Exception as e:
        for p in [out,thumb]: p.unlink(missing_ok=True)
        return dict(s,error=str(e)[:240])
    finally:
        raw.unlink(missing_ok=True)
with cf.ThreadPoolExecutor(max_workers=3) as ex:
    rows=list(ex.map(process,sources))
good=[];errors=[];seen=set()
for r in rows:
    if 'error' in r: errors.append(r);continue
    if r['sha256'] in seen:
        for f in [r['video'],r['thumbnail']]: (ROOT/f).unlink(missing_ok=True)
        continue
    seen.add(r['sha256']);good.append(r)
for s in []:
    try:
        req=urllib.request.Request(s['url'],headers={'User-Agent':'Mozilla/5.0'})
        with urllib.request.urlopen(req,timeout=15) as res: data=res.read(12*1024*1024)
        digest=hashlib.sha256(data).hexdigest()
        if digest in seen: continue
        out=ROOT/('fb-'+s['id']+'.webp')
        with Image.open(io.BytesIO(data)) as im:
            im=im.convert('RGB'); im.thumbnail((960,960)); im.save(out,'WEBP',quality=78)
            w,h=im.size
        seen.add(digest)
        good.append(dict(s,image=out.name,sha256=digest,bytes=out.stat().st_size,width=w,height=h))
    except Exception as e: errors.append(dict(s,error=str(e)[:240]))
(ROOT/'manifest.json').write_text(json.dumps(good,indent=2,ensure_ascii=False))
(ROOT/'errors.json').write_text(json.dumps(errors,indent=2,ensure_ascii=False))
print('VERIFIED',len(good),'FAILED',len(errors),'BUSINESSES',len(set(r['handle'] for r in good)))
if not good: raise SystemExit('No valid media')
