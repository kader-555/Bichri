import io
import os
import shutil
import tempfile
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import User
from .models import Promotion

# Uploaded files go to a throwaway folder, never to the real media/.
TEMP_MEDIA = tempfile.mkdtemp(prefix='bichri-test-media-')


def make_image(width, height, name='banner.png', noise=False):
    """An in-memory PNG. noise=True makes a file that does not compress (to test the size limit)."""
    if noise:
        image = Image.frombytes('RGB', (width, height), os.urandom(width * height * 3))
    else:
        image = Image.new('RGB', (width, height), (49, 60, 107))
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class PromotionTestBase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.seller = User.objects.create_user(
            username='seller1', password='x-pass-12345', first_name='Sidi', last_name='Ahmed',
            phone_number='22334455', whatsapp_number='33445566',
        )
        self.now = timezone.now()

    def promo(self, **kwargs):
        data = {
            'seller': self.seller,
            'image': make_image(1600, 533),
            'start_date': self.now - timedelta(days=1),
            'end_date': self.now + timedelta(days=1),
            'is_active': True,
        }
        data.update(kwargs)
        return Promotion.objects.create(**data)


class PromotionApiTests(PromotionTestBase):
    url = reverse('promotion-list')

    def get_ids(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        return [item['id'] for item in response.json()]

    def test_only_slides_inside_date_window(self):
        current = self.promo()
        self.promo(start_date=self.now + timedelta(days=1), end_date=self.now + timedelta(days=5))  # future
        self.promo(start_date=self.now - timedelta(days=5), end_date=self.now - timedelta(minutes=1))  # ended
        self.assertEqual(self.get_ids(), [current.id])

    def test_inactive_slide_past_its_end_date_hidden(self):
        shown = self.promo()
        self.promo(
            is_active=False,
            start_date=self.now - timedelta(days=10), end_date=self.now - timedelta(days=1),
        )
        self.assertEqual(self.get_ids(), [shown.id])

    def test_inactive_slides_hidden(self):
        shown = self.promo()
        self.promo(is_active=False)
        self.assertEqual(self.get_ids(), [shown.id])

    def test_ordering_by_position_then_newest(self):
        old_first = self.promo(position=0)
        new_first = self.promo(position=0)
        second = self.promo(position=1)
        # Make the creation order explicit (fast clocks can give equal timestamps).
        Promotion.objects.filter(pk=old_first.pk).update(created_at=self.now - timedelta(hours=2))
        Promotion.objects.filter(pk=new_first.pk).update(created_at=self.now - timedelta(hours=1))
        self.assertEqual(self.get_ids(), [new_first.id, old_first.id, second.id])

    def test_response_shape_without_phone_numbers(self):
        self.promo(mobile_image=make_image(800, 600, 'mobile.png'), button_text='تسوّق الآن')
        data = self.client.get(self.url).json()
        self.assertIsInstance(data, list)  # not wrapped by pagination
        slide = data[0]
        self.assertEqual(set(slide), {'id', 'image', 'mobile_image', 'button_text', 'seller'})
        self.assertEqual(
            set(slide['seller']), {'id', 'username', 'first_name', 'last_name', 'image'}
        )
        self.assertNotIn('22334455', str(data))
        self.assertNotIn('33445566', str(data))
        self.assertTrue(slide['image'].startswith('http://testserver/media/promotion_banners/'))
        self.assertTrue(slide['mobile_image'].startswith('http://testserver/media/'))
        self.assertEqual(slide['button_text'], 'تسوّق الآن')

    def test_default_button_text_and_empty_mobile_image(self):
        self.promo()
        slide = self.client.get(self.url).json()[0]
        self.assertEqual(slide['button_text'], 'اكتشف')
        self.assertIsNone(slide['mobile_image'])

    def test_public_even_with_invalid_token(self):
        self.promo()
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION='Bearer expired.or.invalid')
        self.assertEqual(client.get(self.url).status_code, 200)

    def test_read_only(self):
        self.assertEqual(self.client.post(self.url, {}).status_code, 405)


class PromotionValidationTests(PromotionTestBase):
    def build(self, **kwargs):
        data = {
            'seller': self.seller,
            'image': make_image(1600, 533),
            'start_date': self.now,
            'end_date': self.now + timedelta(days=7),
        }
        data.update(kwargs)
        return Promotion(**data)

    def errors_of(self, promotion):
        with self.assertRaises(ValidationError) as ctx:
            promotion.full_clean()
        return ctx.exception.message_dict

    def test_valid_banner_passes(self):
        self.build(mobile_image=make_image(800, 600, 'm.png')).full_clean()

    def test_any_dimensions_accepted(self):
        """Sizes are only recommendations: odd dimensions pass for both fields."""
        for width, height in ((1000, 1000), (3000, 500)):
            with self.subTest(size=f'{width}x{height}'):
                self.build(
                    image=make_image(width, height),
                    mobile_image=make_image(width, height, 'm.png'),
                ).full_clean()

    def test_end_date_must_be_after_start(self):
        errors = self.errors_of(self.build(end_date=self.now - timedelta(hours=1)))
        self.assertIn('end_date', errors)
        errors = self.errors_of(self.build(end_date=self.now))
        self.assertIn('end_date', errors)

    def test_odd_size_with_bad_dates_only_reports_end_date(self):
        errors = self.errors_of(self.build(
            image=make_image(3000, 500),
            mobile_image=make_image(1000, 1000, 'm.png'),
            end_date=self.now - timedelta(days=1),
        ))
        self.assertEqual(set(errors), {'end_date'})

    def test_image_too_large(self):
        for field in ('image', 'mobile_image'):
            with self.subTest(field=field):
                big = make_image(1500, 1500, f'{field}.png', noise=True)
                self.assertGreater(big.size, 5 * 1024 * 1024)
                errors = self.errors_of(self.build(**{field: big}))
                self.assertEqual(errors[field], ['حجم الصورة يجب ألا يتجاوز 5 ميغابايت.'])

    def test_saved_image_not_rechecked(self):
        """Toggling is_active on an existing slide must not re-open and re-validate its file."""
        promotion = self.promo()
        promotion.is_active = False
        promotion.full_clean()
