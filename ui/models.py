from django.db import models
from django.contrib.auth.models import User
# Create your models here.

class Student(models.Model):
    roll_no = models.PositiveSmallIntegerField(unique=False)
    name = models.CharField(max_length=100)

    def __str__(self) -> str:
        return f"{self.roll_no} - {self.name}"
    

class Course(models.Model):
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=50)
    students = models.ManyToManyField('Student', related_name='courses', blank=True)
    semester = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()
    teacher = models.ForeignKey(User,on_delete=models.CASCADE, related_name="courses")
    
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["teacher","code"], name="unique_course_per_user")
        ]
    @property
    def student_count(self):
        return self.students.count()

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"
    
class Attendance(models.Model):
    CHOICES = [('P','Present'), ('A','Absent')]

    student = models.ForeignKey('Student', on_delete=models.CASCADE, related_name='attendance_record')
    course  = models.ForeignKey('Course', on_delete=models.CASCADE, related_name='attendance_record')
    date    = models.DateField()
    session = models.PositiveSmallIntegerField(default=1)   # session/period number
    status  = models.CharField(max_length=1, choices=CHOICES, default='A')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['student','course','date','session'],
                                   name='unique_attendance_per_day_session')
        ]

    def __str__(self):
        return f"{self.student} - {self.date} (s{self.session}) - {self.course} - {self.get_status_display()}"
