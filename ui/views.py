from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from .models import Course, Student, Attendance
from .forms import AddNewCourse, EnrollExistingStudentForm, CreateAndEnrollStudentForm

from django.db.models import Count, Q, Max
from django.db import transaction
from django.utils import timezone
from datetime import datetime

@login_required
def home(request):
    # show courses only for the logged-in teacher
    courses = Course.objects.filter(teacher=request.user)
    if request.method == 'POST':
        form = AddNewCourse(request.POST)
        if form.is_valid():
            new_course = form.save(commit=False)
            new_course.teacher = request.user
            new_course.save()
            messages.success(request, f"Course {new_course} created.")
            return redirect("home")
    else:
        form = AddNewCourse()
    return render(request, "ui/home.html", {"courses": courses, "form": form})


@login_required
def course_detail(request, course_id):
    """
    Show course + students and allow adding a student (either existing or new).
    The 'existing_student' dropdown lists only students NOT already enrolled.
    """
    course = get_object_or_404(Course, id=course_id, teacher=request.user)
    students = course.students.all().order_by('roll_no')

    # 1) compute total unique sessions for this course (distinct date+session)
    total_sessions = Attendance.objects.filter(course=course).values('date', 'session').distinct().count()
    # 2) annotate each student with how many times they were PRESENT in this course
    students_qs = course.students.annotate(
    present_count=Count(
        'attendance_record',
        filter=Q(attendance_record__course=course, 
        attendance_record__status='P')
    )).order_by('roll_no')

    students = []
    for s in students_qs:
        present = s.present_count or 0
        total = total_sessions or 0
        pct = (present / total * 100) if total else 0
        # attach attributes for template
        s.present_count = present
        s.total_sessions = total
        s.attendance_percent = round(pct, 2)
        students.append(s)


    # build queryset of eligible (not-yet-enrolled) students
    eligible_qs = Student.objects.exclude(
        id__in=course.students.values_list('id', flat=True)
    ).order_by('roll_no')

    # Create empty forms and set queryset for existing-student select
    form_existing = EnrollExistingStudentForm()
    form_existing.fields['existing_student'].queryset = eligible_qs
    form_new = CreateAndEnrollStudentForm()

    if request.method == 'POST':
        # determine which form was submitted by submit button name
        if 'enroll_existing' in request.POST:
            form_existing = EnrollExistingStudentForm(request.POST)
            form_existing.fields['existing_student'].queryset = eligible_qs
            if form_existing.is_valid():
                student = form_existing.cleaned_data['existing_student']
                course.students.add(student)
                messages.success(request, f"Enrolled {student} to {course}.")
                return redirect('course_detail', course_id=course.id)
            # else: fall through and re-render showing field errors

        elif 'create_new' in request.POST:
            form_new = CreateAndEnrollStudentForm(request.POST)
            form_existing.fields['existing_student'].queryset = eligible_qs
            if form_new.is_valid():
                roll = form_new.cleaned_data['new_roll_no']
                name = form_new.cleaned_data['new_name']
                student, created = Student.objects.get_or_create(roll_no=roll, defaults={'name': name})
                if not created and student.name != name:
                    messages.warning(request, f"Student roll {roll} exists as '{student.name}'. Using existing record.")
                course.students.add(student)
                messages.success(request, f"Created & enrolled {student} to {course}.")
                return redirect('course_detail', course_id=course.id)
            # else: fall through and re-render showing field errors

        else:
            # unexpected POST — re-render forms
            messages.error(request, "Unknown action.")
    # GET or invalid POST -> render with forms (with any validation errors shown)
    return render(request, 'ui/course_detail.html', {
        'course': course,
        'students': students,
        'total_sessions': total_sessions,
        'form_existing': form_existing,
        'form_new': form_new,
        'eligible_count': eligible_qs.count(),
    })


