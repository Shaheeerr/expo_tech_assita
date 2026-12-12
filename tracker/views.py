import csv
import json

from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Q
from django.utils import timezone
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from . import ml
from .models import Expo, Group, Note, Participation, School, Student


def visible_schools(user):
    """Admin (superuser) sees all schools; staff see the schools assigned to them; teachers see their own."""
    if user.is_superuser:
        return School.objects.all()
    q = Q(staff=user)
    t = getattr(user, 'teacher', None)
    if t:
        q |= Q(pk=t.school_id)
    return School.objects.filter(q)


def visible_groups(user):
    return Group.objects.filter(school__in=visible_schools(user)).select_related('school', 'teacher__user')


def visible_entries(user):
    return Participation.objects.filter(group__in=visible_groups(user)).select_related('group__school', 'expo')


def pipeline(entries):
    counts = {r['stage']: r['n'] for r in entries.values('stage').annotate(n=Count('id'))}
    total = sum(counts.values()) or 1
    return [{'label': l, 'key': k, 'n': counts.get(k, 0), 'pct': counts.get(k, 0) / total * 100}
            for k, l in Participation.STAGES]


def overall(qs):
    return round(qs.aggregate(a=Avg('percent'))['a'] or 0)


@login_required
def dashboard(request):
    entries = visible_entries(request.user)
    focus = Expo.objects.exclude(status='completed').order_by('date').first()
    live = entries.filter(expo__status__in=['upcoming', 'ongoing']).exclude(stage='completed')
    at_risk = sorted(((p, ml.risk(p)) for p in live), key=lambda x: -x[1]['pct'])[:5]
    ctx = {
        'at_risk': at_risk,
        'overall': overall(entries.filter(expo=focus)) if focus else 0,
        'schools': visible_schools(request.user).count(),
        'groups': visible_groups(request.user).count(),
        'ready': entries.filter(stage='completed').count(),
        'focus': focus,
        'pipe': pipeline(entries.filter(expo=focus)) if focus else None,
        'recent': Note.objects.filter(participation__in=entries).select_related('author', 'participation__group', 'participation__expo')[:8],
    }
    return render(request, 'dashboard.html', ctx)


@login_required
def schools(request):
    qs = visible_schools(request.user).annotate(g=Count('groups', distinct=True))
    return render(request, 'schools.html', {'schools': qs})


@login_required
def school_detail(request, pk):
    s = get_object_or_404(visible_schools(request.user), pk=pk)
    return render(request, 'school.html', {'school': s, 'groups': s.groups.select_related('teacher__user')})


@login_required
def group_detail(request, pk):
    g = get_object_or_404(visible_groups(request.user), pk=pk)
    if request.method == 'POST':
        for line in request.POST.get('names', '').splitlines():
            name, _, cls = line.partition(',')
            if name.strip():
                Student.objects.create(group=g, name=name.strip()[:100], class_name=cls.strip()[:30])
        return redirect('group', pk=g.pk)
    return render(request, 'group.html', {'group': g, 'entries': g.participations.select_related('expo'),
                                          'members': g.members.all()})


@login_required
def student_remove(request, pk):
    st = get_object_or_404(Student, pk=pk, group__in=visible_groups(request.user))
    gid = st.group_id
    if request.method == 'POST':
        st.delete()
    return redirect('group', pk=gid)


@login_required
def expos(request):
    entries = visible_entries(request.user)
    rows = [{'expo': e, 'pipe': pipeline(entries.filter(expo=e)), 'pct': overall(entries.filter(expo=e)), 'count': entries.filter(expo=e).count()}
            for e in Expo.objects.all()]
    return render(request, 'expos.html', {'rows': rows})


@login_required
def expo_detail(request, pk):
    e = get_object_or_404(Expo, pk=pk)
    entries = visible_entries(request.user).filter(expo=e)
    rows = [(p, ml.risk(p)) for p in entries]
    return render(request, 'expo.html', {'expo': e, 'rows': rows, 'pipe': pipeline(entries), 'overall': overall(entries)})


