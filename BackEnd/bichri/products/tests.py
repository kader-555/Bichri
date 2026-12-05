import io
import os
import shutil
import tempfile
from datetime import timedelta
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import Rating, User
from promotions.models import Promotion
from .models import Category, City, Product, ProductImage

PASSWORD = 'Strong-pass-9876'


def image_file(name='photo.png', fmt='PNG', size=(40, 40), noise=False):
    """An in-memory image. noise=True gives a file that does not compress (for the size limit)."""
    if noise:
        image = Image.frombytes('RGB', size, os.urandom(size[0] * size[1] * 3))
    else:
        image = Image.new('RGB', size, (37, 255, 171))
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f'image/{fmt.lower()}')


class MediaTestCase(TestCase):
    """Every test gets its own throwaway MEDIA_ROOT: the real media/ is never touched."""

    def setUp(self):
        self.media_root = tempfile.mkdtemp(prefix='bichri-test-media-')
        override = override_settings(MEDIA_ROOT=self.media_root)
        override.enable()
        self.addCleanup(override.disable)
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)

        self.seller = User.objects.create_user(username='seller', password=PASSWORD)
        self.other = User.objects.create_user(username='other', password=PASSWORD)
        self.category = Category.objects.create(name='هواتف')
        self.city = City.objects.create(name='مدينة الاختبار')
        self.product = Product.objects.create(
            title='هاتف', price=1500, description='جيد', seller=self.seller,
            category=self.category, city=self.city,
        )
        self.client = APIClient()

    def media_path(self, name):
        return Path(self.media_root) / name


class ProtectTests(MediaTestCase):
    """Deleting a category or city must not silently delete products."""

    def test_category_with_products_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.category.delete()
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_city_with_products_cannot_be_deleted(self):
        with self.assertRaises(ProtectedError):
            self.city.delete()
        self.assertTrue(Product.objects.filter(pk=self.product.pk).exists())

    def test_parent_with_subcategories_cannot_be_deleted(self):
        parent = Category.objects.create(name='إلكترونيات')
        Category.objects.create(name='حواسيب', parent_id=parent)
        with self.assertRaises(ProtectedError):
            parent.delete()

    def test_unused_category_and_city_can_be_deleted(self):
        Category.objects.create(name='فارغة').delete()
        City.objects.create(name='مدينة فارغة').delete()


class PriceTests(MediaTestCase):
    def test_database_refuses_zero_or_negative_price(self):
        for price in (0, -5):
            with self.subTest(price=price), self.assertRaises(IntegrityError), transaction.atomic():
                Product.objects.create(title='x', price=price, description='x', seller=self.seller)

    def test_api_refuses_zero_price(self):
        self.client.force_authenticate(self.seller)
        response = self.client.post(reverse('product-list'), {
            'title': 'x', 'price': 0, 'description': 'x', 'is_available': True,
            'category_id': self.category.pk, 'city_id': self.city.pk,
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('price', response.data)


class ImageUploadTests(MediaTestCase):
    def upload(self, file, user=None):
        self.client.force_authenticate(user or self.seller)
        return self.client.post(
            reverse('product-image-add', args=[self.product.pk]),
            {'image': file, 'position': 0}, format='multipart',
        )

    def test_valid_image(self):
        for fmt, name in (('PNG', 'a.png'), ('JPEG', 'b.jpg'), ('WEBP', 'c.webp')):
            with self.subTest(fmt=fmt):
                response = self.upload(image_file(name, fmt))
                self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.product.images.count(), 3)

    def test_image_over_5_mb_is_refused(self):
        big = image_file('big.png', size=(1400, 1400), noise=True)
        self.assertGreater(big.size, 5 * 1024 * 1024)
        response = self.upload(big)
        self.assertEqual(response.status_code, 400)
        self.assertIn('image', response.data)

    def test_unsupported_format_is_refused(self):
        response = self.upload(image_file('anim.gif', 'GIF'))
        self.assertEqual(response.status_code, 400)
        self.assertIn('image', response.data)

    def test_not_an_image_is_refused(self):
        fake = SimpleUploadedFile('notes.png', b'not an image', content_type='image/png')
        self.assertEqual(self.upload(fake).status_code, 400)

    def test_ninth_image_is_refused(self):
        for i in range(8):
            ProductImage.objects.create(product=self.product, image=f'product_images/existing{i}.png', position=i)
        response = self.upload(image_file())
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.product.images.count(), 8)

    def test_only_the_seller_can_add_images(self):
        self.assertEqual(self.upload(image_file(), user=self.other).status_code, 403)
        self.assertEqual(self.product.images.count(), 0)

    def test_upload_requires_login(self):
        response = self.client.post(
            reverse('product-image-add', args=[self.product.pk]), {'image': image_file()}, format='multipart',
        )
        self.assertEqual(response.status_code, 401)


