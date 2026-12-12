from django.contrib.auth import views as auth
from django.urls import path
from . import views

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('schools/', views.schools, name='schools'),
    path('schools/<int:pk>/', views.school_detail, name='school'),
    path('groups/<int:pk>/', views.group_detail, name='group'),
    path('students/<int:pk>/remove/', views.student_remove, name='student_remove'),
    path('teams/', views.teams, name='teams'),
    path('teams/new/', views.team_create, name='team_create'),
    path('groups/<int:pk>/edit/', views.group_edit, name='group_edit'),
    path('analysis/', views.analysis, name='analysis'),
    path('analysis/export/', views.analysis_export, name='analysis_export'),
    path('report/', views.report, name='report'),
    path('schools/<int:pk>/update/', views.school_update, name='school_update'),
    path('expos/', views.expos, name='expos'),
    path('expos/<int:pk>/', views.expo_detail, name='expo'),
    path('entries/<int:pk>/', views.entry, name='entry'),
    path('login/', auth.LoginView.as_view(), name='login'),
    path('logout/', auth.LogoutView.as_view(), name='logout'),
]
