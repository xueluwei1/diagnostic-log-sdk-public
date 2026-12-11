import hashlib
import http.client
import tempfile
import threading
import unittest
from pathlib import Path
from server import Receiver


class ReceiverTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = Receiver(('127.0.0.1', 0), Path(self.temp.name), {'receiver_id': 'a' * 32})
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def upload(self, package):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        body = b'encrypted-log'
        connection.request('POST', '/api/logs', body, {'X-Upload-Token': self.server.token, 'X-Bug-Ids': 'BUG-42', 'X-App-Package': package})
        response = connection.getresponse()
        result = response.read()
        connection.close()
        return response.status, result, hashlib.sha256(body).hexdigest()

    def test_packages_store_independently(self):
        for package in ('one.example.app', 'two.example.app'):
            status, receipt, digest = self.upload(package)
            self.assertEqual(status, 201)
            self.assertIn(digest.encode(), receipt)
            self.assertEqual(len(list((self.server.files / package / 'BUG-42').glob('*.log'))), 1)
        status, _, _ = self.upload('../escape')
        self.assertEqual(status, 400)


if __name__ == '__main__':
    unittest.main()
