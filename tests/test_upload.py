import unittest
import os
import shutil
import tempfile
import io
from src import server # Import module to patch manager

class TestUploadService(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        # Patch the manager to use the temp dir
        self.original_manager = server.manager
        server.manager = server.UploadManager(self.test_dir)

        self.app = server.app.test_client()
        self.app.testing = True

    def tearDown(self):
        # Restore manager
        server.manager = self.original_manager
        shutil.rmtree(self.test_dir)

    def test_upload_flow(self):
        dest_path = "uploaded_file.txt" # Relative path
        content = b"Hello world, this is a test for chunked upload."
        chunk_size = 10

        # 1. Init
        resp = self.app.post('/upload/init', json={'destination_path': dest_path})
        self.assertEqual(resp.status_code, 200)
        data = resp.json
        self.assertEqual(data['offset'], 0)
        upload_id = data['upload_id']

        # 2. Upload chunks
        offset = 0
        while offset < len(content):
            chunk = content[offset:offset+chunk_size]
            data = {
                'upload_id': upload_id,
                'offset': offset,
                'chunk_data': (io.BytesIO(chunk), 'chunk')
            }
            resp = self.app.post('/upload/chunk', data=data, content_type='multipart/form-data')
            self.assertEqual(resp.status_code, 200)
            offset += len(chunk)

        # 3. Complete
        resp = self.app.post('/upload/complete', json={'upload_id': upload_id})
        self.assertEqual(resp.status_code, 200)

        # Verify file in test_dir
        expected_path = os.path.join(self.test_dir, dest_path)
        self.assertTrue(os.path.exists(expected_path))
        with open(expected_path, 'rb') as f:
            self.assertEqual(f.read(), content)

    def test_resumption(self):
        dest_path = "resume_file.txt"
        content = b"First part. Second part."
        part1 = b"First part. "
        part2 = b"Second part."

        # Simulate existing partial file in test_dir
        part_path = os.path.join(self.test_dir, dest_path + ".part")
        with open(part_path, 'wb') as f:
            f.write(part1)

        # 1. Init - should detect partial
        resp = self.app.post('/upload/init', json={'destination_path': dest_path})
        self.assertEqual(resp.status_code, 200)
        data = resp.json
        self.assertEqual(data['offset'], len(part1))
        upload_id = data['upload_id']

        # 2. Upload remaining chunk
        data = {
            'upload_id': upload_id,
            'offset': len(part1),
            'chunk_data': (io.BytesIO(part2), 'chunk')
        }
        resp = self.app.post('/upload/chunk', data=data, content_type='multipart/form-data')
        self.assertEqual(resp.status_code, 200)

        # 3. Complete
        resp = self.app.post('/upload/complete', json={'upload_id': upload_id})
        self.assertEqual(resp.status_code, 200)

        # Verify file
        expected_path = os.path.join(self.test_dir, dest_path)
        with open(expected_path, 'rb') as f:
            self.assertEqual(f.read(), content)

    def test_upload_invalid_offset(self):
        dest_path = "invalid_offset.txt"

        resp = self.app.post('/upload/init', json={'destination_path': dest_path})
        upload_id = resp.json['upload_id']

        # Try to upload at offset 100 when size is 0
        data = {
            'upload_id': upload_id,
            'offset': 100,
            'chunk_data': (io.BytesIO(b"bad"), 'chunk')
        }
        resp = self.app.post('/upload/chunk', data=data, content_type='multipart/form-data')
        self.assertNotEqual(resp.status_code, 200)
        self.assertIn(b"Invalid offset", resp.data)

    def test_path_traversal_protection(self):
        # Test absolute path attempt
        resp = self.app.post('/upload/init', json={'destination_path': '/etc/passwd'})
        # Should be treated as relative 'etc/passwd' or blocked?
        # My implementation strips leading slashes, so it becomes 'etc/passwd' inside test_dir.
        # This is safe. Let's verify it didn't write to /etc/passwd.
        # And let's check response.
        self.assertEqual(resp.status_code, 200)
        # It should succeed but map to inside test_dir

        # Test .. traversal
        resp = self.app.post('/upload/init', json={'destination_path': '../outside.txt'})
        self.assertEqual(resp.status_code, 403)
        self.assertIn(b"Security violation", resp.data)

if __name__ == '__main__':
    unittest.main()
