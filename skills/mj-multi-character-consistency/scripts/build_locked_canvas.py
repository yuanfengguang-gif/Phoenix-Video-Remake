"""Build a same-grid cast canvas from explicit source crops and reviewed mattes.

This is deterministic image preparation, not identity recognition or approval.
Requires Pillow. Does not contact MJ. Approval evidence remains a human gate.
"""
import argparse
import hashlib
import json
from pathlib import Path
from PIL import Image, ImageChops

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def ints(value, count, label, positive=False):
    if not isinstance(value,list) or len(value)!=count or any(type(n)!=int for n in value):
        raise ValueError(label+' requires integer coordinates')
    if positive and any(n<=0 for n in value):
        raise ValueError(label+' must be positive')
    return value

def box(value, size, label):
    left,top,right,bottom=ints(value,4,label)
    if not (0<=left<right<=size[0] and 0<=top<bottom<=size[1]):
        raise ValueError(label+' outside bounds or empty')
    return left,top,right,bottom

def file_ref(ref, base):
    if not isinstance(ref,dict) or not isinstance(ref.get('path'),str):
        raise ValueError('file reference missing')
    path=(base/ref['path']).resolve()
    if sha(path)!=str(ref.get('sha256','')).lower():
        raise ValueError('input SHA256 mismatch: '+str(path))
    return path

def frozen_ref(ref, base):
    path=file_ref(ref,base)
    if path.stat().st_size == 0:
        raise ValueError('Empty frozen input: '+str(path))
    return {'path':str(path),'sha256':sha(path)}

def load_request(ref, base):
    """Validate explicit root -> approved-view declarations, not human approval truth."""
    request_ref=frozen_ref(ref,base)
    path=Path(request_ref['path'])
    request=json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(request,dict) or request.get('schema_version') != 2:
        raise ValueError('Strict request schema_version must be 2')
    ids=request.get('expected_ids')
    if (not isinstance(ids,list) or not ids or
        any(not isinstance(cid,str) or not cid.strip() for cid in ids) or len(set(ids))!=len(ids)):
        raise ValueError('Strict request requires unique expected_ids')
    rows=request.get('characters')
    if not isinstance(rows,list) or len(rows)!=len(ids):
        raise ValueError('Request must declare every root and approved view')
    resolved={}; inputs={path:request_ref['sha256']}
    for row in rows:
        if not isinstance(row,dict) or row.get('id') not in ids or row['id'] in resolved:
            raise ValueError('Request character IDs mismatch')
        root=frozen_ref(row.get('root'),path.parent)
        view=row.get('view')
        if not isinstance(view,dict) or not isinstance(view.get('view_id'),str) or not view['view_id'].strip():
            raise ValueError('Explicit approved view_id required')
        view_file=frozen_ref(view,path.parent)
        approval=frozen_ref(view.get('approval_evidence'),path.parent)
        with Image.open(root['path']) as root_image:
            root_image.load()
        view_file.update(view_id=view['view_id'],approval_evidence=approval)
        resolved[row['id']]={'root':root,'view':view_file}
        for item in (root,view_file,approval): inputs[Path(item['path'])]=item['sha256']
    return request_ref,ids,resolved,inputs

