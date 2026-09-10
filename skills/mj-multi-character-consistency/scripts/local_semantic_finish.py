"""Same-coordinate local edit: freeze base/alpha/candidate; preserve declared face RGB."""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageChops

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def save(p, value):
    with p.open('x',encoding='utf-8') as f: json.dump(value,f,ensure_ascii=False,indent=2)
def same(a,b): return ImageChops.difference(a,b).convert('RGB').getbbox() is None

def finish(config_path, out):
    cfg=read(config_path)
    root=config_path.parent.resolve()
    def source(item):
        p=(root/item['path']).resolve()
        if not p.is_relative_to(root): raise ValueError('Case reference escapes case')
        if sha(p)!=item['sha256']: raise ValueError('Changed source')
        return p
    base_path=source(cfg['base']); candidate_path=source(cfg['candidate']); alpha_path=source(cfg['alpha'])
    for authority in cfg.get('authorities',[]): source(authority)
    if not cfg.get('authorities'): raise ValueError('Missing identity authority evidence')
    base=Image.open(base_path).convert('RGB'); candidate=Image.open(candidate_path).convert('RGB'); alpha=Image.open(alpha_path).convert('L')
    if base.size!=candidate.size or base.size!=alpha.size: raise ValueError('Same native dimensions required; no implicit warping/resizing')
    if not cfg.get('faces') or len({p['id'] for p in cfg['faces']})!=len(cfg['faces']): raise ValueError('Missing/duplicate person IDs')
    for item in cfg['faces']:
        x0,y0,x1,y1=item['box']
        if not (0<=x0<x1<=base.width and 0<=y0<y1<=base.height): raise ValueError('Invalid face box')
        if alpha.crop(item['box']).getextrema()!=(0,0): raise ValueError('Edit overlaps protected face; use semantic relight review instead')
    if alpha.getextrema()==(0,0): raise ValueError('Empty edit mask')
    result=Image.composite(candidate,base,alpha)
    checks={item['id']:same(result.crop(item['box']),base.crop(item['box'])) for item in cfg['faces']}
    outside=alpha.point(lambda v:255 if v==0 else 0)
    outside_ok=ImageChops.multiply(ImageChops.difference(result,base),outside.convert('RGB')).getbbox() is None
    if not all(checks.values()) or not outside_ok: raise ValueError('Pixel protection failed')
    out.mkdir(exist_ok=False)
    result.save(out/'composite.png')
    save(out/'pixel-contract.json',{'schema':'semantic-local-v1','config_sha256':sha(config_path),'sources':{'base':cfg['base'],'candidate':cfg['candidate'],'alpha':cfg['alpha']},'face_rgb_exact_to_base':checks,'outside_alpha_zero_exact':outside_ok,'output_sha256':sha(out/'composite.png'),'identity_authority_is_not_base':True,'visual_review':'NOT_RUN','identity_guarantee':'Only declared RGB boxes equal reviewed base. Not original-root identity recognition.'})
    save(out/'visual-review.json',{'schema':'semantic-local-v1','output_sha256':sha(out/'composite.png'),'characters':{p['id']:{k:'UNKNOWN' for k in ['identity','age','hair','wardrobe','props','seam']} for p in cfg['faces']},'count':'UNKNOWN','mapping':'UNKNOWN','style':'UNKNOWN','full_acceptance':'UNKNOWN','independent_qc':False})
    return checks

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('config',type=Path); parser.add_argument('out',type=Path)
    args=parser.parse_args(); print(json.dumps(finish(args.config.resolve(),args.out.resolve())))
if __name__=='__main__': main()
