"""Synthetic preparation contract tests, not face-quality tests."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from build_locked_canvas import build

class CanvasTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)
        Image.new('RGB',(30,30),'red').save(self.path/'source.png')
        Image.new('L',(20,20),255).save(self.path/'matte.png')
        ref=lambda name:{'path':name,'sha256':hashlib.sha256((self.path/name).read_bytes()).hexdigest()}
        char={'id':'C01','view_id':'approved_test_view','approval_evidence':'synthetic only',
              'source':ref('source.png'),'matte':ref('matte.png'),'crop':[5,5,25,25],
              'output_size':[20,20],'position':[0,0],'protected_boxes_crop':[[3,3,17,17]]}
        other=copy.deepcopy(char);other.update(id='C02',position=[30,0])
        self.config={'canvas_size':[60,30],'characters':[char,other]}
    def run_build(self):
        path=self.path/'layout.json';path.write_text(json.dumps(self.config),encoding='utf-8')
        return build(path,self.path/'new')
    def test_two_separate_heads_and_masks(self):
        result=self.run_build()
        self.assertEqual([c['opaque_pixels'] for c in result['characters']],[400,400])
        with Image.open(result['canvas']['path']) as im:
            self.assertEqual(im.getpixel((1,1)),(255,0,0,255))
            self.assertEqual(im.getpixel((25,1)),(0,0,0,0))
    def test_duplicate_id_rejected(self):
        self.config['characters'][1]['id']='C01'
        with self.assertRaises(ValueError): self.run_build()
    def test_overlap_rejected(self):
        self.config['characters'][1]['position']=[10,0]
        with self.assertRaises(ValueError): self.run_build()
    def test_clipping_rejected(self):
        self.config['characters'][0]['position']=[-1,0]
        with self.assertRaises(ValueError): self.run_build()
    def test_nonuniform_scale_rejected(self):
        self.config['characters'][0]['output_size']=[20,19]
        with self.assertRaises(ValueError): self.run_build()
    def test_hash_change_rejected(self):
        self.config['characters'][0]['source']['sha256']='0'*64
        with self.assertRaises(ValueError): self.run_build()
    def test_protection_declaration_required(self):
        self.config['characters'][0]['protected_boxes_crop']=[]
        with self.assertRaises(ValueError): self.run_build()
    def test_soft_face_region_rejected(self):
        path=self.path/'matte.png';Image.new('L',(20,20),254).save(path)
        for c in self.config['characters']:
            c['matte']['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaises(ValueError): self.run_build()
    def test_existing_output_refused(self):
        self.run_build()
        with self.assertRaises(FileExistsError): self.run_build()
    def test_transparent_source_rejected(self):
        path=self.path/'source.png';Image.new('RGBA',(30,30),(255,0,0,0)).save(path)
        for c in self.config['characters']:
            c['source']['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        with self.assertRaises(ValueError): self.run_build()
    def test_transparent_LA_and_palette_sources_rejected(self):
        for mode in ('LA','P'):
            path=self.path/'source.png'
            if mode=='LA':
                image=Image.new('LA',(30,30),(200,0))
            else:
                image=Image.new('P',(30,30),0);image.info['transparency']=0
            image.save(path)
            for char in self.config['characters']:
                char['source']['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
            with self.assertRaises(ValueError): self.run_build()
    def test_transparent_tile_overlap_does_not_erase_previous_core(self):
        # First head core x=0..14. Second tile begins at x=10 but its core
        # is only at tile x=10..19, so opaque regions do not overlap.
        # Copying the second RGBA rectangle would erase first core x=10..14.
        a=Image.new('L',(20,20),0);a.paste(255,(0,0,15,20))
        b=Image.new('L',(20,20),0);b.paste(255,(10,0,20,20))
        a.save(self.path/'a.png');b.save(self.path/'b.png')
        for char,name in zip(self.config['characters'],('a.png','b.png')):
            char['matte']={'path':name,'sha256':hashlib.sha256((self.path/name).read_bytes()).hexdigest()}
        self.config['characters'][0]['protected_boxes_crop']=[[0,0,15,20]]
        self.config['characters'][1].update(position=[10,0],protected_boxes_crop=[[10,0,20,20]])
        result=self.run_build()
        with Image.open(result['canvas']['path']) as image:
            self.assertEqual(image.getpixel((12,5)),(255,0,0,255))
            self.assertEqual(image.getpixel((25,5)),(255,0,0,255))
        with Image.open(result['mask']['path']) as image:
            self.assertEqual(image.histogram()[255],500)

if __name__=='__main__':
    unittest.main()
