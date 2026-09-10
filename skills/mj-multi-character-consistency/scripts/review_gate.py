"""Check review-record integrity only; NOT a face recognizer or an identity guarantee."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from build_locked_canvas import frozen_ref
from verify_cast_contract import verify_cast

ITEMS = ('identity', 'hair', 'age', 'wardrobe', 'props')


def check_record(data, directory):
    errors = []
    if not isinstance(data, dict):
        return ['record must be a JSON object']
    strict=data.get('schema_version') == 2
    if data.get('schema_version',1) not in (1,2):
        errors.append('unsupported review schema_version')
    if strict and data.get('output_kind')!='deterministic_composite':
        errors.append('strict fixed-core delivery requires deterministic_composite output_kind')
    elif data.get('output_kind') not in (None,'raw_mj','deterministic_composite'):
        errors.append('unknown output_kind')
    if data.get('job_status') != 'COMPLETED':
        errors.append('job is not completed')
    if not re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', str(data.get('job_id', ''))):
        errors.append('real platform job UUID required')
    for field in ('scope', 'reviewer', 'review_method'):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append(f'{field} missing')
    ids = data.get('expected_ids')
    if not isinstance(ids, list) or not ids or any(not isinstance(x, str) or not x.strip() for x in ids):
        errors.append('expected_ids must be nonempty strings')
        ids = []
    elif len(ids) != len(set(ids)):
        errors.append('duplicate expected IDs')
    if type(data.get('observed_count')) is not int or data['observed_count'] != len(ids):
        errors.append('person count mismatch or missing')
    for field in ('mapping_status', 'anatomy_status', 'style_status'):
        if data.get(field) != 'PASS':
            errors.append(f'{field} is not PASS')
    if 'additional_requirements' in data:
        extra = data['additional_requirements']
        if not isinstance(extra, dict) or not extra:
            errors.append('additional_requirements must be a nonempty object')
        else:
            for name, status in extra.items():
                if not isinstance(name, str) or not name.strip() or status != 'PASS':
                    errors.append(f'additional requirement {name!r} is not PASS')

    def verify_file(obj, label):
        if not isinstance(obj, dict) or not isinstance(obj.get('path'), str):
            errors.append(f'{label} file missing')
            return
        path = directory / obj['path']
        try:
            raw = path.read_bytes()
            actual = hashlib.sha256(raw).hexdigest()
            if not raw or actual != str(obj.get('sha256', '')).lower():
                errors.append(f'{label} SHA256 mismatch or empty file')
        except (OSError, ValueError) as exc:
            errors.append(f'{label} unreadable: {type(exc).__name__}')

    verify_file(data.get('output'), 'output')
    if strict:
        try:
            layout_ref=frozen_ref(data.get('layout_manifest'),directory)
            request_ref=frozen_ref(data.get('request'),directory)
            original=frozen_ref(data.get('original_output'),directory)
            final=frozen_ref(data.get('output'),directory)
            if data.get('source_job_id')!=data.get('job_id'):
                errors.append('composite source job mismatch')
            contract_path=data.get('pixel_contract_path')
            if not isinstance(contract_path,str) or not contract_path.strip():
                raise ValueError('Strict cast pixel contract path missing')
            saved=json.loads((directory/contract_path).read_text(encoding='utf-8-sig'))
            actual=verify_cast(layout_ref['path'],original['path'],final['path'],request_ref)
            if saved!=actual:
                errors.append('strict pixel contract differs from freshly recomputed provenance or pixels')
            if actual['layout_manifest']!=layout_ref or actual['expected_ids']!=ids:
                errors.append('strict requested IDs or layout manifest mismatch')
            strict_refs=data.get('reference_files',{})
            for person in actual['per_person']:
                if not isinstance(strict_refs,dict) or frozen_ref(strict_refs.get(person['id']),directory)!=person['root']:
                    errors.append('strict root binding mismatch: '+person['id'])
            request=json.loads(Path(request_ref['path']).read_text(encoding='utf-8-sig'))
            required=request.get('required_scene_checks',[])
            if (not isinstance(required,list) or any(not isinstance(x,str) or not x.strip() for x in required)
                or len(required)!=len(set(required))):
                errors.append('invalid request required_scene_checks')
            else:
                extra=data.get('additional_requirements',{})
                if not isinstance(extra,dict) or any(extra.get(name)!='PASS' for name in required):
                    errors.append('request scene requirements are missing or not PASS')
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
            errors.append('strict cast verification failed: '+str(exc))
    elif data.get('output_kind') == 'deterministic_composite':
        verify_file(data.get('original_output'), 'original MJ output')
        if data.get('source_job_id') != data.get('job_id'):
            errors.append('composite source job mismatch')
        contract_path = data.get('pixel_contract_path')
        try:
            if not isinstance(contract_path, str) or not contract_path.strip():
                raise ValueError('pixel contract path missing')
            contract = json.loads((directory / contract_path).read_text(encoding='utf-8-sig'))
            if not isinstance(contract, dict) or contract.get('status') != 'PIXEL_CONTRACT_PASS':
                raise ValueError('pixel contract not passed')
            verify_file(contract.get('output'), 'pixel-contract output')
            output = data.get('output', {})
            if not isinstance(output, dict) or contract['output'].get('sha256') != output.get('sha256'):
                errors.append('pixel contract is for a different output')
            for section in ('core_check', 'outside_check'):
                check = contract.get(section, {})
                if not isinstance(check, dict) or check.get('all_identical') is not True:
                    errors.append(f'{section} is not exact')
            core = contract.get('core_check', {})
            if not isinstance(core, dict) or type(core.get('pixels')) is not int or core['pixels'] <= 0:
                errors.append('pixel contract core is empty or missing')
        except (OSError, ValueError, KeyError, TypeError):
            errors.append('composite pixel contract unreadable or invalid')
    refs = data.get('reference_files', {})
    if not isinstance(refs, dict):
        refs = {}
    if set(refs) != set(ids):
        errors.append('reference IDs do not match expected IDs')
    for cid in ids:
        verify_file(refs.get(cid), f'reference {cid}')
    evidence = data.get('evidence_path')
    if not isinstance(evidence, str) or not evidence.strip():
        errors.append('evidence path missing')
    else:
        try:
            if not (directory / evidence).is_file() or (directory / evidence).stat().st_size == 0:
                errors.append('evidence file missing or empty')
        except (OSError, ValueError):
            errors.append('evidence file unreadable')
    chars = data.get('characters', [])
    if not isinstance(chars, list):
        chars = []
    actual_ids = [c.get('id') if isinstance(c, dict) else None for c in chars]
    if len(actual_ids) != len(ids) or sorted(str(x) for x in actual_ids) != sorted(ids):
        errors.append('review must cover every expected ID exactly once')
    for char in chars:
        if not isinstance(char, dict):
            errors.append('invalid character review')
            continue
        for field in ITEMS:
            if char.get(field) != 'PASS':
                errors.append(f'{char.get("id", "?")}.{field} is not PASS')
        if strict:
            for field in ('mask_coverage','seam'):
                if char.get(field)!='PASS':
                    errors.append(f'{char.get("id", "?")}.{field} is not PASS')
        if not isinstance(char.get('notes'), str) or not char['notes'].strip():
            errors.append(f'{char.get("id", "?")} visible evidence notes missing')
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('record', type=Path)
    parser.add_argument('--require-strict', action='store_true',
                        help='Block legacy records even if their old schema is complete')
    args = parser.parse_args()
    data=None
    try:
        data = json.loads(args.record.read_text(encoding='utf-8-sig'))
        errors = check_record(data, args.record.resolve().parent)
    except (OSError, ValueError) as exc:
        errors = [f'cannot read record: {type(exc).__name__}']
    strict=isinstance(data,dict) and data.get('schema_version')==2
    if args.require_strict and not strict:
        errors.append('strict delivery requires schema_version 2; legacy records are research only')
    result = {'status': 'REVIEW_RECORD_BLOCKED' if errors else
              ('STRICT_REVIEW_RECORD_PASS' if strict else 'LEGACY_REVIEW_RECORD_PASS'),
              'warning': 'Record validation only; does not verify visual judgments or guarantee identity.',
              'errors': errors}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 2 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
