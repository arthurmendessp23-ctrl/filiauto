"""Regression: valid compressed uploads must survive lossless private normalization."""
from io import BytesIO
import random
import unittest
from PIL import Image
from server import art

class ImageNormalizationTest(unittest.TestCase):
    def test_valid_jpeg_normalizes_above_upload_limit_without_losing_internal_access(self):
        photo=Image.frombytes('RGB',(1600,1600),random.Random(42).randbytes(1600*1600*3))
        compressed=BytesIO();photo.save(compressed,format='JPEG',quality=55)
        self.assertLess(len(compressed.getvalue()),5_000_000)
        decoded=art.product_image(compressed.getvalue());normalized=BytesIO();decoded.save(normalized,format='PNG')
        self.assertGreater(len(normalized.getvalue()),5_000_000)
        with self.assertRaises(ValueError):art.product_image(normalized.getvalue())
        restored=art.product_image(normalized.getvalue(),stored=True)
        self.assertEqual(decoded.tobytes(),restored.tobytes())