def build(config_path, output_dir):
    config_path=Path(config_path).resolve(); output_dir=Path(output_dir).resolve()
    if output_dir.exists():
        raise FileExistsError('Output directory exists; use a new version')
    config=json.loads(config_path.read_text(encoding='utf-8-sig'))
    if not isinstance(config,dict) or config.get('schema_version',1) not in (1,2):
        raise ValueError('Unsupported layout schema_version')
    strict=config.get('schema_version') == 2
    request_ref=None; expected_ids=None; bindings={}; request_inputs={}
    if strict:
        request_ref,expected_ids,bindings,request_inputs=load_request(config.get('request'),config_path.parent)
    elif 'request' in config:
        raise ValueError('Request binding requires schema_version 2')
    size=tuple(ints(config.get('canvas_size'),2,'canvas_size',True))
    if max(size)>8192 or size[0]*size[1]>33554432:
        raise ValueError('Canvas exceeds local preparation safety bound')
    cast=config.get('characters')
    if not isinstance(cast,list) or not cast:
        raise ValueError('At least one explicit character required')
    canvas=Image.new('RGBA',size)
    occupied=Image.new('L',size)
    records=[]; seen=set(); inputs={config_path:sha(config_path),**request_inputs}
    for character in cast:
        if not isinstance(character,dict):
            raise ValueError('Each character must be an object')
        cid=character.get('id')
        if not isinstance(cid,str) or not cid.strip() or cid in seen:
            raise ValueError('Missing or duplicate character ID')
        seen.add(cid)
        for field in ('view_id','approval_evidence'):
            if not isinstance(character.get(field),str) or not character[field].strip():
                raise ValueError(field+' declaration missing')
        source=file_ref(character.get('source'),config_path.parent)
        matte_path=file_ref(character.get('matte'),config_path.parent)
        inputs[source]=sha(source); inputs[matte_path]=sha(matte_path)
        if strict:
            bound=bindings.get(cid)
            if (not bound or source!=Path(bound['view']['path']) or
                inputs[source]!=bound['view']['sha256'] or character['view_id']!=bound['view']['view_id']):
                raise ValueError('Character source/view does not match frozen request: '+cid)
        with Image.open(source) as original:
            bounds=box(character.get('crop'),original.size,'source crop')
            if original.convert('RGBA').getchannel('A').crop(bounds).getextrema()!=(255,255):
                raise ValueError('Source crop must be opaque; provide a separate reviewed matte')
            crop=original.convert('RGB').crop(bounds)
        with Image.open(matte_path) as matte_file:
            if matte_file.mode!='L' or matte_file.size!=crop.size:
                raise ValueError('Matte must be L mode and match crop dimensions')
            matte=matte_file.copy()
        regions=character.get('protected_boxes_crop')
        if not isinstance(regions,list) or not regions:
            raise ValueError('Reviewed face/ornament protection boxes required')
        for region in regions:
            region=box(region,crop.size,'protected region')
            if matte.crop(region).getextrema()!=(255,255):
                raise ValueError('Protected face/ornament region not fully opaque')
        target=tuple(ints(character.get('output_size'),2,'output_size',True))
        if target[0]*crop.height != target[1]*crop.width:
            raise ValueError('Only uniform scaling is allowed')
        x,y=ints(character.get('position'),2,'position')
        if x<0 or y<0 or x+target[0]>size[0] or y+target[1]>size[1]:
            raise ValueError('Head would be clipped by canvas')
        rgb=crop.resize(target,Image.Resampling.LANCZOS)
        alpha=matte.resize(target,Image.Resampling.BILINEAR)
        protected=alpha.point(lambda p:255 if p==255 else 0)
        if not protected.getbbox():
            raise ValueError('No protected pixels remain after transform')
        # Verify mapped declared regions, not only a nonempty global mask.
        for left,top,right,bottom in regions:
            mapped=(left*target[0]//crop.width,top*target[1]//crop.height,
                    (right*target[0]+crop.width-1)//crop.width,
                    (bottom*target[1]+crop.height-1)//crop.height)
            if protected.crop(mapped).getextrema()!=(255,255):
                raise ValueError('Mapped identity region crosses a soft edge')
        placed=Image.new('L',size);placed.paste(alpha,(x,y))
        if ImageChops.multiply(occupied.point(lambda p:255 if p else 0),
                               placed.point(lambda p:255 if p else 0)).getbbox():
            raise ValueError('Head layers overlap; use a non-occluding layout')
        occupied=ImageChops.lighter(occupied,placed)
        layer=rgb.convert('RGBA');layer.putalpha(alpha)
        # Transparent bounding-box overlap must not erase a previous head.
        # Nonzero-alpha overlap was rejected above; source-over preserves both.
        canvas.alpha_composite(layer,(x,y))
        records.append({'id':cid,'view_id':character['view_id'],
                        'approval_evidence':character['approval_evidence'],
                        'source':{'path':str(source),'sha256':inputs[source]},
                        'matte':{'path':str(matte_path),'sha256':inputs[matte_path]},
                        'crop':list(bounds),'output_size':list(target),'position':[x,y],
                        'protected_boxes_crop':regions,
                        'opaque_pixels':protected.histogram()[255]})
        if strict:
            records[-1]['root']=bindings[cid]['root']
            records[-1]['approved_view']=bindings[cid]['view']
    if strict and seen!=set(expected_ids):
        raise ValueError('Layout must cover every requested character exactly once')
    if any(sha(path)!=expected for path,expected in inputs.items()):
        raise RuntimeError('Input changed during build')
    output_dir.mkdir(parents=True,exist_ok=False)
    canvas_path=output_dir/'head-anchors.png';mask_path=output_dir/'protected-mask.png'
    canvas.save(canvas_path)
    canvas.getchannel('A').point(lambda p:255 if p==255 else 0).save(mask_path)
    manifest={'schema_version':2 if strict else 1,
              'status':'PREPARED_REQUIRES_VISUAL_MASK_REVIEW','canvas_size':list(size),
              'config':{'path':str(config_path),'sha256':inputs[config_path]},
              'canvas':{'path':str(canvas_path),'sha256':sha(canvas_path)},
              'mask':{'path':str(mask_path),'sha256':sha(mask_path)},'characters':records,
              'scope':'Declared box coverage only; no semantic face detection, identity approval or remote generation.'}
    if strict:
        manifest['request']=request_ref
        manifest['expected_ids']=expected_ids
    (output_dir/'layout-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return manifest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config',type=Path);parser.add_argument('output_dir',type=Path)
    args=parser.parse_args()
    print(json.dumps(build(args.config,args.output_dir),ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
