"""Restore an archived MJ batch, verify every cast region, and prepare UNKNOWN reviews.

This never calls Midjourney or accepts a picture visually. Requires Pillow.
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageDraw
from restore_locked_regions import restore


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def ref(p): return {'path':str(Path(p).resolve()),'sha256':sha(p)}
def dump(p,obj): p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def validate_job(job_id, expected_count):
    if not isinstance(job_id,str) or not re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}',job_id):
        raise ValueError('Real MJ UUID required, not an optimistic ID')
    if type(expected_count)!=int or not 1<=expected_count<=4:
        raise ValueError('expected count must be 1..4')


def collect_originals(raw_dir, expected_count=4, canvas_size=None):
    """Read the exact numbered archive, retaining original names/bytes/formats.

    Counts are an operator declaration, not proof of the provider's batch size.
    Existing extra indices cannot be hidden with a smaller expected_count.
    """
    if type(expected_count)!=int or not 1<=expected_count<=4:
        raise ValueError('expected count must be 1..4')
    raw_dir=Path(raw_dir).resolve()
    if not raw_dir.is_dir(): raise ValueError('Original archive directory is missing')
    formats={'.jpeg':'JPEG','.jpg':'JPEG','.png':'PNG','.webp':'WEBP'}
    indexed={}
    for path in sorted(raw_dir.iterdir()):
        match=re.fullmatch(r'candidate-(\d+)(\..+)',path.name,re.IGNORECASE)
        if not match: continue
        index=int(match.group(1))
        if not path.is_file() or path.suffix.lower() not in formats:
            raise ValueError('Unsupported numbered original: '+path.name)
        if index in indexed: raise ValueError('Duplicate candidate index: '+str(index))
        indexed[index]=path
    required=set(range(expected_count))
    if set(indexed)!=required:
        raise ValueError('Archive every expected original exactly once; missing indices '+
                         str(sorted(required-set(indexed)))+'; extra indices '+str(sorted(set(indexed)-required)))
    records=[]
    for index in range(expected_count):
        path=indexed[index]; before=sha(path)
        with Image.open(path) as image:
            if image.format!=formats[path.suffix.lower()]:
                raise ValueError('Original format does not match extension: '+path.name)
            if getattr(image,'n_frames',1)!=1: raise ValueError('Animated original is unsupported: '+path.name)
            image.load()
            if canvas_size is not None and list(image.size)!=list(canvas_size):
                raise ValueError('Original is not same-grid size: '+path.name)
            if image.mode not in ('RGB','RGBA'):
                raise ValueError('Original must be RGB or opaque RGBA: '+path.name)
            if image.mode=='RGBA' and image.getchannel('A').getextrema()!=(255,255):
                raise ValueError('Original must be fully opaque: '+path.name)
            size=list(image.size); actual_format=image.format
        if sha(path)!=before: raise RuntimeError('Original changed during preflight: '+path.name)
        records.append({'index':index,'path':str(path),'sha256':before,'format':actual_format,'size':size})
    return records


def finish(manifest_path, raw_dir, job_id, out_dir, expected_count=4):
    manifest_path=Path(manifest_path).resolve(); raw_dir=Path(raw_dir).resolve(); out_dir=Path(out_dir).resolve()
    if out_dir.exists(): raise FileExistsError('Use a new output directory')
    validate_job(job_id,expected_count)
    manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    if manifest.get('schema_version')!=2: raise ValueError('Strict v2 layout manifest required')
    canvas=(manifest_path.parent/manifest['canvas']['path']).resolve()
    mask=(manifest_path.parent/manifest['mask']['path']).resolve()
    if sha(canvas)!=manifest['canvas']['sha256'] or sha(mask)!=manifest['mask']['sha256']:
        raise ValueError('Frozen canvas/mask changed')
    req_ref=manifest['request']; request_path=(manifest_path.parent/req_ref['path']).resolve()
    if sha(request_path)!=req_ref['sha256']: raise ValueError('Frozen request changed')
    request=json.loads(request_path.read_text(encoding='utf-8-sig'))
    originals=collect_originals(raw_dir,expected_count,manifest['canvas_size'])
    raws=[Path(row['path']) for row in originals]
    out_dir.mkdir(parents=True,exist_ok=False)
    state={'status':'RUNNING','job_id':job_id,'expected_originals':expected_count,
           'originals':originals,'completed_candidate_indices':[],
           'recovery':'Preserve this directory; correct inputs and rerun into a new versioned output directory.'}
    dump(out_dir/'batch-state.json',state)
    try:
        result=_finish_preflighted(manifest_path,manifest,request_path,request,canvas,mask,
                                   raws,originals,job_id,out_dir,expected_count,state)
    except BaseException as exc:
        state.update(status='FAILED_NOT_DELIVERABLE',error_type=type(exc).__name__,error=str(exc)[:2000])
        dump(out_dir/'batch-state.json',state)
        raise
    state.update(status='COMPLETED_REQUIRES_VISUAL_REVIEW')
    state.pop('active_candidate_index',None)
    dump(out_dir/'batch-state.json',state)
    return result


def _finish_preflighted(manifest_path,manifest,request_path,request,canvas,mask,
                       raws,originals,job_id,out_dir,expected_count,state):
    chars={c['id']:c for c in manifest['characters']}; ids=manifest['expected_ids']
    frozen=Image.open(canvas).convert('RGB'); summary=[]
    comparison=Image.new('RGB',(1456,expected_count*438),'#eeeeee'); cd=ImageDraw.Draw(comparison)
    root_comparison=Image.new('RGB',(len(ids)*312,(1+2*expected_count)*340),'#eeeeee'); rd=ImageDraw.Draw(root_comparison)
    def head_tile(im,c):
        x,y=c['position']; w,h=c['output_size']
        crop=im.crop((x,y,x+w,y+h)); crop.thumbnail((308,308),Image.Resampling.LANCZOS)
        return crop
    for j,cid in enumerate(ids):
        root_comparison.paste(head_tile(frozen,chars[cid]),(j*312,28))
        rd.text((j*312+5,8),cid+' frozen working view',fill='black')
    for i,raw in enumerate(raws):
        state['active_candidate_index']=i
        dump(out_dir/'batch-state.json',state)
        composite=out_dir/f'candidate-{i}-restored.png'
        base_report=out_dir/f'candidate-{i}-restore.json'
        restore(canvas,raw,mask,composite,base_report,
                {'canvas':manifest['canvas']['sha256'],'mask':manifest['mask']['sha256'],'candidate':originals[i]['sha256']})
        cast_report=out_dir/f'candidate-{i}-cast-contract.json'
        run=subprocess.run([sys.executable,'-B','-X','utf8',str(Path(__file__).with_name('verify_cast_contract.py')),
            '--manifest',str(manifest_path),'--candidate',str(raw),'--output',str(composite),'--report',str(cast_report)],
            capture_output=True,text=True,encoding='utf-8')
        if run.returncode: raise RuntimeError('Cast verification failed: '+run.stdout[-2000:]+run.stderr[-2000:])
        original=Image.open(raw).convert('RGB'); restored=Image.open(composite).convert('RGB')
        for k,im,label in [(0,original,'raw MJ'),(1,restored,'deterministic composite')]:
            tile=im.copy();tile.thumbnail((728,408),Image.Resampling.LANCZOS)
            comparison.paste(tile,(k*728+(728-tile.width)//2,i*438+30+(408-tile.height)//2))
            cd.text((k*728+7,i*438+8),f'candidate {i} / {label}',fill='black')
            for j,cid in enumerate(ids):
                row=1+i*2+k
                root_comparison.paste(head_tile(im,chars[cid]),(j*312,row*340+28))
                rd.text((j*312+5,row*340+8),f'{cid} / {i} / {label}',fill='black')
        review={'schema_version':2,'job_id':job_id,'source_job_id':job_id,'job_status':'COMPLETED',
            'scope':request.get('scene_description','Frozen working-view identity and scene review'),
            'output_kind':'deterministic_composite','output':ref(composite),'original_output':ref(raw),
            'request':ref(request_path),'layout_manifest':ref(manifest_path),
            'pixel_contract_path':str(cast_report),'expected_ids':ids,'observed_count':None,
            'mapping_status':'UNKNOWN','anatomy_status':'UNKNOWN','style_status':'UNKNOWN',
            'reference_files':{c['id']:ref(request_path.parent/c['root']['path']) for c in request['characters']},
            'characters':[{'id':cid,**{k:'UNKNOWN' for k in ('identity','hair','age','wardrobe','props','mask_coverage','seam')},
                           'notes':'NOT_REVIEWED; inspect approved view, raw MJ, restored output and mask.'} for cid in ids],
            'reviewer':'PENDING','review_method':'NOT_RUN','evidence_path':str(out_dir/'root-comparison.jpg')}
        if request.get('required_scene_checks'):
            review['additional_requirements']={k:'UNKNOWN' for k in request['required_scene_checks']}
        dump(out_dir/f'candidate-{i}-review.json',review)
        summary.append({'candidate':i,'raw':ref(raw),'composite':ref(composite),'cast_contract':ref(cast_report),
                        'visual_review':'NOT_RUN'})
        state['completed_candidate_indices'].append(i)
        dump(out_dir/'batch-state.json',state)
    comparison.save(out_dir/'raw-versus-composites.jpg',quality=95)
    root_comparison.save(out_dir/'root-comparison.jpg',quality=95)
    report={'status':'RESTORED_AND_PIXEL_VERIFIED_REQUIRES_VISUAL_REVIEW','job_id':job_id,
            'expected_originals':expected_count,'processed':len(summary),'manifest':ref(manifest_path),'candidates':summary,
            'warning':'Not a delivery pass. Complete all individual, seam and scene reviews then run review_gate.py.'}
    dump(out_dir/'batch.json',report)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('manifest','raw_dir','job_id','out_dir'): p.add_argument('--'+key.replace('_','-'),required=True)
    p.add_argument('--expected-count',type=int,default=4)
    a=p.parse_args(); result=finish(a.manifest,a.raw_dir,a.job_id,a.out_dir,a.expected_count)
    print(json.dumps({'status':result['status'],'processed':result['processed'],'output':a.out_dir},ensure_ascii=False))


if __name__=='__main__': main()
