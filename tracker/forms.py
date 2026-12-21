from decimal import Decimal
from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory
from django.utils import timezone
from .models import WorkLog, WorkLogMaterial


class WorkLogMaterialForm(forms.ModelForm):
    class Meta:
        model = WorkLogMaterial
        fields = ['material', 'quantity']
        widgets = {
            'material': forms.Select(attrs={'class': 'form-select form-select-sm'}),
            'quantity': forms.NumberInput(attrs={
                'class': 'form-control form-control-sm',
                'placeholder': 'Кол-во',
                'min': '0.01',
                'step': '0.01',
            }),
        }

    def clean_quantity(self):
        quantity = self.cleaned_data.get('quantity')
        if quantity is not None and quantity <= Decimal('0'):
            raise ValidationError('Количество должно быть больше нуля.')
        return quantity


MaterialFormSet = inlineformset_factory(
    WorkLog,
    WorkLogMaterial,
    form=WorkLogMaterialForm,
    fields=['material', 'quantity'],
    extra=1,
    can_delete=False,
)

EditMaterialFormSet = inlineformset_factory(
    WorkLog,
    WorkLogMaterial,
    form=WorkLogMaterialForm,
    fields=['material', 'quantity'],
    extra=0,
    can_delete=True,
)

class WorkLogForm(forms.ModelForm):
    class Meta:
        model = WorkLog
        fields = ['action_type', 'description', 'created_at']
        widgets = {
            'action_type': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'created_at': forms.DateTimeInput(
                attrs={'class': 'form-control', 'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M'
            ),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.fields['created_at'].required = False

        if user:
            if user.groups.filter(name='Монтажники').exists():
                self.fields['action_type'].choices = [('installation', 'Монтажные работы')]
                self.fields['action_type'].initial = 'installation'
                self.fields['action_type'].widget = forms.HiddenInput()

            elif user.groups.filter(name='Снабженцы').exists():
                self.fields['action_type'].choices = [('delivery', 'Доставка материалов')]
                self.fields['action_type'].initial = 'delivery'
                self.fields['action_type'].widget = forms.HiddenInput()

            elif user.groups.filter(name='Прорабы').exists():
                self.fields['action_type'].choices = [
                    ('inspection', 'Приемка этапа (Прораб)'),
                    ('defect', 'Замечание/Доработка (Прораб)'),
                ]

    def clean_created_at(self):
        return self.cleaned_data.get('created_at') or timezone.now()

class WorkLogReviewForm(forms.ModelForm):
    class Meta:
        model = WorkLog
        fields = ['review_status', 'review_note']
        widgets = {
            'review_note': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Комментарий по этапу или замечания...',
            }),
        }