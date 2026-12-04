from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import User

# Banner sizes are only recommendations (desktop 1600x533 = 3:1, phone 800x600 = 4:3):
# any dimensions are accepted and the carousel crops the image to fill its frame.
# Only the file size is enforced, so a huge upload cannot slow the home page.
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 MB


class Promotion(models.Model):
    """A paid banner ("عرض مميز") on the home page. Created by staff only."""

    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name='promotions')
    image = models.ImageField(
        upload_to='promotion_banners/',
        help_text='الحجم الموصى به: 1600×533 بكسل (نسبة 3:1). أي مقاس آخر مقبول، لكن سيُقص ليملأ الإطار، '
                  'فابقِ النص المهم في الوسط، بعيدًا عن الحواف والزاوية السفلية.',
    )
    mobile_image = models.ImageField(
        upload_to='promotion_banners/', blank=True, null=True,
        help_text='اختياري. الحجم الموصى به: 800×600 بكسل (نسبة 4:3). أي مقاس آخر مقبول وسيُقص ليملأ الإطار. '
                  'وإن تُركت فارغة تُستخدم صورة الحاسوب.',
    )
    button_text = models.CharField(max_length=30, default='اكتشف')
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    is_active = models.BooleanField(default=False)
    position = models.PositiveIntegerField(default=0, help_text='الأصغر يظهر أولاً.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['position', '-created_at']
        verbose_name = 'عرض مميز'
        verbose_name_plural = 'عروض مميزة'

    def __str__(self):
        return f'عرض {self.seller.username} ({self.start_date:%Y-%m-%d} → {self.end_date:%Y-%m-%d})'

    def clean(self):
        errors = {}
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            errors['end_date'] = 'تاريخ النهاية يجب أن يكون بعد تاريخ البداية.'

        for field in ('image', 'mobile_image'):
            if _too_large(getattr(self, field)):
                errors[field] = 'حجم الصورة يجب ألا يتجاوز 5 ميغابايت.'

        if errors:
            raise ValidationError(errors)


def _too_large(file):
    """True for a newly uploaded file over the limit. Files already saved are not re-checked."""
    if not file or getattr(file, '_committed', True):
        return False
    return file.size > MAX_IMAGE_SIZE
