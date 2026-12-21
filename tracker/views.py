from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Case, IntegerField, Value, When
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import MaterialFormSet, WorkLogForm, WorkLogReviewForm
from .models import Project, WorkLog, WorkLogPhoto
from .utils import process_uploaded_image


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
        name__in=['Прорабы', 'Монтажники', 'Снабженцы']
    ).exists()


def _can_review_log(user):
    return user.is_superuser or user.groups.filter(name='Прорабы').exists()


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
    logs = (
        project.logs
        .select_related('user', 'reviewed_by')
        .prefetch_related('photos', 'materials__material')
        .order_by('-created_at')
    )
    return render(request, 'tracker/project_detail.html', {
        'project': project,
        'logs': logs,
        'can_add_log': _can_add_log(request.user),
        'can_review_log': _can_review_log(request.user),
    })


@login_required
@require_POST
def review_log(request, pk, log_pk):
    project = get_object_or_404(_get_user_projects(request.user), pk=pk)

    if not _can_review_log(request.user):
        raise PermissionDenied

    log = get_object_or_404(WorkLog, pk=log_pk, project=project)
    form = WorkLogReviewForm(request.POST, instance=log)

    if form.is_valid():
        updated_log = form.save(commit=False)
        updated_log.review_note = (updated_log.review_note or '').strip()

        if updated_log.review_status == 'pending' and not updated_log.review_note:
            updated_log.reviewed_by = None
            updated_log.reviewed_at = None
        else:
            updated_log.reviewed_by = request.user
            updated_log.reviewed_at = timezone.now()

        updated_log.save()
        messages.success(request, 'Статус этапа и примечание сохранены.')
    else:
        messages.error(request, 'Не удалось сохранить проверку. Проверьте выбранный статус.')

    return redirect(f"{reverse('project_detail', kwargs={'pk': project.pk})}#log-{log.pk}")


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

            return redirect('project_detail', pk=project.pk)
    else:
        form = WorkLogForm(user=request.user)
        formset = MaterialFormSet()

    return render(request, 'tracker/add_log.html', {
        'form': form,
        'formset': formset,
        'project': project,
        'photo_errors': photo_errors,
    })