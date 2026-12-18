from django.contrib import admin
from .models import Project, Material, WorkLog, WorkLogPhoto, WorkLogMaterial

admin.site.register(Project)
admin.site.register(Material)
admin.site.register(WorkLog)
admin.site.register(WorkLogPhoto)
admin.site.register(WorkLogMaterial)