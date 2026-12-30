import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / 'scripts' / 'download-speaker-model.py'
if not script.exists():
    script = Path(__file__).with_name('download-speaker-model.py')
spec = importlib.util.spec_from_file_location('speaker_download', script)
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


class SpeakerDownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.good = b'valid bytes'
        self.target = self.root / model.NAME
        for name, value in [('SIZE', len(self.good)), ('SHA256', hashlib.sha256(self.good).hexdigest())]:
            p = patch.object(model, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(model.time, 'sleep')
        p.start()
        self.addCleanup(p.stop)

    def test_verified_cache_needs_no_network(self):
        self.target.write_bytes(self.good)
        with patch.object(model, 'urlopen') as network:
            self.assertEqual(model.download(self.root), self.target)
            network.assert_not_called()

    def test_primary_download_verified(self):
        with patch.object(model, 'urlopen', return_value=io.BytesIO(self.good)) as network:
            self.assertEqual(model.download(self.root).read_bytes(), self.good)
            self.assertEqual(network.call_count, 1)

    def test_wrong_hash_falls_back(self):
        wrong = b'x' * len(self.good)
        with patch.object(model, 'urlopen', side_effect=[io.BytesIO(wrong), io.BytesIO(wrong), io.BytesIO(self.good)]) as network:
            self.assertEqual(model.download(self.root).read_bytes(), self.good)
            self.assertIn('huggingface.co', network.call_args.args[0].full_url)
        self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_network_error_retry(self):
        with patch.object(model, 'urlopen', side_effect=[OSError('network'), io.BytesIO(self.good)]) as network:
            self.assertEqual(model.download(self.root).read_bytes(), self.good)
            self.assertEqual(network.call_count, 2)

    def test_all_bad_preserves_existing(self):
        self.target.write_bytes(b'previous')
        with patch.object(model, 'urlopen', side_effect=[io.BytesIO(b'x') for _ in range(4)]):
            with self.assertRaisesRegex(RuntimeError, 'No replacement installed'):
                model.download(self.root)
        self.assertEqual(self.target.read_bytes(), b'previous')
        self.assertEqual(list(self.root.glob('*.tmp')), [])

    def test_oversized_never_installed(self):
        with patch.object(model, 'urlopen', side_effect=[io.BytesIO(self.good + b'x') for _ in range(4)]):
            with self.assertRaises(RuntimeError):
                model.download(self.root)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.root.glob('*.tmp')), [])


if __name__ == '__main__':
    unittest.main()
