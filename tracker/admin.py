from django.contrib import admin
from .models import *

@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'staff', 'contact_person', 'active')
    search_fields = ('name', 'city')

class StudentInline(admin.TabularInline):
    model = Student
    extra = 3


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    inlines = [StudentInline]
    list_display = ('name', 'school', 'teacher', 'grade', 'students')
    list_filter = ('school',)

@admin.register(Participation)
class ParticipationAdmin(admin.ModelAdmin):
    list_display = ('group', 'expo', 'stage', 'updated')
    list_filter = ('expo', 'stage')

admin.site.register([Teacher, Expo, Note])
