import unittest
from core.naver_speller import correct_text, fetch_passport_key
import requests

class MockResponse:
    def __init__(self, text, status_code=200):
        self.text = text
        self.status_code = status_code
    def raise_for_status(self):
        if self.status_code != 200:
            raise requests.HTTPError(f"Status {self.status_code}")

class MockSession(requests.Session):
    def __init__(self, key_html=None, proxy_json=None):
        super().__init__()
        self._key_html = key_html
        self._proxy_json = proxy_json
    def get(self, url, params=None, timeout=None, **kwargs):
        if 'search.naver.com' in url:
            return MockResponse(self._key_html or 'passportKey=mockkey123')
        if 'speller.cs.naver.com' in url:
            return MockResponse(self._proxy_json or '{"message":"corrected","errInfo":[]}')
        return super().get(url, params=params, timeout=timeout, **kwargs)

class TestNaverSpeller(unittest.TestCase):
    def test_fetch_key(self):
        sess = MockSession(key_html='foo passportKey=abc123 bar')
        key = fetch_passport_key(sess)
        self.assertEqual(key, 'abc123')

    def test_correct_success(self):
        sess = MockSession(proxy_json='{"message":"바뀐","errInfo":[{"orgStr":"오류","candWord":"수정","info":""}]}')
        res = correct_text('오류 문장', sess)
        self.assertTrue(res['has_error'])
        self.assertEqual(res['corrected'], '바뀐')
        self.assertEqual(len(res['errors']), 1)
        self.assertEqual(res['errors'][0]['wrong'], '오류')

    def test_key_fetch_failure(self):
        sess = MockSession(key_html='no key here')
        res = correct_text('test', sess)
        self.assertTrue(res['has_error'])
        self.assertIn('passportKey fetch failed', res['errors'][0]['msg'])

if __name__ == '__main__':
    unittest.main()