class FileCleanupTests(MediaTestCase):
    """Deleting a row removes its file from storage (after the transaction commits)."""

    def add_image(self, product=None):
        return ProductImage.objects.create(product=product or self.product, image=image_file(), position=0)

    def test_deleting_an_image_through_the_api_removes_the_file(self):
        image = self.add_image()
        path = self.media_path(image.image.name)
        self.assertTrue(path.exists())
        self.client.force_authenticate(self.seller)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(reverse('product-image-detail', args=[image.pk]))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(path.exists())

    def test_deleting_a_product_removes_its_image_files(self):
        paths = [self.media_path(self.add_image().image.name) for _ in range(2)]
        self.client.force_authenticate(self.seller)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(reverse('product-detail', args=[self.product.pk]))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(any(p.exists() for p in paths))

    def test_a_file_still_used_by_another_row_is_kept(self):
        image = self.add_image()
        other_product = Product.objects.create(title='y', price=5, description='y', seller=self.seller)
        ProductImage.objects.create(product=other_product, image=image.image.name, position=0)
        with self.captureOnCommitCallbacks(execute=True):
            image.delete()
        self.assertTrue(self.media_path(image.image.name).exists())

    def test_rolled_back_delete_keeps_the_file(self):
        image = self.add_image()
        path = self.media_path(image.image.name)
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            image.delete()
        # The transaction never committed: the callback did not run, the file is still there.
        self.assertEqual(len(callbacks), 1)
        self.assertTrue(path.exists())

    def promotion(self):
        now = timezone.now()
        return Promotion.objects.create(
            seller=self.seller, image=image_file('banner.png'),
            start_date=now, end_date=now + timedelta(days=1),
        )

    def test_deleting_a_promotion_removes_its_banner(self):
        promo = self.promotion()
        path = self.media_path(promo.image.name)
        with self.captureOnCommitCallbacks(execute=True):
            promo.delete()
        self.assertFalse(path.exists())

    def test_replacing_a_promotion_banner_removes_the_old_file(self):
        promo = self.promotion()
        old_path = self.media_path(promo.image.name)
        promo.image = image_file('new-banner.png')
        with self.captureOnCommitCallbacks(execute=True):
            promo.save()
        self.assertFalse(old_path.exists())
        self.assertTrue(self.media_path(promo.image.name).exists())

    def test_deleting_a_user_removes_the_avatar(self):
        self.other.image = image_file('me.png')
        self.other.save()
        path = self.media_path(self.other.image.name)
        with self.captureOnCommitCallbacks(execute=True):
            self.other.delete()
        self.assertFalse(path.exists())


class CleanupMediaCommandTests(MediaTestCase):
    def setUp(self):
        super().setUp()
        self.used = ProductImage.objects.create(product=self.product, image=image_file(), position=0)
        self.orphan = self.media_path('product_images/left-behind.png')
        self.orphan.write_bytes(b'old file')

    def run_command(self, *args):
        out = io.StringIO()
        call_command('cleanup_media', *args, stdout=out)
        return out.getvalue()

    def test_dry_run_lists_orphans_and_deletes_nothing(self):
        output = self.run_command()
        self.assertIn('product_images/left-behind.png', output)
        self.assertNotIn(self.used.image.name, output)
        self.assertTrue(self.orphan.exists())

    def test_delete_removes_only_orphans(self):
        self.run_command('--delete')
        self.assertFalse(self.orphan.exists())
        self.assertTrue(self.media_path(self.used.image.name).exists())


class CleanupTestCategoriesCommandTests(TestCase):
    def setUp(self):
        self.seller = User.objects.create_user(username='s', password=PASSWORD)
        self.target, _ = Category.objects.get_or_create(name='الهواتف والأجهزة اللوحية', parent_id=None)
        self.test_category = Category.objects.create(name='Phones')
        self.product = Product.objects.create(
            title='p', price=10, description='d', seller=self.seller, category=self.test_category,
        )

    def test_dry_run_changes_nothing(self):
        call_command('cleanup_test_categories', '--dry-run', stdout=io.StringIO())
        self.product.refresh_from_db()
        self.assertEqual(self.product.category, self.test_category)
        self.assertTrue(Category.objects.filter(pk=self.test_category.pk).exists())

    def test_run_moves_products_then_deletes_the_test_category(self):
        call_command('cleanup_test_categories', stdout=io.StringIO())
        self.product.refresh_from_db()
        self.assertEqual(self.product.category, self.target)
        self.assertFalse(Category.objects.filter(pk=self.test_category.pk).exists())


