from django.conf import settings
from django.db import models


class School(models.Model):
    name = models.CharField(max_length=150)
    city = models.CharField(max_length=80, blank=True)
    contact_person = models.CharField(max_length=100, blank=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    active = models.BooleanField(default=True)
    staff = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='schools_handled', help_text='Tech Assista staff who handles this school')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Teacher(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name='teachers')
    phone = models.CharField(max_length=30, blank=True)

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class Group(models.Model):
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name='groups')
    teacher = models.ForeignKey(Teacher, null=True, blank=True, on_delete=models.SET_NULL, related_name='groups')
    name = models.CharField(max_length=100)
    grade = models.CharField(max_length=30, blank=True, help_text='e.g. Grade 6-8')
    students = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['school__name', 'name']

    @property
    def student_count(self):
        return self.members.count() or self.students

    def __str__(self):
        return f'{self.name} ({self.school})'


class Student(models.Model):
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='members')
    name = models.CharField(max_length=100)
    class_name = models.CharField('class', max_length=30, blank=True, help_text='e.g. 7-B')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Expo(models.Model):
    STATUS = [('upcoming', 'Upcoming'), ('ongoing', 'Live now'), ('completed', 'Completed')]
    title = models.CharField(max_length=150)
    venue = models.CharField(max_length=150, blank=True)
    date = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=10, choices=STATUS, default='upcoming')
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['-date']

    def __str__(self):
        return self.title


class Participation(models.Model):
    STAGES = [('registered', 'Team formed'), ('idea', 'Idea selected'), ('list', 'List submitted'),
              ('ordered', 'Components ordered'), ('completed', 'Completed')]
    STAGE_PERCENT = {'registered': 0, 'idea': 20, 'list': 40, 'ordered': 60, 'completed': 100}
    expo = models.ForeignKey(Expo, on_delete=models.CASCADE, related_name='participations')
    group = models.ForeignKey(Group, on_delete=models.CASCADE, related_name='participations')
    project_title = models.CharField(max_length=150, blank=True)
    stage = models.CharField(max_length=12, choices=STAGES, default='registered')
    percent = models.PositiveSmallIntegerField(default=0)
    project_idea = models.TextField(blank=True)
    KIT = [('not_ordered', 'Not ordered'), ('ordered', 'Ordered'), ('received', 'Received')]
    kit_status = models.CharField(max_length=12, choices=KIT, default='not_ordered')
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('expo', 'group')
        ordering = ['-updated']

    @property
    def progress(self):
        return self.percent

    @property
    def steps(self):
        i = [k for k, _ in self.STAGES].index(self.stage)
        return [(l, 'done' if n < i else 'now' if n == i else 'todo') for n, (_, l) in enumerate(self.STAGES)]

    def __str__(self):
        return f'{self.group} @ {self.expo}'


class Note(models.Model):
    participation = models.ForeignKey(Participation, on_delete=models.CASCADE, related_name='notes')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    text = models.TextField()
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class Checkpoint(models.Model):
    """Snapshot saved on every status update; training data for the risk model."""
    participation = models.ForeignKey(Participation, on_delete=models.CASCADE, related_name='checkpoints')
    stage_idx = models.PositiveSmallIntegerField()
    days_left = models.IntegerField()
    idle_days = models.PositiveIntegerField(default=0)
    notes = models.PositiveIntegerField(default=0)
    students = models.PositiveIntegerField(default=0)
    created = models.DateTimeField(auto_now_add=True)
