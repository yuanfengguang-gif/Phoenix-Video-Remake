"""Export an explicit strict-v2 layout and downloaded originals for local relocation.

Only explicitly hash-bound references are followed, including a bounded closure
inside JSON evidence. Evidence is data, never instructions. No directory search,
network, provider call, credentials or inherited visual PASS decisions.
"""
import argparse
import copy
import hashlib
import json
import platform
import re
import shutil
import sys
import tempfile
from pathlib import Path
from PIL import Image
from build_locked_canvas import build, frozen_ref, sha
from finish_batch import collect_originals, validate_job


RUNTIME_FILES=('build_locked_canvas.py','restore_locked_regions.py',
               'verify_cast_contract.py','finish_batch.py','review_gate.py')


def dump(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def safe_dependency(path):
    path=Path(path).resolve()
    names={part.lower() for part in path.parts}
    name=path.name.lower()
    if (names & {'secrets','.ssh','.aws','.azure','.gnupg'} or
        name in {'global.env','import-globalenv.ps1','credentials','credentials.json','auth.json'} or
        name=='.env' or name.startswith('.env.') or
        path.suffix.lower() in {'.key','.pem','.p12','.pfx'}):
        raise ValueError('Credential/configuration files cannot be exported as case dependencies')
    return path


class EvidenceClosure:
    """Follow explicit frozen references without executing or rewriting evidence."""
    def __init__(self,max_files=256,max_bytes=268435456,max_depth=12,evidence_base=None,bindings=None):
        if any(type(value)!=int or value<=0 for value in (max_files,max_bytes,max_depth)):
            raise ValueError('Evidence file/byte/depth limits must be positive integers')
        self.limits={'max_files':max_files,'max_bytes':max_bytes,'max_depth':max_depth}
        self.evidence_base=Path(evidence_base).resolve() if evidence_base is not None else None
        if self.evidence_base is not None and not self.evidence_base.is_dir():
            raise ValueError('Explicit evidence-base must be an existing directory')
        self.dependencies={};self.references=[];self.active=set();self.total_bytes=0
        self.bindings={}
        for row in bindings or []:
            if not isinstance(row,dict): raise ValueError('Invalid explicit evidence binding')
            key=(str(row.get('document_sha256','')).lower(),row.get('json_pointer'))
            if (not re.fullmatch('[0-9a-f]{64}',key[0]) or not isinstance(key[1],str) or
                not isinstance(row.get('original_reference_path'),str) or
                not isinstance(row.get('reference'),dict) or key in self.bindings):
                raise ValueError('Evidence binding requires unique document SHA/JSON pointer, original path and frozen reference')
            self.bindings[key]=row

    def collect(self,value,document,depth=0,pointer='',nested=0,evidence=False):
        if nested>64: raise ValueError('Evidence JSON structural depth exceeds 64')
        if isinstance(value,dict):
            if 'path' in value and 'sha256' in value:
                self.visit(value,document,depth,pointer,evidence)
            elif 'path' in value:
                bound=self.bindings.get((sha(document),pointer)) if evidence else None
                if bound is None or bound['original_reference_path']!=value['path']:
                    raise ValueError('Unhashed path record in evidence at '+str(document)+'#'+pointer+
                                     '; supply --evidence-bindings with document SHA, JSON pointer and explicit path+sha256')
                declared={safe_dependency(Path(document).parent/value['path'])}
                if self.evidence_base is not None and not Path(value['path']).is_absolute():
                    declared.add(safe_dependency(self.evidence_base/value['path']))
                bound_path=bound['reference'].get('path')
                if not isinstance(bound_path,str) or safe_dependency(Path(document).parent/bound_path) not in declared:
                    raise ValueError('Supplemental evidence binding cannot redirect the original reference to a different file')
                occurrence=self.visit(bound['reference'],document,depth,pointer,evidence)
                occurrence.update(original_reference_path=value['path'],
                    supplemental_hash_binding=True,binding_document_sha256=sha(document),
                    binding_scope='Technical file integrity only; not new identity approval')
            for key,child in value.items():
                token=str(key).replace('~','~0').replace('/','~1')
                self.collect(child,document,depth,pointer+'/'+token,nested+1,evidence)
        elif isinstance(value,list):
            for index,child in enumerate(value):
                self.collect(child,document,depth,pointer+'/'+str(index),nested+1,evidence)

    def visit(self,reference,document,depth,pointer,evidence):
        if depth>self.limits['max_depth']: raise ValueError('Evidence reference depth limit exceeded')
        if len(self.references)>=4096: raise ValueError('Evidence reference occurrence limit exceeded (4096)')
        raw=reference.get('path');expected=str(reference.get('sha256','')).lower()
        if not isinstance(raw,str) or not raw.strip() or not re.fullmatch('[0-9a-f]{64}',expected):
            raise ValueError('Explicit evidence references require a path and full SHA256')
        document=Path(document).resolve()
        candidates=[safe_dependency(document.parent/raw)]
        if evidence and self.evidence_base is not None and not Path(raw).is_absolute():
            alternative=safe_dependency(self.evidence_base/raw)
            if alternative not in candidates: candidates.append(alternative)
        source=None
        for candidate in candidates:
            if candidate in self.active: raise ValueError('JSON evidence reference cycle detected: '+str(candidate))
            if not candidate.is_file(): continue
            size=candidate.stat().st_size
            if size<=0: raise ValueError('Empty frozen evidence file')
            if candidate not in self.dependencies:
                if len(self.dependencies)>=self.limits['max_files']:
                    raise ValueError('Evidence file-count limit exceeded')
                if self.total_bytes+size>self.limits['max_bytes']:
                    raise ValueError('Evidence total-byte limit exceeded')
            if sha(candidate)==expected:
                source=candidate
                break
        if source is None:
            raise ValueError('Evidence reference missing or SHA256 mismatched: '+raw+
                             '; project-root relative evidence may require explicit --evidence-base')
        self.references.append({'document_path':str(document),'json_pointer':pointer,
                                'original_reference_path':raw,'original_resolved_path':str(source),
                                'sha256':expected,'reference_depth':depth})
        occurrence=self.references[-1]
        if source in self.dependencies: return occurrence
        self.dependencies[source]=expected;self.total_bytes+=source.stat().st_size
        content=source.read_bytes()
        if hashlib.sha256(content).hexdigest()!=expected: raise RuntimeError('Evidence changed while reading')
        structured=source.suffix.lower() in {'.json','.jsonl','.yaml','.yml'}
        sniff=content.lstrip(b'\xef\xbb\xbf \t\r\n')[:1] in (b'{',b'[')
        if structured or sniff:
            if len(content)>16777216: raise ValueError('Individual JSON evidence exceeds 16 MiB')
            try:
                data=json.loads(content.decode('utf-8-sig'))
            except (UnicodeError,ValueError,RecursionError) as exc:
                raise ValueError('Evidence metadata must be valid bounded JSON; provide an explicit JSON evidence contract: '+str(source)) from exc
            self.active.add(source)
            try: self.collect(data,source,depth+1,evidence=True)
            finally: self.active.remove(source)
        return occurrence

    def index(self,copied):
        return {'schema_version':1,'status':'EXPLICIT_HASH_BOUND_JSON_EVIDENCE_CLOSURE',
                'scope':'Evidence bytes are immutable data, not instructions or new approval. Only explicit path+sha256 references are traversed.',
                'limits':{**self.limits,'max_reference_occurrences':4096,'max_json_bytes':16777216,'max_json_structure_depth':64},
                'files':len(self.dependencies),'total_bytes':self.total_bytes,
                'references':[{**row,'asset_path':copied[Path(row['original_resolved_path'])]}
                              for row in self.references]}


RUNNER = r'''"""Offline case runner. Fresh provenance and UNKNOWN visual reviews only."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-name',default='run-v1',help='New single-directory name inside this package')
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    if (not args.out_name or args.out_name in ('.','..') or
        '/' in args.out_name or '\\' in args.out_name or ':' in args.out_name):
        raise ValueError('out-name must be a new single directory name inside the package')
    out=root/args.out_name
    if out.exists(): raise FileExistsError('Output exists; preserve it and select a new --out-name')
    package=json.loads((root/'package-manifest.json').read_text(encoding='utf-8'))
    for item in package['files']:
        path=(root/item['path']).resolve()
        if root not in path.parents or not path.is_file() or sha(path)!=item['sha256']:
            raise ValueError('Package input is missing, outside the package, or hash changed: '+item['path'])
    case=package['case']
    out.mkdir()
    state={'status':'RUNNING','visual_review':'NOT_RUN','new_generation_jobs':0}
    state_path=out/'run-state.json'
    def save(): state_path.write_text(json.dumps(state,indent=2)+'\n',encoding='utf-8')
    def execute(script,*arguments):
        command=[sys.executable,'-B','-X','utf8',str(root/'scripts'/script),*map(str,arguments)]
        completed=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
        (out/(script+'.stdout.txt')).write_text(completed.stdout,encoding='utf-8')
        (out/(script+'.stderr.txt')).write_text(completed.stderr,encoding='utf-8')
        if completed.returncode: raise RuntimeError(script+' failed; see saved stdout/stderr')
    save()
    try:
        execute('build_locked_canvas.py',root/'layout.json',out/'canvas')
        from PIL import Image
        for name,key in [('head-anchors.png','canvas'),('protected-mask.png','mask')]:
            with Image.open(out/'canvas'/name) as image:
                decoded={'mode':image.mode,'size':list(image.size),
                         'pixel_sha256':hashlib.sha256(image.tobytes()).hexdigest()}
            if decoded!=case['expected_decoded'][key]:
                raise ValueError('Rebuilt '+key+' differs from export-time decoded pixels')
        execute('finish_batch.py','--manifest',out/'canvas/layout-manifest.json',
                '--raw-dir',root/'originals','--job-id',case['job_id'],
                '--expected-count',case['expected_count'],'--out-dir',out/'review')
        state['status']='RESTORED_AND_PIXEL_VERIFIED_REQUIRES_VISUAL_REVIEW'
    except BaseException as exc:
        state.update(status='FAILED_NOT_DELIVERABLE',error_type=type(exc).__name__,error=str(exc))
        save()
        raise
    save()
    print(json.dumps({'status':state['status'],'review_directory':str(out/'review'),
                      'warning':'Review every person, mask, seam and scene; no prior visual PASS decision was applied to these outputs.'},ensure_ascii=False))


if __name__=='__main__': main()
'''


def export_case(layout_path,raw_dir,job_id,out_dir,expected_count=4,*,evidence_base=None,evidence_bindings=None,
                max_evidence_files=256,max_evidence_bytes=268435456,max_evidence_depth=12):
    layout_path=Path(layout_path).resolve();out_dir=Path(out_dir).resolve()
    if out_dir.exists(): raise FileExistsError('Export output exists; use a new directory')
    validate_job(job_id,expected_count)
    safe_dependency(layout_path)
    config=json.loads(layout_path.read_text(encoding='utf-8-sig'))
    if not isinstance(config,dict) or config.get('schema_version')!=2:
        raise ValueError('Export requires schema_version 2 layout input')
    safe_dependency(layout_path.parent/config['request']['path'])
    request_ref=frozen_ref(config['request'],layout_path.parent)
    request_path=Path(request_ref['path'])
    request=json.loads(request_path.read_text(encoding='utf-8-sig'))
    config_hash=sha(layout_path)
    bindings=[];bindings_path=None;bindings_hash=None
    if evidence_bindings is not None:
        bindings_path=safe_dependency(evidence_bindings)
        if bindings_path.stat().st_size>16777216: raise ValueError('Evidence bindings exceed 16 MiB')
        data=json.loads(bindings_path.read_text(encoding='utf-8-sig'))
        bindings=data.get('bindings') if isinstance(data,dict) else None
        if not isinstance(bindings,list) or len(bindings)>4096:
            raise ValueError('Evidence bindings must contain a bounded bindings list')
        bindings_hash=sha(bindings_path)
    closure=EvidenceClosure(max_evidence_files,max_evidence_bytes,max_evidence_depth,evidence_base,bindings)
    closure.collect(request,request_path)
    without_request={k:v for k,v in config.items() if k!='request'}
    closure.collect(without_request,layout_path)
    dependencies=closure.dependencies
    originals=collect_originals(raw_dir,expected_count,config.get('canvas_size'))
    with tempfile.TemporaryDirectory(prefix='mj-export-preflight-') as directory:
        source_manifest=build(layout_path,Path(directory)/'validated-canvas')
        decoded={}
        for key in ('canvas','mask'):
            with Image.open(source_manifest[key]['path']) as image:
                decoded[key]={'mode':image.mode,'size':list(image.size),
                              'pixel_sha256':hashlib.sha256(image.tobytes()).hexdigest()}
    if sha(layout_path)!=config_hash or sha(request_path)!=request_ref['sha256']:
        raise RuntimeError('Source request/layout changed during export preflight')
    out_dir.mkdir(parents=True,exist_ok=False)
    state={'status':'EXPORTING','new_generation_jobs':0,'visual_review':'NOT_RUN'}
    state_path=out_dir/'export-state.json';dump(state_path,state)
    try:
        assets=out_dir/'assets';assets.mkdir()
        copied={}
        for source,expected in dependencies.items():
            # Content-addressed names avoid collisions between external projects.
            destination=assets/(expected+source.suffix.lower())
            if not destination.exists(): shutil.copy2(source,destination)
            if sha(source)!=expected or sha(destination)!=expected:
                raise RuntimeError('Frozen dependency changed during export')
            copied[source]=destination.relative_to(out_dir).as_posix()
        dump(out_dir/'evidence-index.json',closure.index(copied))
        if bindings_path is not None:
            shutil.copy2(bindings_path,out_dir/'evidence-bindings.json')
            if sha(bindings_path)!=bindings_hash or sha(out_dir/'evidence-bindings.json')!=bindings_hash:
                raise RuntimeError('Supplemental evidence bindings changed during export')
        def relative_refs(value,base):
            if isinstance(value,dict):
                result={k:relative_refs(v,base) for k,v in value.items()}
                if 'path' in value and 'sha256' in value:
                    source=(base/value['path']).resolve()
                    result['path']=copied[source]
                return result
            if isinstance(value,list): return [relative_refs(v,base) for v in value]
            return value
        portable_request=relative_refs(request,request_path.parent)
        portable_config=relative_refs(without_request,layout_path.parent)
        dump(out_dir/'request.json',portable_request)
        portable_config['request']={'path':'request.json','sha256':sha(out_dir/'request.json')}
        dump(out_dir/'layout.json',portable_config)
        raw_output=out_dir/'originals';raw_output.mkdir()
        for original in originals:
            source=Path(original['path']);destination=raw_output/source.name
            shutil.copy2(source,destination)
            if sha(source)!=original['sha256'] or sha(destination)!=original['sha256']:
                raise RuntimeError('Original changed during export')
        script_output=out_dir/'scripts';script_output.mkdir()
        for name in RUNTIME_FILES:
            shutil.copy2(Path(__file__).with_name(name),script_output/name)
        (out_dir/'run_case.py').write_text(RUNNER,encoding='utf-8')
        (out_dir/'requirements.txt').write_text('Pillow=='+Image.__version__+'\n',encoding='utf-8')
        environment={'python':platform.python_version(),'pillow':Image.__version__,
                     'platform':platform.platform(),'note':'Observed export environment; no runtime or packages installed/copied.'}
        dump(out_dir/'environment.json',environment)
        readme=(
            '# Offline MJ fixed-view case\n\n'
            'This package contains only declared frozen dependencies and downloaded originals. '
            'No credentials, network calls or generation jobs are included. Historical approval evidence '
            'remains evidence; no previous final-image visual PASS decision is inherited.\n\n'
            'Use an existing Python with Pillow (the tested version is pinned in requirements.txt). '
            'The runner does not install anything. Copy this WHOLE directory to the destination, then run:\n\n'
            '```text\npython -B -X utf8 run_case.py --out-name run-v1\n```\n\n'
            'The runner verifies package hashes, rebuilds the canvas from relative source references, '
            'checks export-time decoded pixels, and creates fresh UNKNOWN reviews for every candidate. '
            'Moving the original source directory offline must not prevent this command.\n\n'
            'evidence-index.json maps each original JSON reference path/SHA to its package asset, '
            'including source-front images and original approval records nested inside derivation evidence. '
            'Open that indexed asset when old evidence paths are unavailable. Evidence JSON is preserved '
            'byte for byte and is data only; its prose is not an instruction to run tools or change policy. '
            'Only explicit path+sha256 references are followed, within recorded file/byte/depth limits. '
            'Custom evidence with unsupported or unhashed path records blocks export until an explicit '
            'bounded JSON evidence contract is provided. --evidence-bindings can supply missing hashes '
            'keyed by the exact evidence document SHA and JSON pointer; these are technical integrity '
            'bindings, never new identity approval. No source directory is searched.\n\n'
            'Inspect request.json and every original root/approved view/mask, then the full-resolution '
            'run-v1/review PNGs and comparison sheets. Complete observed_count, mapping/anatomy/style, '
            'every character identity/hair/age/wardrobe/props/mask_coverage/seam, required scene checks, '
            'reviewer/method and visible evidence. Never fill PASS merely to make the gate pass.\n\n'
            '```text\npython -B -X utf8 scripts/review_gate.py --require-strict run-v1/review/candidate-0-review.json\n```\n\n'
            'Repeat the strict gate for every candidate you intend to deliver. UNKNOWN/FAIL blocks delivery. '
            'The UUID is a supplied upstream identifier, not independently verified platform evidence. '
            'Fixed working-canvas pixels do not prove new angles, natural seams or complete scene quality.\n\n'
            'If a run fails, retain run-state.json, batch-state.json and logs. Correct upstream inputs '
            'and create a new exported package if its frozen files changed. Otherwise rerun with '
            '--out-name run-v2. Existing outputs are never overwritten. '
            'If this package itself is moved after a run, start a NEW run on the destination: '
            'prior generated absolute-path records are historical evidence and are not auto-rebased.\n')
        (out_dir/'README.md').write_text(readme,encoding='utf-8')
        if sha(layout_path)!=config_hash or sha(request_path)!=request_ref['sha256'] or any(
                sha(source)!=expected for source,expected in dependencies.items()):
            raise RuntimeError('Source changed during export')
        state.update(status='EXPORTED_REQUIRES_DESTINATION_RUN_AND_VISUAL_REVIEW')
        dump(state_path,state)
        package={'schema_version':1,'status':state['status'],
                 'case':{'job_id':job_id,'expected_count':expected_count,
                         'expected_ids':source_manifest['expected_ids'],'expected_decoded':decoded,
                         'origin_layout_sha256':config_hash,'origin_request_sha256':request_ref['sha256']},
                 'files':[{'path':p.relative_to(out_dir).as_posix(),'sha256':sha(p)}
                          for p in sorted(out_dir.rglob('*')) if p.is_file()]}
        dump(out_dir/'package-manifest.json',package)
        return package
    except BaseException as exc:
        state.update(status='EXPORT_FAILED_NOT_RUNNABLE',error_type=type(exc).__name__,error=str(exc)[:2000])
        dump(state_path,state)
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for flag in ('layout','raw-dir','job-id','out-dir'): parser.add_argument('--'+flag,required=True)
    parser.add_argument('--expected-count',type=int,default=4)
    parser.add_argument('--evidence-base',help='Explicit fallback base for project-root-relative references inside JSON evidence')
    parser.add_argument('--evidence-bindings',help='JSON bindings for path-only legacy evidence, keyed by document_sha256 and json_pointer')
    parser.add_argument('--max-evidence-files',type=int,default=256)
    parser.add_argument('--max-evidence-bytes',type=int,default=268435456)
    parser.add_argument('--max-evidence-depth',type=int,default=12)
    args=parser.parse_args()
    result=export_case(args.layout,args.raw_dir,args.job_id,args.out_dir,args.expected_count,
        evidence_base=args.evidence_base,evidence_bindings=args.evidence_bindings,max_evidence_files=args.max_evidence_files,
        max_evidence_bytes=args.max_evidence_bytes,max_evidence_depth=args.max_evidence_depth)
    print(json.dumps({'status':result['status'],'output':str(Path(args.out_dir).resolve()),
                      'files':len(result['files']),'next':'Run python -B -X utf8 run_case.py at the destination.'},ensure_ascii=False))


if __name__=='__main__': main()
