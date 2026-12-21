from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import (
    EditMaterialFormSet,
    MaterialFormSet,
    WorkLogForm,
    WorkLogReviewForm,
)
from .models import Project, WorkLog, WorkLogPhoto, WorkLogReviewPhoto
from .utils import process_uploaded_image

MAX_REVIEW_PHOTOS = 5


def _get_user_projects(user):
    if user.is_superuser:
        return Project.objects.all()
    if user.groups.filter(name='Прорабы').exists():
        return Project.objects.filter(foreman=user)
    if user.groups.filter(name='Монтажники').exists():
        return Project.objects.filter(installers=user)
    if user.groups.filter(name='Заказчики').exists():
        return Project.objects.filter(customer=user)
    if user.groups.filter(name='Снабженцы').exists():
        return Project.objects.filter(supplier=user)
    return Project.objects.none()


def _can_add_log(user):
    return user.is_superuser or user.groups.filter(
        name__in=['Монтажники', 'Снабженцы']
    ).exists()


def _can_review_log(user):
    return user.is_superuser or user.groups.filter(name='Прорабы').exists()


def _can_edit_log(user, log):
    if user.is_superuser:
        return True
    return (
        _can_add_log(user)
        and log.user_id == user.id
        and log.review_status == 'pending'
    )


def _parse_id_list(values):
    return [int(val) for val in values if val.isdigit()]


@login_required
def dashboard(request):
    projects = _get_user_projects(request.user)

    if projects.exists():
        projects = projects.annotate(
            status_order=Case(
                When(status='in_progress', then=Value(1)),
                When(status='revision', then=Value(2)),
                When(status='review', then=Value(3)),
                When(status='completed', then=Value(4)),
                default=Value(5),
                output_field=IntegerField(),
            )
        ).order_by('status_order', '-start_date')

    return render(request, 'tracker/dashboard.html', {'projects': projects})


@login_required
def project_detail(request, pk):
    project = get_object_or_404(_get_user_projects(request.user), pk=pk)

    all_logs = project.logs
    filter_counts = all_logs.aggregate(
        total=Count('pk'),
        installation=Count('pk', filter=Q(action_type='installation')),
        delivery=Count('pk', filter=Q(action_type='delivery')),
        pending=Count(
            'pk',
            filter=Q(
                action_type__in=['installation', 'delivery'],
                review_status='pending',
            ),
        ),
        accepted=Count('pk', filter=Q(review_status='accepted')),
        rejected=Count('pk', filter=Q(review_status='rejected')),
    )

    active_filter = request.GET.get('filter', 'all')
    logs_qs = (
        all_logs
        .select_related('user', 'reviewed_by')
        .prefetch_related('photos', 'review_photos', 'materials__material')
        .order_by('-created_at')
    )

    if active_filter == 'installation':
        logs_qs = logs_qs.filter(action_type='installation')
    elif active_filter == 'delivery':
        logs_qs = logs_qs.filter(action_type='delivery')
    elif active_filter == 'pending':
        logs_qs = logs_qs.filter(
            action_type__in=['installation', 'delivery'],
            review_status='pending',
        )
    elif active_filter == 'accepted':
        logs_qs = logs_qs.filter(review_status='accepted')
    elif active_filter == 'rejected':
        logs_qs = logs_qs.filter(review_status='rejected')
    else:
        active_filter = 'all'

    logs = list(logs_qs)
    for log in logs:
        log.can_edit = _can_edit_log(request.user, log)

    return render(request, 'tracker/project_detail.html', {
        'project': project,
        'logs': logs,
        'active_filter': active_filter,
        'filter_counts': filter_counts,
        'can_add_log': _can_add_log(request.user),
        'can_review_log': _can_review_log(request.user),
        'max_review_photos': MAX_REVIEW_PHOTOS,
    })


