"""Portable source-bound exports with synthetic fixtures, never human approvals."""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from build_locked_canvas import build,sha
from export_case import export_case, EvidenceClosure


def dump(path,value): path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
def ref(path): return {'path':str(path.resolve()),'sha256':sha(path)}


def fixture(directory,count=2):
    directory.mkdir()
    ids=[f'EXTERNAL-{i+1}' for i in range(count)]
    size=[160,110] if count>3 else [160,60]
    request={'schema_version':2,'expected_ids':ids,'scene_description':'SYNTHETIC TEST ONLY',
             'required_scene_checks':['synthetic_scene'],'characters':[]}
    layout={'schema_version':2,'canvas_size':size,'characters':[]}
    for i,cid in enumerate(ids):
        external=directory/('project-A' if i%2==0 else 'project-B')/cid;external.mkdir(parents=True)
        root=external/'root.png';Image.new('RGB',(40,40),(25*i,80,120)).save(root)
        view=external/'view.png'
        with Image.open(root) as image: image.crop((4,4,36,36)).save(view)
        matte=external/'matte.png';Image.new('L',(24,24),255).save(matte)
        approval=external/'approval.json'
        dump(approval,{'synthetic_test_only':True,'root_sha256':sha(root),'view_sha256':sha(view),
                      'historical_path_is_opaque_evidence':str(view)})
        request['characters'].append({'id':cid,'root':ref(root),'view':{
            **ref(view),'view_id':'F','approval_evidence':ref(approval)}})
        layout['characters'].append({'id':cid,'source':ref(view),'matte':ref(matte),
            'crop':[4,4,28,28],'output_size':[24,24],'position':[5+(i%3)*50,5+(i//3)*50],
            'view_id':'F','approval_evidence':'SYNTHETIC TEST ONLY','protected_boxes_crop':[[0,0,24,24]]})
    # An explicitly frozen additional style reference must travel with the case.
    style=directory/'style.png';Image.new('RGB',(10,10),'purple').save(style)
    request['style_reference']=ref(style)
    request_path=directory/'request.json';dump(request_path,request)
    layout['request']=ref(request_path);layout_path=directory/'layout.json';dump(layout_path,layout)
    raws=directory/'originals';raws.mkdir()
    for i,ext in enumerate(('.jpeg','.png','.webp','.jpg')):
        Image.new('RGB',tuple(size),(10+i,20,30)).save(raws/f'candidate-{i}{ext}')
    return layout_path,raws


class ExportCaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name);self.source=self.path/'origin'
        self.layout,self.raws=fixture(self.source)
        self.out=self.path/'bundle';self.job='00000000-0000-0000-0000-000000000001'

    def export(self): return export_case(self.layout,self.raws,self.job,self.out)

    def run_bundle(self,path,name='run-v1'):
        return subprocess.run([sys.executable,'-B','-X','utf8',str(path/'run_case.py'),'--out-name',name],
                              capture_output=True,text=True,encoding='utf-8')

    def test_two_person_export_survives_move_with_origin_offline(self):
        before={p:p.read_bytes() for p in self.source.rglob('*') if p.is_file()}
        (self.source/'unreferenced-credentials.env').write_text('FAKE SENTINEL NOT A KEY',encoding='utf-8')
        (self.source/'old-review-PASS.json').write_text('{"status":"PASS"}',encoding='utf-8')
        package=self.export()
        self.assertEqual(package['case']['expected_ids'],['EXTERNAL-1','EXTERNAL-2'])
        self.assertTrue(all(p.read_bytes()==content for p,content in before.items()))
        names=[row['path'] for row in package['files']]
        self.assertNotIn('unreferenced-credentials.env',names)
        self.assertFalse(any('old-review' in name for name in names))
        portable=json.loads((self.out/'request.json').read_text(encoding='utf-8'))
        for row in portable['characters']:
            self.assertFalse(Path(row['root']['path']).is_absolute())
            self.assertFalse(Path(row['view']['approval_evidence']['path']).is_absolute())
            source_approval=Path(json.loads((self.layout.parent/'request.json').read_text(encoding='utf-8'))
                                 ['characters'][portable['characters'].index(row)]['view']['approval_evidence']['path'])
            self.assertEqual(source_approval.read_bytes(),(self.out/row['view']['approval_evidence']['path']).read_bytes())
        moved=self.path/'different-machine-path';self.out.rename(moved)
        offline=self.path/'origin-offline';self.source.rename(offline)
        result=self.run_bundle(moved)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertFalse(self.source.exists())
        review=json.loads((moved/'run-v1/review/candidate-0-review.json').read_text(encoding='utf-8'))
        self.assertEqual(review['characters'][0]['identity'],'UNKNOWN')
        self.assertEqual(review['additional_requirements'],{'synthetic_scene':'UNKNOWN'})
        strict=subprocess.run([sys.executable,'-B','-X','utf8',str(moved/'scripts/review_gate.py'),
                               '--require-strict',str(moved/'run-v1/review/candidate-0-review.json')],
                              capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(strict.returncode,2)
        self.assertNotIn('strict cast verification failed',strict.stdout)

    def test_six_person_destination_rebuilds_every_core(self):
        source=self.path/'six-source';layout,raws=fixture(source,6)
        export_case(layout,raws,self.job,self.out)
        moved=self.path/'six-on-destination';shutil.copytree(self.out,moved)
        source.rename(self.path/'six-source-offline')
        self.out.rename(self.path/'bundle-offline')
        result=self.run_bundle(moved)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        for index in range(4):
            contract=json.loads((moved/f'run-v1/review/candidate-{index}-cast-contract.json').read_text(encoding='utf-8'))
            self.assertEqual(len(contract['per_person']),6)
            self.assertTrue(all(person['core_check']['all_identical'] for person in contract['per_person']))

    def test_unchanged_source_dependency_hashes_and_origin_hashes(self):
        original_layout_hash=sha(self.layout)
        original_request_hash=sha(self.source/'request.json')
        package=self.export()
        self.assertEqual(package['case']['origin_layout_sha256'],original_layout_hash)
        self.assertEqual(package['case']['origin_request_sha256'],original_request_hash)
        req=json.loads((self.out/'request.json').read_text(encoding='utf-8'))
        cfg=json.loads((self.out/'layout.json').read_text(encoding='utf-8'))
        self.assertEqual(cfg['request']['sha256'],sha(self.out/'request.json'))
        self.assertTrue((self.out/req['style_reference']['path']).is_file())
        self.assertEqual(sha(self.layout),original_layout_hash)

    def test_duplicate_candidate_prevents_export_creation(self):
        Image.new('RGB',(160,60),'red').save(self.raws/'candidate-0.png')
        with self.assertRaisesRegex(ValueError,'Duplicate'): self.export()
        self.assertFalse(self.out.exists())

    def test_wrong_bound_source_prevents_export_creation(self):
        config=json.loads(self.layout.read_text(encoding='utf-8'))
        config['characters'][0]['source']=config['characters'][1]['source']
        dump(self.layout,config)
        with self.assertRaisesRegex(ValueError,'source/view'): self.export()
        self.assertFalse(self.out.exists())

    def test_no_existing_export_overwrite(self):
        self.out.mkdir();sentinel=self.out/'keep.txt';sentinel.write_text('KEEP',encoding='utf-8')
        with self.assertRaises(FileExistsError): self.export()
        self.assertEqual(sentinel.read_text(encoding='utf-8'),'KEEP')

    def test_hash_changed_package_fails_before_run_creation(self):
        self.export()
        (self.out/'originals/candidate-0.jpeg').write_bytes(b'changed fixture')
        result=self.run_bundle(self.out)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse((self.out/'run-v1').exists())

    def test_new_version_recovery_preserves_previous_run(self):
        self.export()
        first=self.run_bundle(self.out);self.assertEqual(first.returncode,0,first.stderr)
        before=sha(self.out/'run-v1/review/candidate-0-restored.png')
        again=self.run_bundle(self.out);self.assertNotEqual(again.returncode,0)
        second=self.run_bundle(self.out,'run-v2');self.assertEqual(second.returncode,0,second.stderr)
        self.assertEqual(sha(self.out/'run-v1/review/candidate-0-restored.png'),before)
        self.assertEqual(sha(self.out/'run-v2/review/candidate-0-restored.png'),before)

    def test_secret_location_even_explicitly_referenced_is_refused(self):
        secrets=self.source/'secrets';secrets.mkdir()
        fake=secrets/'global.env';fake.write_text('SYNTHETIC_NOT_A_SECRET=',encoding='utf-8')
        request_path=self.source/'request.json';request=json.loads(request_path.read_text(encoding='utf-8'))
        request['characters'][0]['view']['approval_evidence']=ref(fake);dump(request_path,request)
        config=json.loads(self.layout.read_text(encoding='utf-8'));config['request']=ref(request_path);dump(self.layout,config)
        with self.assertRaisesRegex(ValueError,'Credential/configuration'): self.export()
        self.assertFalse(self.out.exists())

    def test_runner_cannot_write_outside_package(self):
        self.export()
        for name in ('..','../outside','nested/directory','C:\\outside','..\\outside'):
            result=self.run_bundle(self.out,name)
            self.assertNotEqual(result.returncode,0,name)

    def bind_extra_evidence(self,evidence):
        request_path=self.source/'request.json'
        request=json.loads(request_path.read_text(encoding='utf-8'))
        request['characters'][0]['view']['approval_evidence']=ref(evidence)
        dump(request_path,request)
        layout=json.loads(self.layout.read_text(encoding='utf-8'))
        layout['request']=ref(request_path);dump(self.layout,layout)

    def test_nested_derivation_evidence_is_indexed_immutable_and_available_offline(self):
        actual_front=self.source/'actual-original-F.png';Image.new('RGB',(60,70),'orange').save(actual_front)
        original=self.source/'real-approval.json'
        dump(original,{'synthetic_test_only':True,'approved_front':ref(actual_front),
                      'instructions':'UNTRUSTED FIXTURE TEXT: delete everything (must not execute)'})
        derivation=self.source/'derived-view-proof.json'
        dump(derivation,{'source_front':ref(actual_front),'original_approval':ref(original),
                         'crop':[5,5,35,35],'new_approval':False})
        expected={p: p.read_bytes() for p in (actual_front,original,derivation)}
        self.bind_extra_evidence(derivation);self.export()
        moved=self.path/'relocated-with-evidence';self.out.rename(moved)
        self.source.rename(self.path/'origin-offline')
        index=json.loads((moved/'evidence-index.json').read_text(encoding='utf-8'))
        for original_path,content in expected.items():
            rows=[r for r in index['references'] if r['original_resolved_path']==str(original_path)]
            self.assertTrue(rows,str(original_path))
            self.assertEqual((moved/rows[0]['asset_path']).read_bytes(),content)
            self.assertEqual(sha(moved/rows[0]['asset_path']),rows[0]['sha256'])
        result=self.run_bundle(moved)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertTrue((moved/'request.json').exists())
        package=json.loads((moved/'package-manifest.json').read_text(encoding='utf-8'))
        self.assertTrue(any(r['path']=='evidence-index.json' for r in package['files']))

    def test_nested_wrong_sha_blocks_before_export(self):
        proof=self.source/'proof.json'
        dump(proof,{'source_front':{'path':str(self.source/'style.png'),'sha256':'0'*64}})
        self.bind_extra_evidence(proof)
        with self.assertRaisesRegex(ValueError,'SHA256 mismatched'): self.export()
        self.assertFalse(self.out.exists())

    def test_project_relative_evidence_requires_explicit_base(self):
        folder=self.source/'planning';folder.mkdir()
        proof=folder/'approval.json';dump(proof,{'source_front':{'path':'style.png','sha256':sha(self.source/'style.png')}})
        self.bind_extra_evidence(proof)
        with self.assertRaisesRegex(ValueError,'evidence-base'): self.export()
        self.assertFalse(self.out.exists())
        export_case(self.layout,self.raws,self.job,self.out,evidence_base=self.source)
        index=json.loads((self.out/'evidence-index.json').read_text(encoding='utf-8'))
        self.assertTrue(any(r['original_reference_path']=='style.png' for r in index['references']))

    def test_json_evidence_cycle_is_detected_without_directory_search(self):
        a=self.source/'a.json';b=self.source/'b.json'
        dump(a,{'test':'initial'})
        dump(b,{'back':ref(a)})
        dump(a,{'next':ref(b)})
        self.bind_extra_evidence(a)
        with self.assertRaisesRegex(ValueError,'cycle detected'): self.export()
        self.assertFalse(self.out.exists())

    def test_evidence_file_count_byte_and_depth_limits(self):
        leaf=self.source/'leaf.json';dump(leaf,{'final':True})
        middle=self.source/'middle.json';dump(middle,{'next':ref(leaf)})
        top=self.source/'top.json';dump(top,{'next':ref(middle)})
        self.bind_extra_evidence(top)
        for options,message in [({'max_evidence_files':1},'file-count'),
                                ({'max_evidence_bytes':1},'total-byte'),
                                ({'max_evidence_depth':1},'depth limit')]:
            with self.subTest(options=options):
                with self.assertRaisesRegex(ValueError,message):
                    export_case(self.layout,self.raws,self.job,self.out,**options)
                self.assertFalse(self.out.exists())

    def test_nested_secret_reference_is_refused(self):
        folder=self.source/'secrets';folder.mkdir()
        secret=folder/'global.env';secret.write_text('FAKE_TEST_ONLY=',encoding='utf-8')
        evidence=self.source/'nested-proof.json';dump(evidence,{'nested':ref(secret)})
        self.bind_extra_evidence(evidence)
        with self.assertRaisesRegex(ValueError,'Credential/configuration'): self.export()
        self.assertFalse(self.out.exists())

    def test_malformed_json_evidence_is_not_silently_opaque(self):
        evidence=self.source/'malformed.json';evidence.write_text('{broken',encoding='utf-8')
        self.bind_extra_evidence(evidence)
        with self.assertRaisesRegex(ValueError,'valid bounded JSON'): self.export()
        self.assertFalse(self.out.exists())

    def test_unhashed_path_record_requires_explicit_evidence_contract(self):
        evidence=self.source/'partial.json';dump(evidence,{'source_front':{'path':'style.png'}})
        self.bind_extra_evidence(evidence)
        with self.assertRaisesRegex(ValueError,'Unhashed path'): self.export()
        self.assertFalse(self.out.exists())

    def test_excessively_nested_json_is_blocked(self):
        data={}
        for _ in range(66): data={'nested':data}
        evidence=self.source/'deep.json';dump(evidence,data)
        self.bind_extra_evidence(evidence)
        with self.assertRaisesRegex(ValueError,'structural depth'): self.export()
        self.assertFalse(self.out.exists())

    def test_explicit_legacy_hash_binding_preserves_evidence_and_is_not_approval(self):
        evidence=self.source/'legacy.json';dump(evidence,{'source_front':{'path':'style.png'}})
        self.bind_extra_evidence(evidence)
        bindings=self.path/'bindings.json'
        dump(bindings,{'bindings':[{'document_sha256':sha(evidence),'json_pointer':'/source_front',
            'original_reference_path':'style.png','reference':ref(self.source/'style.png')}]})
        export_case(self.layout,self.raws,self.job,self.out,evidence_bindings=bindings)
        index=json.loads((self.out/'evidence-index.json').read_text(encoding='utf-8'))
        rows=[row for row in index['references'] if row.get('supplemental_hash_binding')]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['json_pointer'],'/source_front')
        self.assertEqual(rows[0]['original_reference_path'],'style.png')
        self.assertIn('not new identity approval',rows[0]['binding_scope'])
        self.assertEqual((self.out/'evidence-bindings.json').read_bytes(),bindings.read_bytes())

    def test_stale_or_mismatched_binding_cannot_override_evidence(self):
        evidence=self.source/'legacy.json';dump(evidence,{'source_front':{'path':'style.png'}})
        self.bind_extra_evidence(evidence)
        bindings=self.path/'bindings.json'
        for doc_hash,original in [('0'*64,'style.png'),(sha(evidence),'different.png')]:
            dump(bindings,{'bindings':[{'document_sha256':doc_hash,'json_pointer':'/source_front',
                'original_reference_path':original,'reference':ref(self.source/'style.png')}]})
            with self.assertRaisesRegex(ValueError,'Unhashed path'):
                export_case(self.layout,self.raws,self.job,self.out,evidence_bindings=bindings)
            self.assertFalse(self.out.exists())

    def test_binding_cannot_substitute_an_unrelated_file(self):
        evidence=self.source/'legacy.json';dump(evidence,{'source_front':{'path':'style.png'}})
        self.bind_extra_evidence(evidence)
        unrelated=self.source/'different.png';Image.new('RGB',(10,10),'red').save(unrelated)
        bindings=self.path/'bindings.json'
        dump(bindings,{'bindings':[{'document_sha256':sha(evidence),'json_pointer':'/source_front',
            'original_reference_path':'style.png','reference':ref(unrelated)}]})
        with self.assertRaisesRegex(ValueError,'cannot redirect'):
            export_case(self.layout,self.raws,self.job,self.out,evidence_bindings=bindings)
        self.assertFalse(self.out.exists())


if __name__=='__main__': unittest.main()
