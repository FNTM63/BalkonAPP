from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('project/<int:pk>/', views.project_detail, name='project_detail'),
    path('project/<int:pk>/add-log/', views.add_log, name='add_log'),
    path('project/<int:pk>/log/<int:log_pk>/review/', views.review_log, name='review_log'),
    path('project/<int:pk>/log/<int:log_pk>/edit/', views.edit_log, name='edit_log'),
]