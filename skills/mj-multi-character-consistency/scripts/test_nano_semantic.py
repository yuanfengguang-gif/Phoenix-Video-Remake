import base64
import io
import json
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
import nano_semantic as runner
import nano_transport as transport
import local_semantic_finish as finish

class Reply:
    status=200; will_close=False
    def read(self,n): return b'{"models":[{"name":"models/gemini-3-pro-image"}]}'
class Conn:
    def __init__(self,fail=False): self.sock=None; self.calls=[]; self.fail=fail; self.response=Reply()
    def connect(self):
        if self.fail: raise ssl.SSLEOFError('synthetic')
        self.sock=object()
    def request(self,method,*args,**kwargs): self.calls.append(method)
    def getresponse(self): return self.response
    def close(self): pass

class NanoTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='nano-portable-test-'); self.root=Path(self.tmp.name)
        Image.new('RGB',(20,20),'red').save(self.root/'scene.png')
        (self.root/'prompt.txt').write_text('Synthetic offline test',encoding='utf-8')
        (self.root/'authority.json').write_text('{"approval":"SYNTHETIC_NOT_REAL"}',encoding='utf-8')
        self.cfg={'prompt_path':'prompt.txt','images':[{'path':'scene.png','sha256':runner.sha(self.root/'scene.png')}],'authorities':[{'path':'authority.json','sha256':runner.sha(self.root/'authority.json')}],'response_format':{'type':'image','aspect_ratio':'16:9','image_size':'2K'},'authorization':{'max_new_posts':1,'max_gets':2,'automatic_retries':0,'deadline_at':'2099-01-01T00:00:00Z','user_instruction':'SYNTHETIC OFFLINE ONLY'}}
        self.write()
    def tearDown(self): self.tmp.cleanup()
    def write(self): (self.root/'job.json').write_text(json.dumps(self.cfg),encoding='utf-8')
    def test_prepare_minimal(self):
        _,body,_=runner.prepare(self.root); p=json.loads(body)
        self.assertEqual(set(p),{'model','input','store','response_format'}); self.assertEqual(len(p['input']),2)
    def test_default_no_network(self):
        with patch.object(transport,'ready',side_effect=AssertionError('network')): self.assertEqual(runner.run(self.root,None),0)
    def test_hash_change_blocks(self):
        self.cfg['images'][0]['sha256']='0'*64; self.write()
        with self.assertRaises(ValueError): runner.prepare(self.root)
    def test_path_escape_blocks(self):
        self.cfg['images'][0]['path']='../outside.png'; self.write()
        with self.assertRaises(ValueError): runner.prepare(self.root)
    def test_resolution_blocks(self):
        self.cfg['response_format']['image_size']='4K'; self.write()
        with self.assertRaises(ValueError): runner.prepare(self.root)
    def test_missing_authority_blocks(self):
        self.cfg['authorities']=[]; self.write()
        with self.assertRaises(ValueError): runner.prepare(self.root)
    def test_retry_authorization_blocks(self):
        self.cfg['authorization']['automatic_retries']=1; self.write()
        with self.assertRaises(ValueError): runner.prepare(self.root)
    def test_deadline_blocks_before_network(self):
        self.cfg['authorization']['deadline_at']='2000-01-01T00:00:00Z'; self.write()
        with self.assertRaises(ValueError),patch.object(transport,'ready',side_effect=AssertionError('network')): runner.run(self.root,'POST')
    def test_duplicate_blocks_before_network(self):
        transport.save(self.root/'submission-claim.json',{})
        with self.assertRaises(ValueError),patch.object(transport,'ready',side_effect=AssertionError('network')): runner.run(self.root,'POST')
    def test_get_requires_submission(self):
        with self.assertRaises(ValueError): runner.run(self.root,'GET')
    def test_preconnect_only_get(self):
        conn=Conn(); self.assertIs(transport.ready('synthetic',lambda:conn),conn); self.assertEqual(conn.calls,['GET']); self.assertEqual(conn.auto_open,0)
    def test_tls_failure_no_http(self):
        conn=Conn(True)
        with self.assertRaises(ssl.SSLEOFError): transport.ready('synthetic',lambda:conn)
        self.assertEqual(conn.calls,[])
    def test_get403_blocks(self):
        conn=Conn(); conn.response.status=403
        with self.assertRaises(ValueError): transport.ready('synthetic',lambda:conn)
    def test_early_id_not_prompt_id(self):
        self.assertEqual(transport.leading_metadata(b'{"input":"id: FAKE", "id":"REAL", "steps":[')['id'],'REAL')
    def test_nested_id_ignored(self): self.assertNotIn('id',transport.leading_metadata(b'{"input":{"id":"FAKE"},"steps":['))
    def test_archive_original_bytes(self):
        raw=(self.root/'scene.png').read_bytes(); obj={'id':'REAL','model':transport.MODEL,'status':'completed','steps':[{'type':'model_output','content':[{'type':'image','data':base64.b64encode(raw).decode()}]}]}
        self.assertEqual(runner.archive(self.root,obj),0); self.assertEqual((self.root/'candidate-0.png').read_bytes(),raw)
    def test_pending_not_delivered(self):
        self.assertEqual(runner.archive(self.root,{'status':'pending'}),0); self.assertFalse((self.root/'result.json').exists())
    def test_no_image_not_deliverable(self): self.assertEqual(runner.archive(self.root,{'status':'completed'}),4)
    def test_mask_face_overlap_blocks(self):
        Image.new('L',(20,20),255).save(self.root/'alpha.png')
        cfg={'base':self.cfg['images'][0],'candidate':self.cfg['images'][0],'alpha':{'path':'alpha.png','sha256':runner.sha(self.root/'alpha.png')},'authorities':self.cfg['authorities'],'faces':[{'id':'C01','box':[0,0,10,10]}]}
        transport.save(self.root/'finish.json',cfg)
        with self.assertRaises(ValueError): finish.finish(self.root/'finish.json',self.root/'out')
    def test_local_composite_exact_and_unknown(self):
        mask=Image.new('L',(20,20),0); mask.paste(255,(10,0,20,20)); mask.save(self.root/'alpha.png')
        Image.new('RGB',(20,20),'blue').save(self.root/'edit.png')
        cfg={'base':self.cfg['images'][0],'candidate':{'path':'edit.png','sha256':runner.sha(self.root/'edit.png')},'alpha':{'path':'alpha.png','sha256':runner.sha(self.root/'alpha.png')},'authorities':self.cfg['authorities'],'faces':[{'id':'C01','box':[0,0,10,10]}]}
        transport.save(self.root/'finish.json',cfg)
        self.assertEqual(finish.finish(self.root/'finish.json',self.root/'out'),{'C01':True})
        self.assertEqual(runner.read(self.root/'out/visual-review.json')['full_acceptance'],'UNKNOWN')
    def test_secret_split_redacted(self):
        class Streaming:
            status=200
            def __init__(self): self.parts=iter([b'{"id":"REAL","secret":"sec',b'ret-value"}',b''])
            def read1(self,n): return next(self.parts)
        obj=transport.capture(Streaming(),self.root/'capture','secret-value',lambda x:None)
        self.assertEqual(obj['secret'],'[REDACTED]'); self.assertNotIn(b'secret-value',(self.root/'capture/response.partial').read_bytes())

if __name__=='__main__': unittest.main(verbosity=2)
