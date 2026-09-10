"""Synthetic contract tests. No claim about generated people or image quality."""
import copy
import hashlib
import json
import tempfile
import unittest
import subprocess
import sys
from pathlib import Path
from review_gate import check_record
from test_verify_cast_contract import strict_fixture,save_json,file_ref


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        raw = b'synthetic test fixture, not an image'
        (self.directory / 'fixture.bin').write_bytes(raw)
        file = {'path': 'fixture.bin', 'sha256': hashlib.sha256(raw).hexdigest()}
        self.record = {
            'job_id': '00000000-0000-0000-0000-000000000000', 'job_status': 'COMPLETED',
            'scope': 'synthetic schema test only', 'reviewer': 'unit-test', 'review_method': 'synthetic',
            'output': file, 'reference_files': {cid: copy.deepcopy(file) for cid in ('C01', 'C02')},
            'evidence_path': 'fixture.bin', 'expected_ids': ['C01', 'C02'], 'observed_count': 2,
            'mapping_status': 'PASS', 'anatomy_status': 'PASS', 'style_status': 'PASS',
            'characters': [{ 'id': cid, 'identity': 'PASS', 'hair': 'PASS', 'age': 'PASS',
                'wardrobe': 'PASS', 'props': 'PASS', 'notes': 'synthetic review; no visual conclusion'} for cid in ('C01', 'C02')]
        }

    def test_complete_record_contract(self):
        self.assertEqual(check_record(self.record, self.directory), [])

    def test_every_person_every_field_is_required(self):
        for idx in range(2):
            for field in ('identity', 'hair', 'age', 'wardrobe', 'props'):
                for status in ('FAIL', 'UNKNOWN', None):
                    record = copy.deepcopy(self.record)
                    record['characters'][idx][field] = status
                    self.assertTrue(check_record(record, self.directory))

    def test_missing_or_duplicate_character(self):
        for chars in ([self.record['characters'][0]], [self.record['characters'][0]] * 2):
            record = copy.deepcopy(self.record)
            record['characters'] = chars
            self.assertTrue(check_record(record, self.directory))

    def test_unfinished_job_and_optimistic_id(self):
        for field, value in [('job_status', 'SUBMITTED'), ('job_id', 'optimistic-123')]:
            record = copy.deepcopy(self.record)
            record[field] = value
            self.assertTrue(check_record(record, self.directory))

    def test_output_or_root_changed(self):
        (self.directory / 'fixture.bin').write_bytes(b'changed')
        self.assertTrue(check_record(self.record, self.directory))

    def test_empty_record_is_blocked(self):
        self.assertTrue(check_record({}, self.directory))
        self.assertTrue(check_record([], self.directory))

    def test_evidence_is_required(self):
        self.record['evidence_path'] = 'missing.jpg'
        self.assertTrue(check_record(self.record, self.directory))

    def test_count_or_mapping_failure(self):
        for field, value in [('observed_count', 3), ('mapping_status', 'FAIL'), ('style_status', 'UNKNOWN')]:
            record = copy.deepcopy(self.record)
            record[field] = value
            self.assertTrue(check_record(record, self.directory))

    def test_additional_scene_requirements_block_unknown_and_fail(self):
        for value in ({'background':'UNKNOWN'}, {'background':'FAIL'}, {}, [], None):
            self.record['additional_requirements'] = value
            self.assertTrue(check_record(self.record, self.directory))
        self.record['additional_requirements'] = {'background':'PASS'}
        self.assertEqual(check_record(self.record, self.directory), [])

    def test_composite_requires_original_and_pixel_contract(self):
        self.record['output_kind'] = 'deterministic_composite'
        self.assertTrue(check_record(self.record, self.directory))
        self.record['source_job_id'] = self.record['job_id']
        self.record['original_output'] = self.record['output']
        self.record['pixel_contract_path'] = 'contract.json'
        contract = {'status':'PIXEL_CONTRACT_PASS','output':self.record['output'],
                    'core_check':{'all_identical':True,'pixels':1},
                    'outside_check':{'all_identical':True}}
        path = self.directory / 'contract.json'
        path.write_text(json.dumps(contract),encoding='utf-8')
        self.assertEqual(check_record(self.record, self.directory), [])
        contract['core_check']['pixels'] = 0
        path.write_text(json.dumps(contract),encoding='utf-8')
        self.assertTrue(check_record(self.record, self.directory))

    def test_composite_mismatched_output_blocked(self):
        self.record.update(output_kind='deterministic_composite',source_job_id=self.record['job_id'],
                           original_output=self.record['output'],pixel_contract_path='contract.json')
        contract={'status':'PIXEL_CONTRACT_PASS','output':{'path':'fixture.bin','sha256':'0'*64},
                  'core_check':{'all_identical':True,'pixels':1},'outside_check':{'all_identical':True}}
        (self.directory/'contract.json').write_text(json.dumps(contract),encoding='utf-8')
        self.assertTrue(check_record(self.record,self.directory))

    def test_legacy_cli_is_labelled_and_require_strict_blocks(self):
        path=self.directory/'review.json';save_json(path,self.record)
        command=[sys.executable,'-B','-X','utf8',str(Path(__file__).with_name('review_gate.py')),str(path)]
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'],'LEGACY_REVIEW_RECORD_PASS')
        result=subprocess.run(command+['--require-strict'],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,2,result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'],'REVIEW_RECORD_BLOCKED')


class StrictGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.directory=Path(self.tmp.name);self.fixture=strict_fixture(self.directory)
        self.record=self.fixture['record']

    def check(self):
        return check_record(self.record,self.directory)

    def test_strict_complete_record(self):
        self.assertEqual(self.check(),[])

    def test_strict_cli_result(self):
        path=self.directory/'strict-review.json';save_json(path,self.record)
        command=[sys.executable,'-B','-X','utf8',str(Path(__file__).with_name('review_gate.py')),
                 '--require-strict',str(path)]
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'],'STRICT_REVIEW_RECORD_PASS')

    def test_original_candidate_mismatch_is_blocked(self):
        from PIL import Image
        other=self.directory/'other.png';Image.new('RGB',(100,70),'yellow').save(other)
        self.record['original_output']=file_ref(other)
        self.assertTrue(self.check())

    def test_wrong_reference_root_is_blocked(self):
        self.record['reference_files']['C01']=self.record['reference_files']['C02']
        self.assertTrue(self.check())

    def test_invalid_or_missing_output_kind_is_blocked(self):
        for kind in ('deterministic-composite',None,'raw_mj'):
            self.record['output_kind']=kind
            self.assertTrue(self.check())

    def test_report_cannot_lie_about_identical_count(self):
        report=copy.deepcopy(self.fixture['contract']);report['core_check']['identical_rgb_pixels']=0
        save_json(self.fixture['contract_path'],report)
        self.assertTrue(self.check())

    def test_legacy_report_cannot_enter_strict_delivery(self):
        self.record['pixel_contract_path']=str(self.directory/'legacy-pixel.json')
        self.assertTrue(self.check())

    def test_missing_manifest_or_request_is_blocked(self):
        for key in ('request','layout_manifest'):
            original=self.record.pop(key)
            self.assertTrue(self.check())
            self.record[key]=original

    def test_fourth_person_cannot_be_removed_from_review(self):
        self.record['expected_ids']=self.record['expected_ids'][:3]
        self.record['characters']=self.record['characters'][:3]
        self.record['reference_files'].pop('C04');self.record['observed_count']=3
        self.assertTrue(self.check())

    def test_per_person_visual_mask_and_seam_required(self):
        for char in self.record['characters']:
            for field in ('mask_coverage','seam'):
                char[field]='UNKNOWN';self.assertTrue(self.check());char[field]='PASS'

    def test_frozen_additional_scene_requirement_cannot_be_omitted(self):
        self.record.pop('additional_requirements')
        self.assertTrue(self.check())

    def test_unreadable_canvas_input_is_blocked(self):
        Path(self.fixture['manifest']['canvas']['path']).unlink()
        self.assertTrue(self.check())


if __name__ == '__main__':
    unittest.main()
