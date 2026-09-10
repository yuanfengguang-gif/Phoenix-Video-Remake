"""Portable single-POST image editor. Dry-run by default; no automatic retries."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4
from PIL import Image
import nano_transport as transport

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def now(): return datetime.now(timezone.utc).isoformat()
def local(folder, path):
    p = (folder / path).resolve()
    if not p.is_relative_to(folder.resolve()): raise ValueError('Portable case references must remain inside case directory')
    return p

def prepare(folder):
    cfg = read(folder / 'job.json')
    fmt = cfg['response_format']
    if set(fmt) != {'type', 'aspect_ratio', 'image_size'} or fmt['type'] != 'image' or fmt['image_size'] != '2K' or fmt['aspect_ratio'] not in ('16:9', '1:1'):
        raise ValueError('Unsupported output contract')
    auth = cfg['authorization']
    if auth.get('max_new_posts') != 1 or auth.get('max_gets') not in (0, 1, 2) or auth.get('automatic_retries') != 0:
        raise ValueError('A case permits one new POST and at most two GETs')
    if not isinstance(auth.get('user_instruction'), str) or not auth['user_instruction'].strip(): raise ValueError('Missing authorization provenance')
    deadline = datetime.fromisoformat(auth['deadline_at'].replace('Z', '+00:00'))
    if deadline.tzinfo is None: raise ValueError('Deadline must include timezone')
    if not 1 <= len(cfg['images']) <= 5: raise ValueError('Expected one scene plus up to four references')
    prompt_path = local(folder, cfg['prompt_path'])
    parts = [{'type': 'text', 'text': prompt_path.read_text(encoding='utf-8')}]
    if not cfg.get('authorities'): raise ValueError('Identity authority records required; presence does not imply approval')
    for item in cfg['images'] + cfg['authorities']:
        p = local(folder, item['path'])
        if sha(p) != item['sha256']: raise ValueError('Source hash mismatch: ' + p.name)
    for item in cfg['images']:
        p = local(folder, item['path'])
        with Image.open(p) as image: image.verify()
        mime = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}.get(p.suffix.lower())
        if not mime: raise ValueError('PNG or JPEG inputs required')
        parts.append({'type': 'image', 'mime_type': mime, 'data': base64.b64encode(p.read_bytes()).decode('ascii')})
    body = json.dumps({'model': transport.MODEL, 'input': parts, 'store': True, 'response_format': fmt}, ensure_ascii=False, separators=(',', ':')).encode()
    if len(body) > 20_000_000: raise ValueError('Payload size bound exceeded')
    record = {'job_sha256': sha(folder / 'job.json'), 'prompt_sha256': sha(prompt_path), 'runner_sha256': sha(__file__), 'transport_sha256': sha(transport.__file__), 'payload_sha256': hashlib.sha256(body).hexdigest(), 'payload_bytes': len(body)}
    return cfg, body, record

def archive(folder, obj):
    if (folder / 'result.json').exists(): return 0
    if obj.get('model') not in (None, transport.MODEL): raise ValueError('Returned model mismatch')
    status = obj.get('status')
    if status in ('pending', 'queued', 'in_progress'): return 0
    outputs = []
    for step in obj.get('steps', []):
        if step.get('type') != 'model_output': continue
        for part in step.get('content', []):
            if part.get('type') != 'image': continue
            if not part.get('data'): continue
            raw = base64.b64decode(part['data'], validate=True)
            with Image.open(io.BytesIO(raw)) as im:
                fmt, size = im.format, list(im.size); im.verify()
            suffix = {'PNG': '.png', 'JPEG': '.jpeg', 'WEBP': '.webp'}.get(fmt)
            if not suffix: raise ValueError('Unsupported returned image format')
            p = folder / ('candidate-' + str(len(outputs)) + suffix)
            with p.open('xb') as f: f.write(raw)
            outputs.append({'path': p.name, 'sha256': sha(p), 'size': size})
    transport.save(folder / 'result.json', {'at': now(), 'provider_status': status, 'interaction_id': obj.get('id'), 'outputs': outputs, 'usage': obj.get('usage'), 'billing': 'USAGE_IS_NOT_AN_INVOICE', 'visual_review': 'NOT_RUN', 'status': 'COMPLETED_PENDING_VISUAL_REVIEW' if status == 'completed' and len(outputs) == 1 else 'NOT_DELIVERABLE'})
    return 0 if status == 'completed' and len(outputs) == 1 else 4

def run(folder, method):
    cfg, body, record = prepare(folder)
    if (folder / 'preflight.json').exists():
        if read(folder / 'preflight.json') != record: raise ValueError('Frozen preflight changed')
    else: transport.save(folder / 'preflight.json', record)
    if method is None:
        print(json.dumps({'status': 'LOCAL_PREFLIGHT_ONLY', **record})); return 0
    if (folder / 'result.json').exists(): print('ALREADY_ARCHIVED'); return 0
    if method == 'POST':
        if (folder / 'submission-claim.json').exists(): raise ValueError('Duplicate POST blocked; recover actual ID only')
        if datetime.now(timezone.utc) >= datetime.fromisoformat(cfg['authorization']['deadline_at'].replace('Z', '+00:00')): raise ValueError('Generation authorization deadline reached')
    else:
        if not (folder / 'submission-claim.json').exists(): raise ValueError('GET requires this case submission evidence')
        actual = read(folder / 'interaction-id.json')['id']
        if not re.fullmatch('[A-Za-z0-9_-]+', actual): raise ValueError('Invalid captured ID')
        if len(list(folder.glob('get-claim-*.json'))) >= cfg['authorization']['max_gets']: raise ValueError('GET ceiling reached')
    key = os.environ.get('GEMINI_API_KEY', '')
    if not key or os.environ.get('GEMINI_API_BASE_URL', '').rstrip('/') != 'https://' + transport.HOST + '/v1beta' or os.environ.get('GEMINI_IMAGE_MODEL') != transport.MODEL:
        raise ValueError('Load named variables from central global.env in the calling process')
    conn = None
    dispatched = False
    def identity(obj):
        value = obj.get('id')
        if not isinstance(value, str) or not re.fullmatch('[A-Za-z0-9_-]+', value): return
        p = folder / 'interaction-id.json'
        if p.exists():
            if read(p)['id'] != value: raise ValueError('Response ID mismatch')
        else: transport.save(p, {'id': value, 'provenance': 'actual top-level provider response field', 'at': now()})
    try:
        conn = transport.ready(key)
        if method == 'POST':
            if datetime.now(timezone.utc) >= datetime.fromisoformat(cfg['authorization']['deadline_at'].replace('Z', '+00:00')): raise ValueError('Generation deadline reached after preconnect')
            transport.save(folder / 'submission-claim.json', {'at': now(), **record})
            path = '/v1beta/interactions'
        else:
            transport.save(folder / ('get-claim-' + str(len(list(folder.glob('get-claim-*.json'))) + 1) + '.json'), {'id': actual, 'at': now()})
            path = '/v1beta/interactions/' + actual
        dispatched = True
        conn.sock.settimeout(120 if method == 'POST' else 45)
        conn.request(method, path, body=body if method == 'POST' else None, headers={'x-goog-api-key': key, 'Content-Type': 'application/json', 'Api-Revision': transport.REVISION})
        response = conn.getresponse()
        obj = transport.capture(response, folder / ('response-' + uuid4().hex), key, identity)
        if obj and 200 <= response.status < 300: return archive(folder, obj)
        return 3
    except Exception as exc:
        transport.save(folder / ('failure-' + uuid4().hex + '.json'), {'at': now(), 'method': method, 'status': 'OUTCOME_UNKNOWN_NO_REPOST' if dispatched else 'NO_GENERATION_POST_DISPATCHED', 'actual_id_captured': (folder / 'interaction-id.json').exists(), 'error_type': type(exc).__name__})
        return 3
    finally:
        if conn: conn.close()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('case', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--submit-once', action='store_true')
    mode.add_argument('--poll-once', action='store_true')
    args = parser.parse_args()
    return run(args.case.resolve(), 'POST' if args.submit_once else 'GET' if args.poll_once else None)

if __name__ == '__main__':
    try: sys.exit(main())
    except Exception as exc:
        print('STOPPED: ' + type(exc).__name__ + '; inspect local contract, no retry performed', file=sys.stderr)
        sys.exit(2)
