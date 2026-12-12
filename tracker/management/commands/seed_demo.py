import datetime
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from tracker.models import *

# school, teams, stage list per team (rest stay at "Team formed")
DATA = [('MA', 10, ['completed', 'ordered', 'idea']), ('Aliya', 10, ['idea', 'idea']),
        ('MES', 8, ['completed', 'list', 'list', 'idea', 'idea']), ('Al Fathhah', 5, ['idea', 'idea'])]


IDEAS = [('Line follower robot', 'Car that follows a black line using IR sensors.'),
         ('Smart dustbin', 'Lid opens automatically when someone comes near.'),
         ('Obstacle avoiding car', 'Ultrasonic sensor steers the car around objects.'),
         ('Plant waterer', 'Pump runs when soil moisture is low.'),
         ('Home alarm', 'Buzzer sounds when the door sensor trips.')]


class Command(BaseCommand):
    help = 'Create demo data. Logins: sinan / demo1234 (staff), teacher1 / demo1234 (teacher at MA)'

    def handle(self, *a, **k):
        staff = User.objects.create_user('sinan', password='demo1234', first_name='Sinan', is_staff=False)
        expo = Expo.objects.create(title='Kerala Robotics Expo 2027', venue='Thrissur', date=datetime.date(2027, 2, 14))
        for name, teams, stages in DATA:
            s = School.objects.create(name=name, staff=staff)
            if name == 'MA':
                t = Teacher.objects.create(user=User.objects.create_user('teacher1', password='demo1234', first_name='Anita'), school=s)
            for i in range(teams):
                g = Group.objects.create(school=s, name=f'Team {i + 1}', students=4)
                Student.objects.bulk_create([Student(group=g, name=n) for n in ('Student A', 'Student B')])
                st = stages[i] if i < len(stages) else 'registered'
                kit = 'received' if st == 'completed' else 'ordered' if st == 'ordered' else 'not_ordered'
                Participation.objects.create(expo=expo, group=g, stage=st, percent=Participation.STAGE_PERCENT[st], kit_status=kit,
                                             project_title=IDEAS[i % 5][0], project_idea=IDEAS[i % 5][1])
        self.stdout.write('Demo data created.')