class ProductApiTestBase(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.seller = User.objects.create_user(username='seller', password=PASSWORD)
        self.buyer = User.objects.create_user(username='buyer', password=PASSWORD)
        self.parent = Category.objects.create(name='إلكترونيات')
        self.child = Category.objects.create(name='هواتف', parent_id=self.parent)
        self.other_category = Category.objects.create(name='سيارات')
        self.city = City.objects.create(name='نواكشوط-اختبار')
        self.other_city = City.objects.create(name='نواذيبو-اختبار')

    def product(self, **kwargs):
        data = {'title': 'منتج', 'price': 100, 'description': 'وصف', 'seller': self.seller,
                'category': self.child, 'city': self.city}
        data.update(kwargs)
        return Product.objects.create(**data)

    def ids(self, url, params=None):
        response = self.client.get(url, params or {})
        self.assertEqual(response.status_code, 200)
        return [p['id'] for p in response.data['results']]


class ProductListTests(ProductApiTestBase):
    def test_paginated_shape(self):
        for _ in range(3):
            self.product()
        response = self.client.get(reverse('product-list'), {'page_size': 2})
        self.assertEqual(set(response.data), {'count', 'next', 'previous', 'results'})
        self.assertEqual(response.data['count'], 3)
        self.assertEqual(len(response.data['results']), 2)
        self.assertIsNotNone(response.data['next'])

    def test_page_size_is_capped_at_100(self):
        Product.objects.bulk_create(
            Product(title=f'p{i}', price=1, description='d', seller=self.seller) for i in range(105)
        )
        response = self.client.get(reverse('product-list'), {'page_size': 500})
        self.assertEqual(len(response.data['results']), 100)

    def test_category_filter_includes_subcategories(self):
        in_child = self.product(category=self.child)
        in_parent = self.product(category=self.parent)
        self.product(category=self.other_category)
        ids = self.ids(reverse('product-list'), {'category': self.parent.pk})
        self.assertCountEqual(ids, [in_child.pk, in_parent.pk])

    def test_is_available_filter(self):
        available = self.product(is_available=True)
        self.product(is_available=False)
        self.assertEqual(self.ids(reverse('product-list'), {'is_available': 'true'}), [available.pk])

    def test_price_range_filter(self):
        self.product(price=50)
        mid = self.product(price=150)
        self.product(price=500)
        self.assertEqual(self.ids(reverse('product-list'), {'min_price': 100, 'max_price': 200}), [mid.pk])

    def test_ordering(self):
        cheap, dear = self.product(price=10), self.product(price=900)
        self.assertEqual(self.ids(reverse('product-list'), {'ordering': 'price'}), [cheap.pk, dear.pk])
        self.assertEqual(self.ids(reverse('product-list'), {'ordering': '-price'}), [dear.pk, cheap.pk])
        # Default: newest (highest id) first.
        self.assertEqual(self.ids(reverse('product-list')), [dear.pk, cheap.pk])

    def test_price_range_endpoint(self):
        self.product(price='10.40')
        self.product(price='99.20')
        response = self.client.get(reverse('product-price-range'))
        self.assertEqual(response.data, {'min': 10, 'max': 100})


class CategoryAndCityEndpointTests(ProductApiTestBase):
    """/products/category/<id>/ and /products/city/<id>/ behave like /products/list/."""

    def test_category_endpoint_is_paginated_and_includes_subcategories(self):
        in_child = self.product(category=self.child)
        self.product(category=self.other_category)
        response = self.client.get(reverse('product-list-by-category', args=[self.parent.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {'count', 'next', 'previous', 'results'})
        self.assertEqual([p['id'] for p in response.data['results']], [in_child.pk])
        self.assertIn('likes_count', response.data['results'][0])
        self.assertIn('is_liked', response.data['results'][0])

    def test_category_endpoint_filters_and_orders(self):
        a = self.product(price=300)
        b = self.product(price=20)
        self.product(is_available=False)
        url = reverse('product-list-by-category', args=[self.child.pk])
        self.assertEqual(self.ids(url, {'is_available': 'true', 'ordering': 'price'}), [b.pk, a.pk])

    def test_city_endpoint_is_paginated_and_filtered(self):
        here = self.product(city=self.city)
        self.product(city=self.other_city)
        self.product(city=self.city, is_available=False)
        url = reverse('product-list-by-city', args=[self.city.pk])
        response = self.client.get(url, {'is_available': 'true'})
        self.assertEqual(set(response.data), {'count', 'next', 'previous', 'results'})
        self.assertEqual([p['id'] for p in response.data['results']], [here.pk])


class QueryCountTests(ProductApiTestBase):
    """The product list runs a fixed number of queries, whatever the number of products."""

    def make_products(self, count):
        reviewers = [User.objects.create_user(username=f'r{count}-{i}', password=PASSWORD) for i in range(3)]
        for i in range(count):
            seller = User.objects.create_user(username=f's{count}-{i}', password=PASSWORD)
            for reviewer in reviewers:
                Rating.objects.create(reviewer_id=reviewer, seller_id=seller, score=4)
            product = self.product(seller=seller)
            ProductImage.objects.create(product=product, image=f'product_images/p{i}.png', position=0)

    def count_queries(self, url, user=None):
        self.client.force_authenticate(user)
        with CaptureQueriesContext(connection) as ctx:
            response = self.client.get(url, {'page_size': 50})
        self.assertEqual(response.status_code, 200)
        return len(ctx.captured_queries)

    def test_list_query_count_does_not_grow_with_products(self):
        self.make_products(5)
        small = self.count_queries(reverse('product-list'))
        self.make_products(15)  # 20 products now
        large = self.count_queries(reverse('product-list'))
        self.assertEqual(small, large)
        self.assertLessEqual(large, 8)

    def test_logged_in_list_query_count_does_not_grow(self):
        self.make_products(5)
        small = self.count_queries(reverse('product-list'), self.buyer)
        self.make_products(15)
        large = self.count_queries(reverse('product-list'), self.buyer)
        self.assertEqual(small, large)

    def test_category_and_city_endpoints_do_not_grow(self):
        self.make_products(5)
        urls = [reverse('product-list-by-category', args=[self.child.pk]),
                reverse('product-list-by-city', args=[self.city.pk])]
        small = [self.count_queries(u) for u in urls]
        self.make_products(15)
        self.assertEqual([self.count_queries(u) for u in urls], small)


class ProductSellerBlockTests(ProductApiTestBase):
    def test_seller_block_is_light_and_has_rating_totals(self):
        for i, score in enumerate((5, 4)):
            reviewer = User.objects.create_user(username=f'rv{i}', password=PASSWORD)
            Rating.objects.create(reviewer_id=reviewer, seller_id=self.seller, score=score)
        product = self.product()
        seller = self.client.get(reverse('product-detail', args=[product.pk])).data['seller']
        self.assertNotIn('ratings_given', seller)
        self.assertEqual(len(seller['ratings_received']), 2)
        self.assertEqual(seller['ratings_count'], 2)
        self.assertEqual(seller['ratings_average'], 4.5)

    def test_seller_without_ratings(self):
        seller = self.client.get(reverse('product-detail', args=[self.product().pk])).data['seller']
        self.assertEqual(seller['ratings_count'], 0)
        self.assertIsNone(seller['ratings_average'])


class ProductWriteAndLikeTests(ProductApiTestBase):
    def payload(self, **changes):
        data = {'title': 'جديد', 'price': 250, 'description': 'وصف', 'is_available': True,
                'category_id': self.child.pk, 'city_id': self.city.pk}
        data.update(changes)
        return data

    def test_create_requires_login(self):
        response = self.client.post(reverse('product-list'), self.payload(), format='json')
        self.assertEqual(response.status_code, 401)

    def test_create_sets_the_seller(self):
        self.client.force_authenticate(self.buyer)
        response = self.client.post(reverse('product-list'), self.payload(), format='json')
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Product.objects.get(pk=response.data['id']).seller, self.buyer)

    def test_only_the_seller_can_edit_or_delete(self):
        product = self.product()
        url = reverse('product-detail', args=[product.pk])
        self.client.force_authenticate(self.buyer)
        self.assertEqual(self.client.patch(url, {'price': 1}, format='json').status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.patch(url, {'price': 75}, format='json').status_code, 200)
        self.assertEqual(self.client.delete(url).status_code, 204)

    def test_self_like_is_blocked(self):
        product = self.product()
        self.client.force_authenticate(self.seller)
        self.assertEqual(self.client.post(reverse('product-like', args=[product.pk])).status_code, 400)

    def test_like_and_unlike_are_idempotent(self):
        product = self.product()
        url = reverse('product-like', args=[product.pk])
        self.client.force_authenticate(self.buyer)
        for _ in range(2):
            response = self.client.post(url)
            self.assertEqual(response.data, {'is_liked': True, 'likes_count': 1})
        for _ in range(2):
            response = self.client.delete(url)
            self.assertEqual(response.data, {'is_liked': False, 'likes_count': 0})
