import io
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from process_photos import Processor, cutout


class FixedMask:
    def __init__(self):
        self.calls = 0

    def predict(self, image):
        self.calls += 1
        mask = Image.new("L", image.size, 0)
        mask.paste(255, (2, 2, image.width - 2, image.height - 2))
        return [mask]


class PhotoPipelineTests(unittest.TestCase):
    def test_reviewed_ring_highlight_is_opaque_but_ring_opening_is_transparent(self):
        root=Path(__file__).resolve().parent.parent
        folder=root/'preview/assets/products-hires-cutout'
        record=json.loads((folder/'manifest.json').read_text())['photos']['ring-08-1.jpg']
        with Image.open(folder/record['file']) as image:
            result=image.convert('RGBA')
        with Image.open(root/'preview/assets/products-hires-original/ring-08-1.jpg') as original:
            np.testing.assert_array_equal(np.asarray(result)[:,:,:3],np.asarray(original.convert('RGB')))
        for point in [(250,350),(270,340),(290,335)]:
            self.assertEqual(result.getpixel(point)[3],255)
        self.assertEqual(result.getpixel((250,250))[3],0)

    def test_new_or_changed_cutout_stays_unpublished_until_exact_output_reviewed(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); originals=root/'originals'; originals.mkdir()
            source=originals/'ring.png'; Image.new('RGB',(10,10),(230,180,100)).save(source)
            policy=root/'policy.json'; policy.write_text('{"require_review":true}')
            worker=Processor(originals,root/'output','test',root/'cache',policy=policy)
            worker.session=FixedMask()
            self.assertEqual(worker.scan()['pending_review'],1)
            self.assertNotIn('ring.png',(root/'output/manifest.js').read_text())
            record=json.loads((root/'output/manifest.json').read_text())['photos']['ring.png']
            output=root/'output'/record['file']
            policy.write_text(json.dumps({'require_review':True,'approved_cutouts':{'ring.png':{'signature':record['signature'],'output_sha256':hashlib.sha256(output.read_bytes()).hexdigest()}}}))
            self.assertEqual(worker.scan()['available'],1)
            self.assertIn('ring.png',(root/'output/manifest.js').read_text())
            # Changing alpha alone must invalidate review even when RGB stays identical.
            im=Image.open(output).convert('RGBA'); im.putalpha(255); im.save(output)
            self.assertEqual(worker.scan()['pending_review'],1)
            Image.new('RGB',(10,10),(230,181,100)).save(source)
            self.assertEqual(worker.scan()['pending_review'],1)

    def test_only_classified_product_photos_are_processed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            originals = root / 'originals'
            originals.mkdir()
            for name in ['ring.png', 'new-package.png']:
                Image.new('RGB', (10, 10), (240, 220, 180)).save(originals / name)
            policy = root / 'policy.json'
            policy.write_text('{"product_photos": ["ring.png"]}')
            processor = Processor(originals, root / 'output', 'test', root / 'cache', policy=policy)
            processor.session = FixedMask()
            self.assertEqual(processor.scan()['processed'], 1)
            self.assertEqual(processor.session.calls, 1)
            manifest = json.loads((root / 'output/manifest.json').read_text())
            self.assertEqual(manifest['originals'], ['new-package.png'])
            self.assertEqual(list(manifest['photos']), ['ring.png'])

    def test_background_policy_removes_cached_cutout_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            originals = root / 'originals'
            originals.mkdir()
            path = originals / 'packaging.png'
            Image.new('RGB', (10, 10), (245, 240, 230)).save(path)
            before = path.read_bytes()
            policy = root / 'policy.json'
            policy.write_text('{"keep_original": []}')
            processor = Processor(originals, root / 'output', 'test', root / 'cache', policy=policy)
            processor.session = FixedMask()
            self.assertEqual(processor.scan()['available'], 1)
            policy.write_text('{"keep_original": ["packaging.png"]}')
            self.assertEqual(processor.scan()['available'], 0)
            self.assertEqual(processor.session.calls, 1)
            self.assertEqual(path.read_bytes(), before)
            manifest = json.loads((root / 'output/manifest.json').read_text())
            self.assertEqual(manifest['originals'], ['packaging.png'])
            self.assertNotIn('packaging.png', manifest['photos'])
            self.assertNotIn('packaging.png', (root / 'output/manifest.js').read_text())

    def test_white_highlights_and_gold_rgb_are_not_recolored(self):
        source = Image.new("RGB", (10, 10), (231, 177, 83))
        source.putpixel((5, 5), (255, 255, 255))
        output, _ = cutout(source, FixedMask())
        np.testing.assert_array_equal(np.asarray(source), np.asarray(output)[:, :, :3])
        self.assertEqual(output.getpixel((5, 5)), (255, 255, 255, 255))
        self.assertEqual(output.getpixel((0, 0))[3], 0)

    def test_existing_transparency_and_dimensions_survive(self):
        source = Image.new("RGBA", (12, 10), (200, 140, 20, 255))
        source.putpixel((5, 5), (200, 140, 20, 0))
        output, _ = cutout(source, FixedMask())
        self.assertEqual(output.size, (12, 10))
        self.assertEqual(output.getpixel((5, 5))[3], 0)
        with self.assertRaises(ValueError):
            cutout(source, None, Image.new("L", (10, 10), 255))

    def test_cache_updates_changed_input_and_does_not_publish_broken_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            originals = root / "originals"
            originals.mkdir()
            path = originals / "ring.png"
            Image.new("RGB", (10, 10), (201, 160, 70)).save(path)
            original_bytes = path.read_bytes()
            processor = Processor(originals, root / "output", "test", root / "cache")
            processor.session = FixedMask()
            self.assertEqual(processor.scan()["processed"], 1)
            self.assertEqual(processor.scan()["cached"], 1)
            self.assertEqual(processor.session.calls, 1)
            self.assertEqual(path.read_bytes(), original_bytes)
            Image.new("RGB", (10, 10), (231, 170, 80)).save(path)
            self.assertEqual(processor.scan()["processed"], 1)
            self.assertEqual(processor.session.calls, 2)
            path.write_bytes(b"partially uploaded file")
            result = processor.scan()
            self.assertIn("ring.png", result["errors"])
            self.assertEqual(result["available"], 0)
            Image.new("RGB", (10, 10), (231, 170, 80)).save(path)
            self.assertEqual(processor.scan()["available"], 1)

    def test_reviewed_mask_change_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            originals, masks = root / "originals", root / "masks"
            originals.mkdir(); masks.mkdir()
            Image.new("RGB", (10, 10), (240, 230, 210)).save(originals / "ring.png")
            mask = Image.new("L", (10, 10), 0)
            mask.paste(255, (2, 2, 8, 8))
            mask.save(masks / "ring.png.png")
            (masks / "sources.json").write_text(json.dumps({"ring.png": {"source_sha256": hashlib.sha256((originals / "ring.png").read_bytes()).hexdigest()}}))
            processor = Processor(originals, root / "output", "test", root / "cache", masks)
            self.assertEqual(processor.scan()["processed"], 1)
            self.assertIsNone(processor.session)
            self.assertEqual(processor.scan()["cached"], 1)
            mask.putpixel((4, 4), 0)
            mask.save(masks / "ring.png.png")
            self.assertEqual(processor.scan()["processed"], 1)
            # A reviewed mask belongs to one source, not every future upload with this name.
            Image.new("RGB", (10, 10), (180, 150, 80)).save(originals / "ring.png")
            processor.session = FixedMask()
            self.assertEqual(processor.scan()["processed"], 1)
            self.assertEqual(processor.session.calls, 1)


if __name__ == "__main__":
    unittest.main()