def current_expo():
    return Expo.objects.exclude(status='completed').order_by('date').first() or Expo.objects.first()


def pick_expo(request):
    pk = request.GET.get('expo', '')
    return (Expo.objects.filter(pk=pk).first() if pk.isdigit() else None) or current_expo()


def stage_widget():
    js = ("var r=document.getElementById('id_percent');if(r){r.value=%s[this.value];"
          "var o=document.getElementById('pv');if(o)o.textContent=r.value+'%%'}" % json.dumps(Participation.STAGE_PERCENT))
    return forms.Select(attrs={'onchange': js})


class UpdateForm(forms.Form):
    project_title = forms.CharField(max_length=150, required=False, label='Project name')
    project_idea = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}), required=False, label='Project idea')
    stage = forms.ChoiceField(choices=Participation.STAGES, label='Current step', widget=stage_widget())
    percent = forms.IntegerField(min_value=0, max_value=100, label='Completion', widget=forms.NumberInput(
        attrs={'type': 'range', 'step': 5, 'oninput': "document.getElementById('pv').textContent=this.value+'%'"}))
    kit_status = forms.ChoiceField(choices=Participation.KIT, label='Robotics kit')
    note = forms.CharField(widget=forms.Textarea(attrs={'rows': 2}), required=False, label='Progress note')


class TeamForm(forms.Form):
    school = forms.ModelChoiceField(queryset=School.objects.none())
    name = forms.CharField(max_length=100, label='Team name')
    grade = forms.CharField(max_length=30, required=False, label='Class / grade')
    project_title = forms.CharField(max_length=150, required=False, label='Project name')
    project_idea = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}), required=False, label='Project idea')
    stage = forms.ChoiceField(choices=Participation.STAGES, label='Current step', widget=stage_widget())
    kit_status = forms.ChoiceField(choices=Participation.KIT, label='Robotics kit')
    students = forms.CharField(widget=forms.Textarea(attrs={'rows': 5}), required=False,
                               help_text='One name per line. Add the class after a comma, like: Aarav K, 7-B')

    def __init__(self, *a, user, **k):
        super().__init__(*a, **k)
        self.fields['school'].queryset = visible_schools(user)


class GroupForm(forms.ModelForm):
    class Meta:
        model = Group
        fields = ['name', 'grade']


@login_required
def team_create(request):
    expo = current_expo()
    init = {'school': request.GET.get('school'), 'stage': 'registered', 'kit_status': 'not_ordered'}
    form = TeamForm(request.POST or None, user=request.user, initial=init)
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        g = Group.objects.create(school=d['school'], name=d['name'], grade=d['grade'],
                                 teacher=getattr(request.user, 'teacher', None))
        for line in d['students'].splitlines():
            n, _, c = line.partition(',')
            if n.strip():
                Student.objects.create(group=g, name=n.strip()[:100], class_name=c.strip()[:30])
        if expo:
            Participation.objects.create(expo=expo, group=g, project_title=d['project_title'],
                                         project_idea=d['project_idea'], stage=d['stage'], kit_status=d['kit_status'],
                                         percent=Participation.STAGE_PERCENT[d['stage']])
        return redirect('group', pk=g.pk)
    return render(request, 'team_form.html', {'form': form, 'expo': expo})


@login_required
def group_edit(request, pk):
    g = get_object_or_404(visible_groups(request.user), pk=pk)
    form = GroupForm(request.POST or None, instance=g)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('group', pk=g.pk)
    return render(request, 'simple_form.html', {'form': form, 'title': 'Edit team', 'back': g.get_absolute_url() if hasattr(g, 'get_absolute_url') else f'/groups/{g.pk}/'})


