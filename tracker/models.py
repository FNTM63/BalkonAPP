from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
from decimal import Decimal
from django.core.validators import FileExtensionValidator, MinValueValidator


class Project(models.Model):
    STATUS_CHOICES = [
        ('in_progress', 'В работе'),
        ('revision', 'На доработке'),
        ('review', 'На проверке'),
        ('completed', 'Завершен'),
    ]

    address = models.CharField('Адрес объекта', max_length=255)
    status = models.CharField('Статус', max_length=20, choices=STATUS_CHOICES, default='in_progress')
    start_date = models.DateField('Дата начала', default=timezone.now)

    foreman = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='foreman_projects', verbose_name='Прораб')
    installers = models.ManyToManyField(User, blank=True, related_name='installer_projects', verbose_name='Монтажники')
    customer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='customer_projects', verbose_name='Заказчик')
    supplier = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='supplier_projects', verbose_name='Снабженец')

    def __str__(self):
        return self.address

    class Meta:
        verbose_name = 'Проект'
        verbose_name_plural = 'Проекты'


class Material(models.Model):
    name = models.CharField('Название материала', max_length=200)
    unit = models.CharField('Ед. изм.', max_length=20, default='шт.')

    def __str__(self):
        return f"{self.name} ({self.unit})"

    class Meta:
        verbose_name = 'Материал'
        verbose_name_plural = 'Материалы'


class WorkLog(models.Model):
    ACTION_CHOICES = [
        ('installation', 'Монтажные работы'),
        ('delivery', 'Доставка материалов'),
        ('inspection', 'Приемка этапа (Прораб)'),
        ('defect', 'Замечание/Доработка (Прораб)'),
    ]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='logs', verbose_name='Проект')
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name='Автор')
    action_type = models.CharField('Тип работ', max_length=20, choices=ACTION_CHOICES)
    description = models.TextField('Описание')
    created_at = models.DateTimeField('Дата и время', default=timezone.now, blank=True)
   
    REVIEW_STATUS_CHOICES = [
        ('pending', 'На проверке'),
        ('accepted', 'Сдано'),
        ('rejected', 'Не сдано'),
    ]
    review_status = models.CharField(
        'Статус этапа',
        max_length=20,
        choices=REVIEW_STATUS_CHOICES,
        default='pending',
    )
    review_note = models.TextField('Примечание прораба', blank=True, default='')
    reviewed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_logs',
        verbose_name='Проверил',
    )
    reviewed_at = models.DateTimeField('Дата проверки', null=True, blank=True)

    def __str__(self):
        return f"{self.project.address} — {self.get_action_type_display()}"

    class Meta:
        verbose_name = 'Запись журнала'
        verbose_name_plural = 'Записи журнала'


class WorkLogPhoto(models.Model):
    log = models.ForeignKey(WorkLog, on_delete=models.CASCADE, related_name='photos', verbose_name='Запись')
    image = models.ImageField(
        'Фотография',
        upload_to='work_logs/',
        validators=[
                FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp'])
        ],
)

    class Meta:
        verbose_name = 'Фотография'
        verbose_name_plural = 'Фотографии'


class WorkLogMaterial(models.Model):
    log = models.ForeignKey(WorkLog, on_delete=models.CASCADE, related_name='materials', verbose_name='Запись')
    material = models.ForeignKey(Material, on_delete=models.CASCADE, verbose_name='Материал')
    quantity = models.DecimalField(
        'Количество',
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
)
    class Meta:
        verbose_name = 'Использованный материал'
        verbose_name_plural = 'Использованные материалы'

class WorkLogReviewPhoto(models.Model):
    log = models.ForeignKey(
        WorkLog,
        on_delete=models.CASCADE,
        related_name='review_photos',
        verbose_name='Запись',
    )
    image = models.ImageField(
        'Фотография проверки',
        upload_to='review_photos/',
        validators=[
            FileExtensionValidator(allowed_extensions=['jpg', 'jpeg', 'png', 'webp'])
        ],
    )
    uploaded_at = models.DateTimeField('Дата загрузки', default=timezone.now)

    class Meta:
        verbose_name = 'Фото проверки'
        verbose_name_plural = 'Фото проверки'
        ordering = ['uploaded_at', 'pk']