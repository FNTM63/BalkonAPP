from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.db.models import Case, When, Value, IntegerField
from .models import Project, WorkLog, WorkLogPhoto
from .forms import WorkLogForm, MaterialFormSet


@login_required
def dashboard(request):
    if request.user.is_superuser:
        projects = Project.objects.all()
    elif request.user.groups.filter(name='Прорабы').exists():
        projects = Project.objects.filter(foreman=request.user)
    elif request.user.groups.filter(name='Монтажники').exists():
        projects = Project.objects.filter(installers=request.user)
    elif request.user.groups.filter(name='Заказчики').exists():
        projects = Project.objects.filter(customer=request.user)
    elif request.user.groups.filter(name='Снабженцы').exists():
        projects = Project.objects.filter(supplier=request.user)
    else:
        projects = Project.objects.none()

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
    project = get_object_or_404(Project, pk=pk)
    logs = project.logs.prefetch_related('photos', 'materials__material').order_by('-created_at')
    return render(request, 'tracker/project_detail.html', {'project': project, 'logs': logs})


@login_required
def add_log(request, pk):
    project = get_object_or_404(Project, pk=pk)

    if request.method == 'POST':
        form = WorkLogForm(request.POST, request.FILES, user=request.user)
        formset = MaterialFormSet(request.POST)

        if form.is_valid() and formset.is_valid():
            log = form.save(commit=False)
            log.project = project
            log.user = request.user
            log.save()

            photo_objects = [WorkLogPhoto(log=log, image=file) for file in request.FILES.getlist('images')]
            if photo_objects:
                WorkLogPhoto.objects.bulk_create(photo_objects)

            formset.instance = log
            formset.save()

            return redirect('project_detail', pk=project.pk)
        else:
            print("=== ОШИБКА СОХРАНЕНИЯ ===")
            print("Ошибки основной формы:", form.errors)
            print("Ошибки формсета материалов:", formset.errors)
            print("=========================")
    else:
        form = WorkLogForm(user=request.user)
        formset = MaterialFormSet()

    return render(request, 'tracker/add_log.html', {'form': form, 'formset': formset, 'project': project})