@login_required
def entry(request, pk):
    p = get_object_or_404(visible_entries(request.user), pk=pk)
    form = UpdateForm(request.POST or None, initial={
        'project_title': p.project_title, 'project_idea': p.project_idea, 'stage': p.stage,
        'percent': p.percent, 'kit_status': p.kit_status})
    if request.method == 'POST' and form.is_valid():
        d = form.cleaned_data
        idle = (timezone.now() - p.updated).days
        p.project_title, p.project_idea = d['project_title'], d['project_idea']
        p.stage, p.kit_status = d['stage'], d['kit_status']
        p.percent = 100 if p.stage == 'completed' else d['percent']
        p.save()
        if d['note']:
            Note.objects.create(participation=p, author=request.user, text=d['note'])
        ml.record(p, idle)
        return redirect('entry', pk=p.pk)
    return render(request, 'entry.html', {'p': p, 'form': form, 'risk': ml.risk(p)})


@login_required
def teams(request):
    expo = pick_expo(request)
    f = request.GET
    qs = visible_entries(request.user).filter(expo=expo) if expo else Participation.objects.none()
    if f.get('school', '').isdigit():
        qs = qs.filter(group__school_id=f['school'])
    if f.get('stage') in Participation.STAGE_PERCENT:
        qs = qs.filter(stage=f['stage'])
    if f.get('kit') in dict(Participation.KIT):
        qs = qs.filter(kit_status=f['kit'])
    if f.get('q'):
        q = f['q']
        qs = qs.filter(Q(group__name__icontains=q) | Q(project_title__icontains=q) | Q(group__school__name__icontains=q)
                       | Q(group__members__name__icontains=q)).distinct()
    return render(request, 'teams.html', {
        'rows': qs.order_by('group__school__name', 'group__name'), 'expo': expo, 'expos': Expo.objects.all(),
        'schools': visible_schools(request.user), 'stages': Participation.STAGES, 'kits': Participation.KIT, 'f': f})


def analysis_data(request):
    expo = pick_expo(request)
    schools = visible_schools(request.user).select_related('staff')
    sid = request.GET.get('staff', '')
    if sid.isdigit():
        schools = schools.filter(staff_id=sid)
    ids = list(schools.values_list('pk', flat=True))
    teams_n = dict(Group.objects.filter(school_id__in=ids).order_by().values_list('school').annotate(n=Count('id')))
    stud_n = dict(Student.objects.filter(group__school_id__in=ids).order_by().values_list('group__school').annotate(n=Count('id')))
    by = {}
    for p in (Participation.objects.filter(expo=expo, group__school_id__in=ids).select_related('group') if expo else []):
        by.setdefault(p.group.school_id, []).append(p)
    rows = []
    for s in schools:
        ps, t = by.get(s.pk, []), teams_n.get(s.pk, 0)
        stages = {k: sum(1 for p in ps if p.stage == k) for k, _ in Participation.STAGES}
        stages['registered'] += max(t - len(ps), 0)
        kits = {k: sum(1 for p in ps if p.kit_status == k) for k, _ in Participation.KIT}
        kits['not_ordered'] += max(t - len(ps), 0)
        rows.append({'school': s, 'teams': t, 'students': stud_n.get(s.pk, 0), 'stages': stages, 'kits': kits,
                     'avg': round(sum(p.percent for p in ps) / t) if t else 0})
    tot = {'teams': sum(r['teams'] for r in rows), 'students': sum(r['students'] for r in rows)}
    tot['stages'] = [{'key': k, 'label': l, 'n': sum(r['stages'][k] for r in rows)} for k, l in Participation.STAGES]
    tot['kits'] = [{'key': k, 'label': l, 'n': sum(r['kits'][k] for r in rows)} for k, l in Participation.KIT]
    for x in tot['stages'] + tot['kits']:
        x['pct'] = round(x['n'] / tot['teams'] * 100) if tot['teams'] else 0
    tot['avg'] = round(sum(r['avg'] * r['teams'] for r in rows) / tot['teams']) if tot['teams'] else 0
    return expo, rows, tot


@login_required
def analysis(request):
    expo, rows, tot = analysis_data(request)
    staff = User.objects.filter(schools_handled__in=visible_schools(request.user)).distinct()
    return render(request, 'analysis.html', {'expo': expo, 'rows': rows, 'tot': tot, 'expos': Expo.objects.all(),
                                             'staff_list': staff, 'f': request.GET, 'stages': Participation.STAGES})


