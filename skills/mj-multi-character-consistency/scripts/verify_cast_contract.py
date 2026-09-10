"""Recompute strict v2 cast provenance and decoded pixels; not visual acceptance.

Rebuilds the frozen source layout in a temporary directory. Never edits inputs,
approves a face/view, calls a provider, or trusts claimed pixel statistics.
"""
import argparse
import json
import tempfile
from pathlib import Path
from PIL import Image
from build_locked_canvas import build, frozen_ref, sha
from restore_locked_regions import composite, equal_pixels


def verify_cast(manifest_path, candidate_path, output_path, expected_request=None):
    manifest_path=Path(manifest_path).resolve()
    candidate_path=Path(candidate_path).resolve()
    output_path=Path(output_path).resolve()
    if len({manifest_path,candidate_path,output_path})!=3:
        raise ValueError('Manifest, original candidate and final output must be distinct')
    manifest_hash=sha(manifest_path)
    manifest=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    if not isinstance(manifest,dict) or manifest.get('schema_version')!=2:
        raise ValueError('Strict delivery requires a v2 source-derived layout manifest')
    base=manifest_path.parent
    config=frozen_ref(manifest.get('config'),base)
    request=frozen_ref(manifest.get('request'),base)
    canvas_ref=frozen_ref(manifest.get('canvas'),base)
    mask_ref=frozen_ref(manifest.get('mask'),base)
    if expected_request is not None:
        claimed=frozen_ref(expected_request,base)
        if claimed != request:
            raise ValueError('Review request is not the layout request')
    with tempfile.TemporaryDirectory(prefix='mj-cast-rebuild-') as directory:
        rebuilt=build(config['path'],Path(directory)/'rebuilt')
        if rebuilt.get('schema_version')!=2 or rebuilt.get('request')!=request:
            raise ValueError('Layout config is not bound to the frozen request')
        for key in ('characters','expected_ids','canvas_size'):
            if manifest.get(key)!=rebuilt.get(key):
                raise ValueError('Manifest differs from source-derived '+key)
        with Image.open(rebuilt['canvas']['path']) as image:
            source_canvas=image.copy()
        with Image.open(rebuilt['mask']['path']) as image:
            source_mask=image.copy()
    with Image.open(canvas_ref['path']) as image:
        canvas=image.copy()
    with Image.open(mask_ref['path']) as image:
        mask=image.copy()
    for actual,derived,label in ((canvas,source_canvas,'canvas'),(mask,source_mask,'mask')):
        if actual.mode!=derived.mode or actual.size!=derived.size or actual.tobytes()!=derived.tobytes():
            raise ValueError('Frozen '+label+' is not derivable from declared sources and geometry')
    candidate_hash=sha(candidate_path);output_hash=sha(output_path)
    with Image.open(candidate_path) as image:
        candidate=image.copy()
    with Image.open(output_path) as image:
        if image.format!='PNG' or output_path.suffix.lower()!='.png':
            raise ValueError('Strict final output must be a decodable lossless PNG')
        if image.mode not in ('RGB','RGBA'):
            raise ValueError('Strict final output must be RGB or opaque RGBA')
        if image.mode=='RGBA' and image.getchannel('A').getextrema()!=(255,255):
            raise ValueError('Strict final output must be opaque')
        output=image.convert('RGB')
    expected,outside=composite(canvas,candidate,mask)
    if output.size!=expected.size:
        raise ValueError('Final output has a different coordinate grid')
    per_person=[]
    for character in manifest['characters']:
        with Image.open(character['matte']['path']) as image:
            alpha=image.resize(tuple(character['output_size']),Image.Resampling.BILINEAR)
        person_mask=Image.new('L',canvas.size)
        person_mask.paste(alpha.point(lambda p:255 if p==255 else 0),tuple(character['position']))
        check=equal_pixels(canvas,output,person_mask)
        if check['pixels']<=0 or check['pixels']!=character['opaque_pixels'] or not check['all_identical']:
            raise ValueError('Unprotected or changed character core: '+character['id'])
        per_person.append({'id':character['id'],'root':character['root'],
                           'view':character['approved_view'],'position':character['position'],
                           'output_size':character['output_size'],
                           'protected_boxes_crop':character['protected_boxes_crop'],
                           'core_check':check})
    core_check=equal_pixels(canvas,output,mask)
    outside_check=equal_pixels(candidate,output,outside)
    if (not core_check['all_identical'] or not outside_check['all_identical'] or
        sum(person['core_check']['pixels'] for person in per_person)!=core_check['pixels']):
        raise ValueError('Global and per-person pixel contracts disagree')
    if expected.tobytes()!=output.tobytes():
        raise ValueError('Final output is not the deterministic composite of frozen inputs')
    frozen_inputs=[config,request,canvas_ref,mask_ref]
    for character in manifest['characters']:
        frozen_inputs.extend([character['source'],character['matte'],character['root'],
                              character['approved_view'],character['approved_view']['approval_evidence']])
    if (sha(manifest_path)!=manifest_hash or sha(candidate_path)!=candidate_hash or
        sha(output_path)!=output_hash or any(sha(item['path'])!=item['sha256'] for item in frozen_inputs)):
        raise ValueError('Frozen input changed during verification')
    return {'schema_version':2,'status':'CAST_PIXEL_CONTRACT_PASS',
            'scope':'Only declared frozen working-canvas cores; semantic face coverage, visual seams and scene acceptance require separate review.',
            'layout_manifest':{'path':str(manifest_path),'sha256':manifest_hash},
            'request':request,'expected_ids':manifest['expected_ids'],
            'inputs':{'canvas':canvas_ref,'mask':mask_ref,
                      'candidate':{'path':str(candidate_path),'sha256':candidate_hash}},
            'output':{'path':str(output_path),'sha256':output_hash},
            'core_check':core_check,'outside_check':outside_check,'per_person':per_person,
            'deterministic_composite_exact':True,
            'visual_mask_coverage_review':'NOT_RUN','visual_seam_review':'NOT_RUN','scene_review':'NOT_RUN'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for field in ('manifest','candidate','output','report'):
        parser.add_argument('--'+field,required=True,type=Path)
    args=parser.parse_args()
    report_path=args.report.resolve()
    if report_path.exists():
        raise FileExistsError('Report already exists; use a new version')
    if report_path in {args.manifest.resolve(),args.candidate.resolve(),args.output.resolve()}:
        raise ValueError('Report path must not alias an input')
    result=verify_cast(args.manifest,args.candidate,args.output)
    report_path.parent.mkdir(parents=True,exist_ok=True)
    with report_path.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