@login_required
def take_attendance(request, course_id):
    """
    Robust take_attendance:
    - GET without ?session -> open next session (max+1)
    - GET with ?session=N -> edit session N (renders original_session=N in form)
    - POST:
       * If original_session provided and different from posted target -> move source->target (with overwrite opt)
       * Else if posted session is numeric -> save to that session (overwrite existing session rows)
       * Else if posted session is 'new' or blank -> try to find identical existing session; else create next session (max+1)
    """
    course = get_object_or_404(Course, id=course_id, teacher=request.user)

    # --- DATE parsing
    if request.method == 'POST':
        date_str = (request.POST.get('date') or '').strip()
    else:
        date_str = (request.GET.get('date') or '').strip()

    accepted_formats = ["%Y-%m-%d", "%b. %d, %Y", "%b %d, %Y", "%B %d, %Y"]
    chosen_date = None
    if date_str:
        for fmt in accepted_formats:
            try:
                chosen_date = datetime.strptime(date_str, fmt).date()
                break
            except ValueError:
                continue
    if chosen_date is None:
        chosen_date = timezone.localdate()

    # existing sessions for template
    existing_sessions_qs = Attendance.objects.filter(course=course, date=chosen_date).values_list('session', flat=True).distinct().order_by('session')
    existing_sessions = list(existing_sessions_qs)

    # students list
    students = list(course.students.all().order_by('roll_no'))
    student_ids = [s.id for s in students]

    # ------------------------
    # Handle POST
    # ------------------------
    if request.method == 'POST':
        # Read posted values
        raw_session = (request.POST.get('session') or '').strip()          # target session (may be 'new')
        raw_original = (request.POST.get('original_session') or '').strip()  # present if editing a shown session
        overwrite_flag = request.POST.get('overwrite') == 'on'            # optional checkbox to allow overwrite during moves

        # Build posted_statuses map {student_id: 'P'|'A'}
        posted_statuses = {}
        for student in students:
            key = f"status_{student.id}"
            val = request.POST.get(key, 'A')
            posted_statuses[student.id] = 'P' if val == 'P' else 'A'

        # parse original_session if present
        original_session = None
        if raw_original:
            try:
                original_session = int(raw_original)
                if original_session < 1:
                    original_session = None
            except (TypeError, ValueError):
                original_session = None

        # CASE A: explicit numeric target session provided -> use it (no auto-next)
        target_session = None
        if raw_session and raw_session.lower() not in ('', 'new'):
            try:
                target_session = int(raw_session)
                if target_session < 1:
                    target_session = 1
            except (TypeError, ValueError):
                target_session = 1

            # If original_session present and different -> perform a move operation
            if original_session and original_session != target_session:
                src_qs = Attendance.objects.filter(course=course, date=chosen_date, session=original_session)
                if not src_qs.exists():
                    messages.warning(request, f"No records found for session {original_session} to move.")
                    return redirect('take_attendance', course_id=course.id)

                tgt_qs = Attendance.objects.filter(course=course, date=chosen_date, session=target_session)
                if tgt_qs.exists() and not overwrite_flag:
                    messages.error(request, f"Session {target_session} already exists on {chosen_date.isoformat()}. Check 'Overwrite' to replace it.")
                    return redirect('take_attendance', course_id=course.id)

                # Move (inside transaction)
                with transaction.atomic():
                    if tgt_qs.exists() and overwrite_flag:
                        tgt_qs.delete()
                    # update session on source rows to target_session (this moves them)
                    # note: this preserves attendance rows for students that were present in src only
                    Attendance.objects.filter(course=course, date=chosen_date, session=original_session).update(session=target_session)

                messages.success(request, f"Moved session {original_session} → {target_session} for {chosen_date.isoformat()}.")
                # Redirect to edit/view the target session
                return redirect(f"{request.path}?date={chosen_date.isoformat()}&session={target_session}")

            # Otherwise (either original not provided, or original == target), simply write to target_session (overwrite)
            session_num = target_session
            entries = []
            for student in students:
                status = posted_statuses.get(student.id, 'A')
                entries.append(Attendance(
                    student=student,
                    course=course,
                    date=chosen_date,
                    session=session_num,
                    status=status
                ))

            with transaction.atomic():
                Attendance.objects.filter(course=course, date=chosen_date, session=session_num).delete()
                Attendance.objects.bulk_create(entries)

            messages.success(request, f"Saved attendance for {course.code} on {chosen_date.isoformat()} (session {session_num}).")
            return redirect('course_detail', course_id=course.id)

        # CASE B: raw_session is '' or 'new' -> try to reuse identical existing session, else create next
        else:
            # Try to find an identical existing session
            matched_session = None
            for s in existing_sessions:
                db_qs = Attendance.objects.filter(course=course, date=chosen_date, session=s)
                # Build db_map with defaults 'A' for missing students
                db_map = {sid: 'A' for sid in student_ids}
                for a in db_qs:
                    db_map[a.student_id] = 'P' if a.status == 'P' else 'A'
                if db_map == posted_statuses:
                    matched_session = s
                    break

            if matched_session is not None:
                session_num = matched_session
                messages.info(request, f"Found matching existing session {matched_session}; updating it instead of creating a new one.")
            else:
                max_session = Attendance.objects.filter(course=course, date=chosen_date).aggregate(Max('session'))['session__max']
                session_num = (max_session or 0) + 1

            # Save to resolved session_num
            entries = []
            for student in students:
                status = posted_statuses.get(student.id, 'A')
                entries.append(Attendance(
                    student=student,
                    course=course,
                    date=chosen_date,
                    session=session_num,
                    status=status
                ))

            with transaction.atomic():
                Attendance.objects.filter(course=course, date=chosen_date, session=session_num).delete()
                Attendance.objects.bulk_create(entries)

            messages.success(request, f"Saved attendance for {course.code} on {chosen_date.isoformat()} (session {session_num}).")
            return redirect('course_detail', course_id=course.id)

    # ------------------------
    # Handle GET: determine session to show
    # ------------------------
    raw_session_get = request.GET.get('session')
    if raw_session_get:
        try:
            session_num = int(raw_session_get)
            if session_num < 1:
                session_num = 1
        except (TypeError, ValueError):
            session_num = 1
    else:
        max_session = Attendance.objects.filter(course=course, date=chosen_date).aggregate(Max('session'))['session__max']
        session_num = (max_session or 0) + 1

    # Render
    return render(request, 'ui/take_attendance.html', {
        'course': course,
        'students': students,
        'date': chosen_date,
        'session': session_num,
        'existing_sessions': existing_sessions,
    })



def about(request):
    return render(request, "ui/about.html")


def logout_view(request):
    logout(request)
    return render(request,'ui/logout.html')