@login_required
def analysis_export(request):
    expo = pick_expo(request)
    qs = (visible_entries(request.user).filter(expo=expo).select_related('group__school__staff')
          .prefetch_related('group__members').order_by('group__school__name', 'group__name')) if expo else []
    resp = HttpResponse(content_type='text/csv')
    resp['Content-Disposition'] = 'attachment; filename="expo-teams.csv"'
    w = csv.writer(resp)
    w.writerow(['School', 'Staff', 'Team', 'Class', 'Students', 'Project', 'Project idea', 'Step', 'Completion %', 'Kit', 'Last updated'])
    for p in qs:
        g, st = p.group, p.group.school.staff
        w.writerow([g.school.name, (st.get_full_name() or st.username) if st else '', g.name, g.grade,
                    '; '.join(m.name for m in g.members.all()), p.project_title, p.project_idea,
                    p.get_stage_display(), p.percent, p.get_kit_status_display(), p.updated.strftime('%Y-%m-%d %H:%M')])
    return resp


STAGE_KEYS = [k for k, _ in Participation.STAGES]
METRICS = [('Idea selected', 'idea'), ('Components list submitted', 'list'),
           ('Components purchased / ordered', 'ordered'), ('Project completed', 'completed')]


def school_counts(school, expo):
    teams = school.groups.count()
    stages = list(Participation.objects.filter(group__school=school, expo=expo).values_list('stage', flat=True)) if expo else []
    n = lambda k: sum(1 for s in stages if STAGE_KEYS.index(s) >= STAGE_KEYS.index(k))
    return {'school': school, 'teams': teams, 'counts': {k: n(k) for _, k in METRICS},
            'metrics': [{'label': l, 'n': n(k), 'pct': round(n(k) / teams * 100) if teams else 0} for l, k in METRICS]}


@login_required
def report(request):
    expos_all = Expo.objects.all()
    expo = (expos_all.filter(pk=request.GET.get('expo') or 0).first()
            or expos_all.exclude(status='completed').order_by('date').first() or expos_all.first())
    by = {}
    for s in visible_schools(request.user).select_related('staff'):
        by.setdefault(s.staff, []).append(school_counts(s, expo))
    blocks = []
    for staff, rows in by.items():
        name = (staff.get_full_name() or staff.username) if staff else 'Unassigned'
        lines = [f'Staff Name:\n{name}\n']
        for i, r in enumerate(rows, 1):
            lines.append(f'{i}) School Name:\n{r["school"].name}\n')
            lines.append(f'🔸Total Team:{r["teams"] or ""}')
            for label, key in [('Idea Selected', 'idea'), ('Components List Submitted', 'list'),
                               ('Components Purchased / Ordered', 'ordered'), ('Project Completed', 'completed')]:
                lines.append(f'🔸{label}:{r["counts"][key] or ""}')
            lines.append('')
        blocks.append({'name': name, 'rows': rows, 'text': '\n'.join(lines)})
    return render(request, 'report.html', {'blocks': blocks, 'expo': expo, 'expos': expos_all})


@login_required
def school_update(request, pk):
    school = get_object_or_404(visible_schools(request.user), pk=pk)
    expo = Expo.objects.exclude(status='completed').order_by('date').first()
    if not expo:
        return redirect('school', pk=pk)
    parts = [Participation.objects.get_or_create(expo=expo, group=g)[0] for g in school.groups.all()]
    if request.method == 'POST':
        for p in parts:
            st = request.POST.get(f's{p.pk}')
            if st in Participation.STAGE_PERCENT and st != p.stage:
                idle = (timezone.now() - p.updated).days
                p.stage, p.percent = st, Participation.STAGE_PERCENT[st]
                p.save()
                ml.record(p, idle)
        return redirect('school', pk=pk)
    return render(request, 'school_update.html', {'school': school, 'expo': expo, 'parts': parts,
                                                  'stages': Participation.STAGES})
