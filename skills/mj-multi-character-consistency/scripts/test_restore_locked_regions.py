import tempfile
import unittest
from pathlib import Path
from PIL import Image
from restore_locked_regions import composite, restore, sha256


class RestoreTests(unittest.TestCase):
    def setup_images(self, root):
        canvas=Image.new('RGBA',(3,1))
        canvas.putdata([(50,80,100,255),(20,40,60,128),(0,0,0,0)])
        base=Image.new('RGB',(3,1),(200,100,50))
        mask=Image.new('L',(3,1))
        mask.putdata([255,0,0])
        paths=[root/'canvas.png',root/'base.png',root/'mask.png']
        for image,path in zip((canvas,base,mask),paths): image.save(path)
        return paths

    def test_exact_core_and_unchanged_outside_after_png_decode(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); paths=self.setup_images(root)
            before=[sha256(p) for p in paths]
            r=restore(*paths,root/'out.png',root/'report.json')
            with Image.open(root/'out.png') as out:
                self.assertEqual(out.getpixel((0,0)),(50,80,100))
                self.assertEqual(out.getpixel((2,0)),(200,100,50))
                self.assertNotEqual(out.getpixel((1,0)),(20,40,60))
            self.assertTrue(r['core_check']['all_identical'])
            self.assertTrue(r['outside_check']['all_identical'])
            self.assertEqual(before,[sha256(p) for p in paths])

    def test_dimension_mismatch(self):
        with self.assertRaises(ValueError):
            composite(Image.new('RGBA',(2,2)),Image.new('RGB',(3,2)),Image.new('L',(2,2)))

    def test_mask_misalignment(self):
        with self.assertRaises(ValueError):
            composite(Image.new('RGBA',(2,2),(1,2,3,255)),Image.new('RGB',(2,2)),Image.new('L',(2,2)))

    def test_nonbinary_mask(self):
        with self.assertRaises(ValueError):
            composite(Image.new('RGBA',(2,2),(1,2,3,255)),Image.new('RGB',(2,2)),Image.new('L',(2,2),128))

    def test_empty_mask(self):
        with self.assertRaises(ValueError):
            composite(Image.new('RGBA',(2,2)),Image.new('RGB',(2,2)),Image.new('L',(2,2)))

    def test_transparent_candidate(self):
        with self.assertRaises(ValueError):
            composite(Image.new('RGBA',(2,2),(1,2,3,255)),Image.new('RGBA',(2,2)),Image.new('L',(2,2),255))

    def test_hash_mismatch_no_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); paths=self.setup_images(root)
            with self.assertRaises(ValueError):
                restore(*paths,root/'out.png',root/'report.json',{'candidate':'0'*64})
            self.assertFalse((root/'out.png').exists())

    def test_existing_output_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); paths=self.setup_images(root)
            Image.new('RGB',(1,1),(9,8,7)).save(root/'out.png')
            old_hash=sha256(root/'out.png')
            with self.assertRaises(FileExistsError):
                restore(*paths,root/'out.png',root/'report.json')
            self.assertEqual(old_hash,sha256(root/'out.png'))

    def test_source_alias_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); paths=self.setup_images(root)
            with self.assertRaises(ValueError):
                restore(*paths,paths[0],root/'report.json')

    def test_lossy_output_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); paths=self.setup_images(root)
            with self.assertRaises(ValueError):
                restore(*paths,root/'out.jpg',root/'report.json')


if __name__=='__main__': unittest.main()
