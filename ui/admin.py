from django.contrib import admin

# Register your models here.
from .models import Course, Student, Attendance

admin.site.register(Course)
admin.site.register(Student)
admin.site.register(Attendance)