@login_required
@require_POST
def review_log(request, pk, log_pk):
    project = get_object_or_404(_get_user_projects(request.user), pk=pk)

    if not _can_review_log(request.user):
        raise PermissionDenied

    log = get_object_or_404(WorkLog, pk=log_pk, project=project)
    form = WorkLogReviewForm(request.POST, instance=log)
    redirect_url = f"{reverse('project_detail', kwargs={'pk': project.pk})}#log-{log.pk}"

    if not form.is_valid():
        messages.error(request, 'Не удалось сохранить проверку. Проверьте выбранный статус.')
        return redirect(redirect_url)

    delete_ids = _parse_id_list(request.POST.getlist('delete_review_photo_ids'))
    photos_to_delete_qs = log.review_photos.filter(pk__in=delete_ids)

    photo_errors = []
    processed_photos = []
    for uploaded_file in request.FILES.getlist('review_images'):
        try:
            processed_photos.append(process_uploaded_image(uploaded_file))
        except ValueError as exc:
            photo_errors.append(str(exc))

    remaining_existing = log.review_photos.count() - photos_to_delete_qs.count()
    if remaining_existing + len(processed_photos) > MAX_REVIEW_PHOTOS:
        photo_errors.append(
            f'К проверке одной записи можно прикрепить не более {MAX_REVIEW_PHOTOS} фото.'
        )

    if photo_errors:
        messages.error(request, ' '.join(photo_errors))
        return redirect(redirect_url)

    files_to_delete = [
        (rp.image.storage, rp.image.name)
        for rp in photos_to_delete_qs
        if rp.image.name
    ]

    with transaction.atomic():
        updated_log = form.save(commit=False)
        updated_log.review_note = (updated_log.review_note or '').strip()

        has_review_photos = (remaining_existing + len(processed_photos)) > 0
        if updated_log.review_status == 'pending' and not updated_log.review_note and not has_review_photos:
            updated_log.reviewed_by = None
            updated_log.reviewed_at = None
        else:
            updated_log.reviewed_by = request.user
            updated_log.reviewed_at = timezone.now()

        updated_log.save()

        if files_to_delete:
            photos_to_delete_qs.delete()

        for photo in processed_photos:
            WorkLogReviewPhoto.objects.create(log=updated_log, image=photo)

    for storage, name in files_to_delete:
        storage.delete(name)

    messages.success(request, 'Статус этапа, примечание и фото сохранены.')
    return redirect(redirect_url)


@login_required
def add_log(request, pk):
    project = get_object_or_404(_get_user_projects(request.user), pk=pk)

    if not _can_add_log(request.user):
        raise PermissionDenied

    photo_errors = []

    if request.method == 'POST':
        form = WorkLogForm(request.POST, request.FILES, user=request.user)
        formset = MaterialFormSet(request.POST)

        processed_photos = []
        for uploaded_file in request.FILES.getlist('images'):
            try:
                processed_photos.append(process_uploaded_image(uploaded_file))
            except ValueError as exc:
                photo_errors.append(str(exc))

        if form.is_valid() and formset.is_valid() and not photo_errors:
            with transaction.atomic():
                log = form.save(commit=False)
                log.project = project
                log.user = request.user
                log.save()

                for photo in processed_photos:
                    WorkLogPhoto.objects.create(log=log, image=photo)

                formset.instance = log
                formset.save()

            return redirect(f"{reverse('project_detail', kwargs={'pk': project.pk})}#log-{log.pk}")
    else:
        form = WorkLogForm(user=request.user)
        formset = MaterialFormSet()

    return render(request, 'tracker/add_log.html', {
        'form': form,
        'formset': formset,
        'project': project,
        'photo_errors': photo_errors,
        'is_edit': False,
    })


@login_required
def edit_log(request, pk, log_pk):
    project = get_object_or_404(_get_user_projects(request.user), pk=pk)
    log = get_object_or_404(WorkLog, pk=log_pk, project=project)

    if not _can_edit_log(request.user, log):
        raise PermissionDenied

    photo_errors = []
    original_created_at = log.created_at

    if request.method == 'POST':
        form = WorkLogForm(request.POST, request.FILES, instance=log, user=request.user)
        formset = EditMaterialFormSet(request.POST, instance=log)

        delete_ids = _parse_id_list(request.POST.getlist('delete_photo_ids'))
        photos_to_delete_qs = log.photos.filter(pk__in=delete_ids)

        processed_photos = []
        for uploaded_file in request.FILES.getlist('images'):
            try:
                processed_photos.append(process_uploaded_image(uploaded_file))
            except ValueError as exc:
                photo_errors.append(str(exc))

        if form.is_valid() and formset.is_valid() and not photo_errors:
            files_to_delete = [
                (p.image.storage, p.image.name)
                for p in photos_to_delete_qs
                if p.image.name
            ]

            with transaction.atomic():
                updated_log = form.save(commit=False)
                updated_log.created_at = original_created_at
                updated_log.save()

                if files_to_delete:
                    photos_to_delete_qs.delete()

                for photo in processed_photos:
                    WorkLogPhoto.objects.create(log=updated_log, image=photo)

                formset.save()

            for storage, name in files_to_delete:
                storage.delete(name)

            messages.success(request, 'Запись обновлена.')
            return redirect(f"{reverse('project_detail', kwargs={'pk': project.pk})}#log-{log.pk}")
    else:
        form = WorkLogForm(instance=log, user=request.user)
        formset = EditMaterialFormSet(instance=log)

    return render(request, 'tracker/add_log.html', {
        'form': form,
        'formset': formset,
        'project': project,
        'photo_errors': photo_errors,
        'is_edit': True,
        'editing_log': log,
        'existing_photos': log.photos.all(),
    })