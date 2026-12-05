import re

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from products.models import Product
from .models import Rating, User

ARABIC = re.compile(r'[؀-ۿ]')
PHONE_KEYS = {'phone_number', 'whatsapp_number'}
PASSWORD = 'Strong-pass-9876'


def make_user(username, **kwargs):
    kwargs.setdefault('phone_number', '22334455')
    kwargs.setdefault('whatsapp_number', '33445566')
    return User.objects.create_user(username=username, password=PASSWORD, **kwargs)


class PublicDataTests(TestCase):
    """Phone and WhatsApp numbers are only visible to their owner."""

    def setUp(self):
        self.client = APIClient()
        self.seller = make_user('seller1', first_name='Sidi')
        self.buyer = make_user('buyer1')
        Rating.objects.create(reviewer_id=self.buyer, seller_id=self.seller, score=5)
        self.product = Product.objects.create(
            title='هاتف', price=1500, description='جيد', seller=self.seller,
        )

    def assert_no_phone(self, user_data):
        self.assertFalse(PHONE_KEYS & set(user_data), f'phone keys exposed: {sorted(user_data)}')

    def test_product_list_seller_has_no_phone(self):
        response = self.client.get(reverse('product-list'))
        self.assertEqual(response.status_code, 200)
        seller = response.data['results'][0]['seller']
        self.assert_no_phone(seller)
        # Fields the frontend needs are still there.
        for key in ('id', 'username', 'first_name', 'last_name', 'image', 'ratings_received'):
            self.assertIn(key, seller)

    def test_product_detail_seller_has_no_phone(self):
        response = self.client.get(reverse('product-detail', args=[self.product.pk]))
        self.assertEqual(response.status_code, 200)
        self.assert_no_phone(response.data['seller'])

    def test_seller_profile_has_no_phone(self):
        response = self.client.get(reverse('user-detail', args=[self.seller.pk]))
        self.assertEqual(response.status_code, 200)
        self.assert_no_phone(response.data)
        for key in ('ratings_received', 'likes_received', 'products_count', 'date_joined', 'image'):
            self.assertIn(key, response.data)
        review = response.data['ratings_received'][0]
        for key in ('reviewer_name', 'score', 'comment', 'created'):
            self.assertIn(key, review)

    def test_users_by_rating_have_no_phone(self):
        response = self.client.get(reverse('list-users-by-rating', args=[5]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assert_no_phone(response.data[0])

    def test_user_list_requires_login(self):
        response = self.client.get(reverse('user-list'))
        self.assertEqual(response.status_code, 401)

    def test_user_list_logged_in_has_no_phone(self):
        self.client.force_authenticate(self.buyer)
        response = self.client.get(reverse('user-list'))
        self.assertEqual(response.status_code, 200)
        for user in response.data:
            self.assert_no_phone(user)

    def test_me_still_returns_own_phone(self):
        self.client.force_authenticate(self.seller)
        response = self.client.get(reverse('me'))
        self.assertEqual(response.data['phone_number'], '22334455')
        self.assertEqual(response.data['whatsapp_number'], '33445566')


class RegisterTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.data = {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password': PASSWORD,
            'first_name': 'Mohamed',
            'last_name': 'Salem',
            'phone_number': '22113344',
        }

    def register(self, **changes):
        return self.client.post(reverse('register'), {**self.data, **changes}, format='json')

    def test_valid_registration(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertTrue(User.objects.get(username='newuser').check_password(PASSWORD))
        self.assertNotIn('password', response.data)

    def test_phone_must_be_8_digits(self):
        response = self.register(phone_number='2211334')
        self.assertEqual(response.status_code, 400)
        self.assertIn('phone_number', response.data)

    def test_password_similar_to_username_is_refused_in_arabic(self):
        response = self.register(username='mohamedsalem', password='mohamedsalem1')
        self.assertEqual(response.status_code, 400)
        self.assertIn('password', response.data)
        self.assertTrue(any(ARABIC.search(str(m)) for m in response.data['password']))
        self.assertFalse(User.objects.filter(username='mohamedsalem').exists())

    def test_common_password_is_refused_in_arabic(self):
        response = self.register(password='password123')
        self.assertEqual(response.status_code, 400)
        self.assertTrue(any(ARABIC.search(str(m)) for m in response.data['password']))


class LoginTests(TestCase):
    def setUp(self):
        cache.clear()  # the throttle counts are kept in the cache
        self.client = APIClient()
        make_user('loginuser')

    def tearDown(self):
        cache.clear()

    def login(self, password=PASSWORD):
        return self.client.post(
            reverse('login'), {'username': 'loginuser', 'password': password}, format='json',
        )

    def test_login_returns_tokens(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_wrong_password(self):
        self.assertEqual(self.login('wrong-password').status_code, 401)

    def test_login_is_throttled_after_10_attempts(self):
        for _ in range(10):
            self.assertEqual(self.login('wrong-password').status_code, 401)
        self.assertEqual(self.login().status_code, 429)


class MeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = make_user('meuser')
        self.client.force_authenticate(self.user)

    def test_phone_must_be_8_digits(self):
        response = self.client.patch(reverse('me'), {'phone_number': '123'}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('phone_number', response.data)

    def test_empty_whatsapp_is_stored_as_null(self):
        for blank in ('', '   '):
            response = self.client.patch(reverse('me'), {'whatsapp_number': blank}, format='json')
            self.assertEqual(response.status_code, 200)
            self.user.refresh_from_db()
            self.assertIsNone(self.user.whatsapp_number)

    def test_phone_spaces_are_removed(self):
        response = self.client.patch(reverse('me'), {'phone_number': '22 11 33 44'}, format='json')
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone_number, '22113344')


class ChangePasswordTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = make_user('pwuser')

    def tearDown(self):
        cache.clear()

    def login(self, password=PASSWORD):
        response = self.client.post(
            reverse('login'), {'username': 'pwuser', 'password': password}, format='json',
        )
        self.assertEqual(response.status_code, 200)
        return response.data

    def change(self, old, new, access):
        return self.client.post(
            reverse('me-password'), {'old_password': old, 'new_password': new},
            format='json', HTTP_AUTHORIZATION=f'Bearer {access}',
        )

    def refresh(self, refresh_token):
        return self.client.post(reverse('token-refresh'), {'refresh': refresh_token}, format='json')

    def test_wrong_old_password(self):
        tokens = self.login()
        response = self.change('not-my-password', 'Another-pass-5432', tokens['access'])
        self.assertEqual(response.status_code, 400)
        self.assertIn('old_password', response.data)

    def test_same_password_is_refused(self):
        tokens = self.login()
        response = self.change(PASSWORD, PASSWORD, tokens['access'])
        self.assertEqual(response.status_code, 400)
        self.assertIn('new_password', response.data)

    def test_weak_new_password_is_refused_in_arabic(self):
        tokens = self.login()
        response = self.change(PASSWORD, '12345678', tokens['access'])
        self.assertEqual(response.status_code, 400)
        self.assertTrue(any(ARABIC.search(str(m)) for m in response.data['new_password']))

    def test_password_change_ends_all_sessions(self):
        phone_session = self.login()
        laptop_session = self.login()
        response = self.change(PASSWORD, 'Another-pass-5432', laptop_session['access'])
        self.assertEqual(response.status_code, 200)

        # Every refresh token issued before the change is now refused.
        self.assertEqual(self.refresh(phone_session['refresh']).status_code, 401)
        self.assertEqual(self.refresh(laptop_session['refresh']).status_code, 401)

        # Logging in with the new password works and gives a usable refresh token.
        new_session = self.login('Another-pass-5432')
        self.assertEqual(self.refresh(new_session['refresh']).status_code, 200)


class RatingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.seller = make_user('rseller')
        self.buyer = make_user('rbuyer')
        self.client.force_authenticate(self.buyer)

    def rate(self, seller, score=4):
        return self.client.post(
            reverse('rating-list'), {'seller_id': seller.pk, 'score': score, 'comment': 'جيد'}, format='json',
        )

    def test_rate_seller(self):
        self.assertEqual(self.rate(self.seller).status_code, 201)
        self.assertEqual(Rating.objects.get().reviewer_id, self.buyer)

    def test_self_rating_is_blocked(self):
        self.assertEqual(self.rate(self.buyer).status_code, 400)

    def test_duplicate_rating_is_blocked(self):
        self.rate(self.seller)
        self.assertEqual(self.rate(self.seller).status_code, 400)
        self.assertEqual(Rating.objects.count(), 1)

    def test_score_must_be_1_to_5(self):
        self.assertEqual(self.rate(self.seller, score=0).status_code, 400)
        self.assertEqual(self.rate(self.seller, score=6).status_code, 400)
        self.assertEqual(self.rate(self.seller, score=5).status_code, 201)

    def test_rating_requires_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.rate(self.seller).status_code, 401)
