from django import forms
from django.forms import ModelForm
from .models import Course, Student

class EnrollExistingStudentForm(forms.Form):
    existing_student = forms.ModelChoiceField(
        queryset=Student.objects.none(),
        required=True,
        empty_label="— select student —",
        label="Choose existing student",
        widget=forms.Select(attrs={"class":"form-control text-center"})
    )
class CreateAndEnrollStudentForm(forms.Form):
    new_roll_no = forms.IntegerField(
        required=True,
        label="Roll no",
        widget=forms.NumberInput(attrs={"class":"form-control", "placeholder":"Roll No"})
    )
    new_name = forms.CharField(
        required=True,
        label="Name",
        widget=forms.TextInput(attrs={"class":"form-control", "placeholder":"Full name"})
    )

class AddNewCourse(ModelForm):
    class Meta:
        model = Course
        fields = ['code', 'name', 'year', 'semester']
        widgets = {
            'code': forms.TextInput(attrs={"class":"form-control", "name":"code"}),
            'name': forms.TextInput(attrs={"class":"form-control", "name":"name"}),
            'year': forms.NumberInput(attrs={"class":"form-control", "name":"year"}),
            'semester': forms.NumberInput(attrs={"class":"form-control", "name":"semester"})
        }