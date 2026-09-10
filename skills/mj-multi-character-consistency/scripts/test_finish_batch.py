"""Batch orchestration tests with synthetic swatches, never visual identity claims."""
import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from PIL import Image
from test_verify_cast_contract import strict_fixture
from finish_batch import finish, collect_originals
from restore_locked_regions import restore
from review_gate import check_record


class FinishBatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name);self.f=strict_fixture(self.path)
        self.raws=self.path/'raws';self.raws.mkdir()
        for i in range(4): Image.new('RGB',(100,70),(12+i,13,14)).save(self.raws/f'candidate-{i}.jpeg')
        self.out=self.path/'batch';self.job='00000000-0000-0000-0000-000000000001'

    def run_batch(self): return finish(self.f['manifest_path'],self.raws,self.job,self.out)

    def test_all_four_processed_but_not_visually_passed(self):
        result=self.run_batch();self.assertEqual(result['processed'],4)
        self.assertEqual(result['status'],'RESTORED_AND_PIXEL_VERIFIED_REQUIRES_VISUAL_REVIEW')
        record=json.loads((self.out/'candidate-0-review.json').read_text(encoding='utf-8'))
        self.assertTrue(check_record(record,self.out))
        self.assertEqual(record['characters'][3]['identity'],'UNKNOWN')
        self.assertTrue((self.out/'root-comparison.jpg').is_file())

    def test_missing_original_blocks_before_output(self):
        (self.raws/'candidate-3.jpeg').unlink()
        with self.assertRaisesRegex(ValueError,'every expected original'): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_wrong_grid_blocks_before_output(self):
        Image.new('RGB',(50,35),'blue').save(self.raws/'candidate-1.jpeg')
        with self.assertRaisesRegex(ValueError,'same-grid'): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_no_overwrite(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError): self.run_batch()

    def test_optimistic_job_rejected(self):
        self.job='optimistic-123'
        with self.assertRaisesRegex(ValueError,'Real MJ UUID'): self.run_batch()

    def test_original_jpg_png_webp_bytes_and_names_are_preserved(self):
        extensions=['.jpg','.png','.webp','.JPEG']
        for i,extension in enumerate(extensions):
            (self.raws/f'candidate-{i}.jpeg').unlink()
            Image.new('RGB',(100,70),(i+10,20,30)).save(self.raws/f'candidate-{i}{extension}')
        before={p.name:p.read_bytes() for p in self.raws.iterdir()}
        result=self.run_batch()
        self.assertEqual(result['processed'],4)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.raws.iterdir()})
        self.assertEqual([Path(c['raw']['path']).suffix for c in result['candidates']],extensions)

    def test_duplicate_index_blocks_before_output(self):
        Image.new('RGB',(100,70),'red').save(self.raws/'candidate-1.png')
        with self.assertRaisesRegex(ValueError,'Duplicate'): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_extra_index_blocks_before_output(self):
        Image.new('RGB',(100,70),'red').save(self.raws/'candidate-4.png')
        with self.assertRaisesRegex(ValueError,'extra indices'): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_expected_count_cannot_hide_existing_originals(self):
        with self.assertRaisesRegex(ValueError,'extra indices'):
            finish(self.f['manifest_path'],self.raws,self.job,self.out,expected_count=1)
        self.assertFalse(self.out.exists())

    def test_actual_single_original_is_supported(self):
        for i in (1,2,3): (self.raws/f'candidate-{i}.jpeg').unlink()
        result=finish(self.f['manifest_path'],self.raws,self.job,self.out,expected_count=1)
        self.assertEqual(result['processed'],1)

    def test_unsupported_numbered_original_is_not_silently_ignored(self):
        Image.new('RGB',(100,70),'red').save(self.raws/'candidate-4.bmp')
        with self.assertRaisesRegex(ValueError,'Unsupported'): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_disguised_file_is_blocked_before_output(self):
        Image.new('RGB',(100,70),'red').save(self.raws/'candidate-3.jpeg',format='PNG')
        with self.assertRaisesRegex(ValueError,'format does not match'): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_last_transparent_candidate_is_preflighted_before_writes(self):
        (self.raws/'candidate-3.jpeg').unlink()
        Image.new('RGBA',(100,70),(1,2,3,0)).save(self.raws/'candidate-3.png')
        with self.assertRaisesRegex(ValueError,'fully opaque'): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_last_corrupt_candidate_is_preflighted_before_writes(self):
        (self.raws/'candidate-3.jpeg').write_bytes(b'corrupt fixture')
        with self.assertRaises(OSError): self.run_batch()
        self.assertFalse(self.out.exists())

    def test_animated_original_is_rejected(self):
        (self.raws/'candidate-3.jpeg').unlink()
        first=Image.new('RGB',(100,70),'red'); second=Image.new('RGB',(100,70),'blue')
        first.save(self.raws/'candidate-3.webp',save_all=True,append_images=[second],duration=100,loop=0)
        with self.assertRaisesRegex(ValueError,'Animated'): self.run_batch()

    def test_runtime_failure_has_durable_state_and_new_version_recovers(self):
        def fail_third(*args,**kwargs):
            if Path(args[1]).name=='candidate-2.jpeg': raise OSError('Injected local storage failure')
            return restore(*args,**kwargs)
        with patch('finish_batch.restore',side_effect=fail_third):
            with self.assertRaisesRegex(OSError,'Injected'): self.run_batch()
        state=json.loads((self.out/'batch-state.json').read_text(encoding='utf-8'))
        self.assertEqual(state['status'],'FAILED_NOT_DELIVERABLE')
        self.assertEqual(state['completed_candidate_indices'],[0,1])
        self.assertEqual(state['active_candidate_index'],2)
        self.assertFalse((self.out/'batch.json').exists())
        with self.assertRaises(FileExistsError): self.run_batch()
        result=finish(self.f['manifest_path'],self.raws,self.job,self.path/'recovered-v2')
        self.assertEqual(result['processed'],4)
        self.assertEqual(state,json.loads((self.out/'batch-state.json').read_text(encoding='utf-8')))


if __name__=='__main__': unittest.main()
