"""Strict provenance/pixel tests on synthetic fixtures; not face recognition."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from build_locked_canvas import build,sha
from restore_locked_regions import restore
from verify_cast_contract import verify_cast


def file_ref(path):
    return {'path':str(path),'sha256':sha(path)}


def save_json(path,data):
    path.write_text(json.dumps(data),encoding='utf-8')


def strict_fixture(path):
    """Four fully covered synthetic swatches with explicit root/view provenance."""
    proof=path/'approval.txt';proof.write_text('Synthetic approval evidence only',encoding='utf-8')
    matte=path/'matte.png';Image.new('L',(20,20),255).save(matte)
    request={'schema_version':2,'expected_ids':['C01','C02','C03','C04'],
             'required_scene_checks':['new_background'],'characters':[]}
    config={'schema_version':2,'canvas_size':[100,70],'characters':[]}
    for index,cid in enumerate(request['expected_ids']):
        source=path/(cid+'.png');Image.new('RGB',(20,20),(40*index,80,160)).save(source)
        root=file_ref(source);view={**root,'view_id':'original','approval_evidence':file_ref(proof)}
        request['characters'].append({'id':cid,'root':root,'view':view})
        config['characters'].append({'id':cid,'view_id':'original','approval_evidence':'Synthetic only',
            'source':root,'matte':file_ref(matte),'crop':[0,0,20,20],'output_size':[20,20],
            'position':[5+24*index,10],'protected_boxes_crop':[[0,0,20,20]]})
    request_path=path/'request.json';save_json(request_path,request)
    config['request']=file_ref(request_path)
    config_path=path/'layout.json';save_json(config_path,config)
    manifest=build(config_path,path/'built');manifest_path=path/'built/layout-manifest.json'
    raw=path/'candidate.png';Image.new('RGB',(100,70),(12,13,14)).save(raw)
    output=path/'output.png'
    restore(manifest['canvas']['path'],raw,manifest['mask']['path'],output,path/'legacy-pixel.json')
    contract=verify_cast(manifest_path,raw,output)
    contract_path=path/'strict-pixel.json';save_json(contract_path,contract)
    record={'schema_version':2,'job_id':'00000000-0000-0000-0000-000000000001',
        'source_job_id':'00000000-0000-0000-0000-000000000001','job_status':'COMPLETED',
        'output_kind':'deterministic_composite','scope':'Synthetic record, not visual approval',
        'reviewer':'test','review_method':'synthetic','evidence_path':str(proof),
        'request':file_ref(request_path),'layout_manifest':file_ref(manifest_path),
        'output':file_ref(output),'original_output':file_ref(raw),'pixel_contract_path':str(contract_path),
        'expected_ids':request['expected_ids'],'observed_count':4,'mapping_status':'PASS',
        'anatomy_status':'PASS','style_status':'PASS','additional_requirements':{'new_background':'PASS'},
        'reference_files':{row['id']:row['root'] for row in request['characters']},
        'characters':[{'id':cid,**{field:'PASS' for field in ('identity','hair','age','wardrobe','props','mask_coverage','seam')},
                       'notes':'Synthetic fixture only'} for cid in request['expected_ids']]}
    return {'request':request,'request_path':request_path,'config':config,'config_path':config_path,
            'manifest':manifest,'manifest_path':manifest_path,'raw':raw,'output':output,
            'contract':contract,'contract_path':contract_path,'record':record}


class StrictCastTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name);self.f=strict_fixture(self.path)

    def verify(self):
        return verify_cast(self.f['manifest_path'],self.f['raw'],self.f['output'])

    def test_four_source_bound_cores_exact(self):
        result=self.verify()
        self.assertEqual(result['status'],'CAST_PIXEL_CONTRACT_PASS')
        self.assertEqual([row['core_check']['pixels'] for row in result['per_person']],[400]*4)
        self.assertEqual(result['core_check']['pixels'],1600)

    def test_requested_fourth_character_cannot_be_omitted(self):
        config=copy.deepcopy(self.f['config']);config['characters'].pop()
        path=self.path/'three.json';save_json(path,config)
        with self.assertRaisesRegex(ValueError,'every requested character'):
            build(path,self.path/'three-built')

    def test_wrong_character_source_cannot_be_bound(self):
        config=copy.deepcopy(self.f['config']);config['characters'][0]['source']=config['characters'][1]['source']
        path=self.path/'wrong.json';save_json(path,config)
        with self.assertRaisesRegex(ValueError,'source/view'):
            build(path,self.path/'wrong-built')

    def test_changed_source_fails(self):
        Image.new('RGB',(20,20),'yellow').save(self.path/'C01.png')
        with self.assertRaises(ValueError): self.verify()

    def test_manifest_declared_counts_are_rebuilt(self):
        manifest=copy.deepcopy(self.f['manifest']);manifest['characters'][0]['opaque_pixels']=1
        save_json(self.f['manifest_path'],manifest)
        with self.assertRaisesRegex(ValueError,'source-derived characters'): self.verify()

    def test_replaced_canvas_not_derived_from_roots_is_rejected(self):
        manifest=copy.deepcopy(self.f['manifest'])
        canvas_path=Path(manifest['canvas']['path'])
        with Image.open(canvas_path) as source: image=source.copy()
        image.putpixel((5,10),(250,0,0,255));image.save(canvas_path)
        manifest['canvas']=file_ref(canvas_path);save_json(self.f['manifest_path'],manifest)
        with self.assertRaisesRegex(ValueError,'not derivable'): self.verify()

    def test_changed_person_pixel_is_rejected(self):
        with Image.open(self.f['output']) as source: image=source.copy()
        image.putpixel((5,10),(0,0,0));image.save(self.f['output'])
        with self.assertRaisesRegex(ValueError,'character core'): self.verify()

    def test_changed_outside_is_rejected(self):
        with Image.open(self.f['output']) as source: image=source.copy()
        image.putpixel((0,0),(0,0,0));image.save(self.f['output'])
        with self.assertRaises(ValueError): self.verify()

    def test_non_image_png_cannot_pass(self):
        self.f['output'].write_bytes(b'not an image')
        with self.assertRaises(OSError): self.verify()

    def test_jpeg_disguised_as_png_is_rejected(self):
        Image.new('RGB',(100,70),'white').save(self.f['output'],format='JPEG')
        with self.assertRaisesRegex(ValueError,'PNG'): self.verify()

    def test_view_requires_frozen_approval_evidence(self):
        request=copy.deepcopy(self.f['request']);request['characters'][0]['view']['approval_evidence']['sha256']='0'*64
        path=self.path/'wrong-request.json';save_json(path,request)
        config=copy.deepcopy(self.f['config']);config['request']=file_ref(path)
        config_path=self.path/'wrong-approval-layout.json';save_json(config_path,config)
        with self.assertRaises(ValueError): build(config_path,self.path/'bad-approval')

    def test_other_approved_view_has_explicit_root_relation(self):
        request=copy.deepcopy(self.f['request'])
        new_view=self.path/'C01-view.png';Image.new('RGB',(20,20),'cyan').save(new_view)
        request['characters'][0]['view'].update(file_ref(new_view))
        path=self.path/'view-request.json';save_json(path,request)
        config=copy.deepcopy(self.f['config']);config['request']=file_ref(path)
        config['characters'][0]['source']=file_ref(new_view)
        config_path=self.path/'view-layout.json';save_json(config_path,config)
        result=build(config_path,self.path/'view-built')
        self.assertNotEqual(result['characters'][0]['root']['sha256'],result['characters'][0]['source']['sha256'])


if __name__=='__main__':
    unittest.main()
