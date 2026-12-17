import pathlib,json,hashlib,zipfile,collections,shutil
ROOT=pathlib.Path('retrieved'); OUT=pathlib.Path('review'); OUT.mkdir(exist_ok=True)
goals={'Fashion and beauty':(30,150),'Food and groceries':(20,100),'Property and rentals':(20,100),'Electronics':(15,75),'Construction':(15,75),'Local services':(20,100),'Education':(10,50)}
seen_ids=set();seen_hashes=set();records=[];issues=[];duplicates=0
for p in sorted(ROOT.rglob('manifest.json')):
    for x in json.loads(p.read_text()):
        ident=(x.get('source_type'),str(x.get('id')))
        h=x.get('sha256')
        f=p.parent/(x.get('video') or x.get('image') or '')
        t=p.parent/x['thumbnail'] if x.get('thumbnail') else None
        if not f.is_file() or (t and not t.is_file()): issues.append({'id':x.get('id'),'error':'Missing asset'});continue
        if ident in seen_ids or (h and h in seen_hashes): duplicates+=1;continue
        seen_ids.add(ident);seen_hashes.add(h)
        y=dict(x); y['_path']=str(f);y['_thumb']=str(t) if t else None
        y['asset_sha256']=hashlib.sha256(f.read_bytes()).hexdigest()
        records.append(y)
for p in sorted(ROOT.rglob('errors.json')):
    try: issues.extend(json.loads(p.read_text()))
    except Exception: pass
selected=[];stats={}
for cat,(bg,mg) in goals.items():
    groups=collections.defaultdict(list)
    for x in records:
        if x.get('category')==cat: groups[x['handle']].append(x)
    # Prioritise accounts with enough media; then round robin across selected accounts.
    handles=sorted(groups,key=lambda k:(-len(groups[k]),k))[:bg]
    picked=[]
    for i in range(max([len(groups[k]) for k in handles],default=0)):
        for k in handles:
            if i<len(groups[k]) and len(picked)<mg:picked.append(groups[k][i])
    selected+=picked
    stats[cat]={'businesses':len(handles),'business_target':bg,'media':len(picked),'media_target':mg,'available_unique':sum(len(v) for v in groups.values())}
def clean(x): return {k:v for k,v in x.items() if not k.startswith('_')}
(OUT/'catalog.json').write_text(json.dumps([clean(x) for x in selected],ensure_ascii=False,indent=2))
(OUT/'all-validated.json').write_text(json.dumps([clean(x) for x in records],ensure_ascii=False,indent=2))
report={'available_unique':len(records),'selected_media':len(selected),'selected_accounts':len(set((x['category'],x['handle']) for x in selected)),'duplicates_removed':duplicates,'errors':len(issues),'categories':stats,'types':dict(collections.Counter(x['source_type'] for x in selected)),'publication':'review_only_unverified_reuse'}
(OUT/'report.json').write_text(json.dumps(report,indent=2))
(OUT/'errors.json').write_text(json.dumps(issues,ensure_ascii=False,indent=2))
# Native preview packages: no re-encoding, cap each archive at roughly 80 MB.
packs=[];group=[];size=0
for x in selected:
    n=pathlib.Path(x['_path']).stat().st_size+(pathlib.Path(x['_thumb']).stat().st_size if x['_thumb'] else 0)
    if group and size+n>80_000_000:packs.append(group);group=[];size=0
    group.append(x);size+=n
if group:packs.append(group)
for i,pack in enumerate(packs,1):
    with zipfile.ZipFile(OUT/f'zimplug-review-{i:03d}.zip','w',compression=zipfile.ZIP_STORED) as z:
        for x in pack:
            f=pathlib.Path(x['_path']);z.write(f,f.name)
            if x['_thumb']:
                t=pathlib.Path(x['_thumb']);z.write(t,t.name)
        z.writestr('manifest.json',json.dumps([clean(x) for x in pack],ensure_ascii=False,indent=2))
print('CONSOLIDATED_REPORT',json.dumps(report,separators=(',',':')))
print('REVIEW_PACKAGES',len(packs))
