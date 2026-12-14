from django.core.cache import cache
from django.test import Client, TestCase, override_settings


@override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
class EmailSessionTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.mail = 'session-test@example.com'

    def tearDown(self):
        cache.delete(self.mail)

    def post(self, path, data):
        token = self.client.get('/api/session/').json()['csrfToken']
        return self.client.post(path, data, HTTP_X_CSRFTOKEN=token)

    def test_login_access_refresh_and_logout(self):
        for name in ['top-products', 'monthly-trend', 'category-pie']:
            self.assertEqual(self.client.get(f'/api/chart/{name}/').status_code, 401)
        self.assertEqual(self.post('/api/ai/chat/', {}).status_code, 401)
        cache.set(self.mail, '1234', 300)
        self.assertEqual(self.post('/api/login/', {'mail': self.mail, 'vcode': '0000'}).status_code, 400)
        self.assertFalse(self.client.get('/api/session/').json()['authenticated'])
        result = self.post('/api/login/', {'mail': self.mail, 'vcode': '1234'})
        self.assertEqual(result.status_code, 200)
        self.assertIsNone(cache.get(self.mail))
        self.assertTrue(self.client.get('/api/session/').json()['authenticated'])
        for name in ['top-products', 'monthly-trend', 'category-pie']:
            self.assertEqual(self.client.get(f'/api/chart/{name}/').status_code, 200)
        # Invalid content type reaches validation after authentication, never the model.
        self.assertEqual(self.post('/api/ai/chat/', {}).status_code, 415)
        cookie_before_logout = self.client.cookies['sessionid'].value
        self.assertEqual(self.post('/api/logout/', {}).status_code, 200)
        self.assertFalse(self.client.get('/api/session/').json()['authenticated'])
        self.assertEqual(self.client.get('/api/chart/top-products/').status_code, 401)
        self.client.cookies['sessionid'] = cookie_before_logout
        self.assertEqual(self.client.get('/api/chart/top-products/').status_code, 401)

    def test_csrf_and_methods(self):
        self.assertEqual(self.client.post('/api/login/', {}).status_code, 403)
        self.assertEqual(self.client.post('/api/logout/', {}).status_code, 403)
        self.assertEqual(self.client.post('/api/send_vcode/', {}).status_code, 403)
        self.assertEqual(self.client.get('/api/login/').status_code, 405)
        self.assertEqual(self.client.get('/api/logout/').status_code, 405)
        self.assertEqual(self.client.get('/api/send_vcode/').status_code, 405)
