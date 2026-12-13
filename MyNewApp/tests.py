from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import date, timedelta
from MyNewApp.models import Child, Attendance, Flag

class CDCCareTrackerTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testteacher',
            password='testpassword123',
            first_name='Ana',
            last_name='Santos'
        )
        self.client.force_login(self.user)

        self.child1 = Child.objects.create(
            user_id=self.user.id,
            first_name="Gabriel",
            last_name="Alvarez",
            date_of_birth=date(2020, 5, 15),
            gender="Male",
            address="Barangay 12, Caloocan"
        )
        self.child2 = Child.objects.create(
            user_id=self.user.id,
            first_name="Maria",
            last_name="Reyes",
            date_of_birth=date(2021, 8, 20),
            gender="Female",
            address="Poblacion, Curuan"
        )

    def test_dashboard_view(self):
        response = self.client.get(reverse('dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Gabriel Alvarez")
        self.assertContains(response, "Maria Reyes")

    def test_child_create_and_detail(self):
        response = self.client.post(reverse('child_record'), {
            'first_name': 'Juan',
            'last_name': 'Dela Cruz',
            'date_of_birth': '2019-01-10',
            'gender': 'Male',
            'address': 'Zone 4, Zamboanga'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Child.objects.filter(first_name='Juan').exists())

        new_child = Child.objects.get(first_name='Juan')
        detail_response = self.client.get(reverse('view_child', args=[new_child.id]))
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, "Juan Dela Cruz")

    def test_child_edit_and_delete(self):
        edit_response = self.client.post(reverse('edit_child', args=[self.child1.id]), {
            'first_name': 'Gabriel Updated',
            'last_name': 'Alvarez',
            'date_of_birth': '2020-05-15',
            'gender': 'Male',
            'address': 'Barangay 12, Caloocan'
        })
        self.assertEqual(edit_response.status_code, 302)
        self.child1.refresh_from_db()
        self.assertEqual(self.child1.first_name, 'Gabriel Updated')

        delete_response = self.client.post(reverse('delete_child', args=[self.child1.id]))
        self.assertEqual(delete_response.status_code, 302)
        self.assertFalse(Child.objects.filter(id=self.child1.id).exists())

    def test_attendance_workflow_today(self):
        today_str = timezone.localdate().strftime('%Y-%m-%d')
        response = self.client.post(reverse('attendance'), {
            'target_date': today_str,
            f'status_{self.child1.id}': 'Present',
            f'status_{self.child2.id}': 'Absent'
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Attendance.objects.count(), 2)

        saved_response = self.client.get(reverse('attendance_saved'))
        self.assertEqual(saved_response.status_code, 200)
        self.assertContains(saved_response, "Attendance Saved")

    def test_attendance_past_date_and_no_duplicates(self):
        past_date = timezone.localdate() - timedelta(days=5)
        past_date_str = past_date.strftime('%Y-%m-%d')

        # 1. Log attendance for a past date
        post1 = self.client.post(reverse('attendance'), {
            'target_date': past_date_str,
            f'status_{self.child1.id}': 'Present',
            f'status_{self.child2.id}': 'Present'
        })
        self.assertEqual(post1.status_code, 302)
        self.assertEqual(Attendance.objects.filter(date=past_date).count(), 2)

        # 2. View that past date's page (should load saved values)
        view_past = self.client.get(reverse('attendance') + f'?date={past_date_str}')
        self.assertEqual(view_past.status_code, 200)
        self.assertTrue(view_past.context['has_existing'])
        self.assertTrue(view_past.context['is_past'])

        # 3. Overwrite / update attendance for that same past date (e.g. child2 was actually Absent)
        post2 = self.client.post(reverse('attendance'), {
            'target_date': past_date_str,
            f'status_{self.child1.id}': 'Present',
            f'status_{self.child2.id}': 'Absent'
        })
        self.assertEqual(post2.status_code, 302)

        # Total records for that date MUST still be 2 (zero duplicates!)
        self.assertEqual(Attendance.objects.filter(date=past_date).count(), 2)
        att2 = Attendance.objects.get(child=self.child2, date=past_date)
        self.assertEqual(att2.status, 'Absent')

    def test_attendance_prevents_future_dates(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        tomorrow_str = tomorrow.strftime('%Y-%m-%d')

        # GET future date redirects/clamps
        get_future = self.client.get(reverse('attendance') + f'?date={tomorrow_str}')
        self.assertEqual(get_future.status_code, 302)

        # POST future date rejects
        post_future = self.client.post(reverse('attendance'), {
            'target_date': tomorrow_str,
            f'status_{self.child1.id}': 'Present',
            f'status_{self.child2.id}': 'Present'
        })
        self.assertEqual(post_future.status_code, 302)
        self.assertFalse(Attendance.objects.filter(date=tomorrow).exists())

    def test_flag_create_and_resolve_workflow(self):
        post_flag = self.client.post(reverse('add_flag'), {
            'child': self.child1.id,
            'flag_type': 'Absence streak',
            'note': 'Missed 3 consecutive days'
        })
        self.assertEqual(post_flag.status_code, 302)
        self.assertEqual(Flag.objects.filter(is_resolved=False).count(), 1)

        flag = Flag.objects.first()
        report_response = self.client.get(reverse('report'))
        self.assertEqual(report_response.status_code, 200)
        self.assertContains(report_response, "Absence streak")

        resolve_response = self.client.get(reverse('resolve_flag', args=[flag.id]))
        self.assertEqual(resolve_response.status_code, 302)
        flag.refresh_from_db()
        self.assertTrue(flag.is_resolved)
        self.assertEqual(Flag.objects.filter(is_resolved=False).count(), 0)

        # Verify child is marked in good standing once all flags are resolved
        self.assertFalse(self.child1.has_active_flags)
        dash_res = self.client.get(reverse('dashboard'))
        self.assertContains(dash_res, "Good standing")
        dir_res = self.client.get(reverse('child_record'))
        self.assertContains(dir_res, "Good")
        detail_res = self.client.get(reverse('view_child', args=[self.child1.id]))
        self.assertContains(detail_res, "In Good Standing")

    def test_flag_resolve_ajax_endpoint(self):
        flag = Flag.objects.create(
            child=self.child1,
            flag_type='Behavioral note',
            note='Needs observation during nap time'
        )
        # Verify initial child record page shows the flag
        detail_res = self.client.get(reverse('view_child', args=[self.child1.id]))
        self.assertEqual(detail_res.status_code, 200)
        self.assertContains(detail_res, 'id="resolveModal"')
        self.assertContains(detail_res, 'Behavioral note')
        self.assertContains(detail_res, 'btn-resolve-trigger')

        # Send AJAX resolve request
        ajax_res = self.client.post(
            reverse('resolve_flag', args=[flag.id]),
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(ajax_res.status_code, 200)
        json_data = ajax_res.json()
        self.assertEqual(json_data['status'], 'success')
        self.assertEqual(json_data['flag_id'], flag.id)
        self.assertEqual(json_data['remaining_child_flags'], 0)

        flag.refresh_from_db()
        self.assertTrue(flag.is_resolved)

    def test_search_view(self):
        response = self.client.get(reverse('search') + '?q=Maria')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Maria Reyes')

    def test_export_attendance_excel(self):
        # Create an attendance entry
        today = timezone.localdate()
        Attendance.objects.create(child=self.child1, date=today, status='Present')

        response = self.client.get(reverse('export_attendance_excel') + f'?year={today.year}&month={today.month}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        self.assertTrue('attachment;' in response['Content-Disposition'])
        self.assertTrue('.xlsx' in response['Content-Disposition'])
        self.assertGreater(len(response.content), 1000)

    def test_export_attendance_pdf(self):
        today = timezone.localdate()
        Attendance.objects.create(child=self.child1, date=today, status='Present')

        response = self.client.get(reverse('export_attendance_pdf') + f'?year={today.year}&month={today.month}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/pdf')
        self.assertTrue('attachment;' in response['Content-Disposition'])
        self.assertTrue('.pdf' in response['Content-Disposition'])
        self.assertGreater(len(response.content), 1000)

    def test_attendance_monthly_preview(self):
        today = timezone.localdate()
        response = self.client.get(reverse('attendance_monthly_preview') + f'?year={today.year}&month={today.month}')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Child Development Center")
        self.assertContains(response, "Gabriel")
        self.assertContains(response, "Maria")

    def test_register_page_loads(self):
        self.client.logout()
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Create account")
        self.assertContains(response, "First name")
        self.assertContains(response, "Last name")
        self.assertContains(response, "Username")
        self.assertContains(response, "Email address")
        self.assertContains(response, "Log in")

    def test_register_authenticated_user_redirect(self):
        # Already logged in via setUp
        response = self.client.get(reverse('register'))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('dashboard'))

    def test_register_successful_creation(self):
        self.client.logout()
        post_data = {
            'field_office': 'fo1',
            'first_name': 'Teresa',
            'last_name': 'Mendoza',
            'username': 'teresam',
            'email': 'teresa.mendoza@example.com',
            'password': 'StrongPassword2026!',
            'confirm_password': 'StrongPassword2026!',
        }
        response = self.client.post(reverse('register'), post_data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse('verify_email'))

        # Verify user in database (inactive until email OTP verified)
        user = User.objects.get(username='teresam')
        self.assertEqual(user.first_name, 'Teresa')
        self.assertEqual(user.last_name, 'Mendoza')
        self.assertEqual(user.email, 'teresa.mendoza@example.com')
        self.assertTrue(user.check_password('StrongPassword2026!'))
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

        # Verify pending verification session
        self.assertEqual(self.client.session['verify_user_id'], user.id)

    def test_register_duplicate_username(self):
        self.client.logout()
        post_data = {
            'first_name': 'Duplicate',
            'last_name': 'User',
            'username': 'testteacher',  # Already created in setUp
            'email': 'newemail@example.com',
            'password': 'StrongPassword2026!',
            'confirm_password': 'StrongPassword2026!',
        }
        response = self.client.post(reverse('register'), post_data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "This username is already taken. Please choose another.")
        self.assertFalse(User.objects.filter(email='newemail@example.com').exists())

    def test_register_duplicate_email(self):
        self.client.logout()
        # Set email on existing user
        self.user.email = 'teacher@example.com'
        self.user.save()

        post_data = {
            'first_name': 'Duplicate',
            'last_name': 'Email',
            'username': 'differentuser',
            'email': 'TEACHER@example.com',  # case-insensitive check
            'password': 'StrongPassword2026!',
            'confirm_password': 'StrongPassword2026!',
        }
        response = self.client.post(reverse('register'), post_data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "An account with this email address already exists.")
        self.assertFalse(User.objects.filter(username='differentuser').exists())

    def test_register_password_mismatch(self):
        self.client.logout()
        post_data = {
            'first_name': 'Carlos',
            'last_name': 'Garcia',
            'username': 'carlosg',
            'email': 'carlos@example.com',
            'password': 'StrongPassword2026!',
            'confirm_password': 'DifferentPassword2026!',
        }
        response = self.client.post(reverse('register'), post_data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Passwords do not match.")
        self.assertFalse(User.objects.filter(username='carlosg').exists())

    def test_register_weak_password(self):
        self.client.logout()
        post_data = {
            'first_name': 'Carlos',
            'last_name': 'Garcia',
            'username': 'carlosg2',
            'email': 'carlos2@example.com',
            'password': '123',
            'confirm_password': '123',
        }
        response = self.client.post(reverse('register'), post_data)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='carlosg2').exists())

    def test_who_cgs_nutrition_prediction(self):
        from MyNewApp.ml.predictor import predict_nutritional_status
        dob_3yr = timezone.localdate() - timedelta(days=3 * 365)

        normal = predict_nutritional_status(dob_3yr, 'Male', 14.3, 96.1)
        self.assertEqual(normal['status'], 'Normal')
        self.assertIsNotNone(normal['waz'])
        self.assertFalse(normal['is_at_risk'])

        under = predict_nutritional_status(dob_3yr, 'Male', 10.9, 95.0)
        self.assertIn(under['status'], ('Underweight', 'Severely Underweight'))
        self.assertEqual(under['flag_type'], 'Underweight')
        self.assertTrue(under['is_at_risk'])

        sev = predict_nutritional_status(dob_3yr, 'Male', 9.2, 93.0)
        self.assertEqual(sev['status'], 'Severely Underweight')
        self.assertTrue(sev['is_at_risk'])

        over = predict_nutritional_status(dob_3yr, 'Male', 20.5, 96.0)
        self.assertEqual(over['status'], 'Overweight')
        self.assertTrue(over['is_at_risk'])


class SystemAdminSuperuserTestCase(TestCase):
    databases = '__all__'

    def setUp(self):
        from MyNewApp.models import UserProfile

        self.client = Client()
        self.admin = User.objects.create_superuser(
            username='Alejandro',
            email='alejandrozambales432@gmail.com',
            password='AdminPassword2026!',
            first_name='Alejandro',
            last_name='Zambales',
        )
        self.worker1 = User.objects.create_user(
            username='worker_fo1',
            email='w1@example.com',
            password='WorkerPassword2026!',
            first_name='Elena',
            last_name='Cruz',
        )
        UserProfile.objects.create(user=self.worker1, field_office='fo1')

        self.worker2 = User.objects.create_user(
            username='worker_fo2',
            email='w2@example.com',
            password='WorkerPassword2026!',
            first_name='Marco',
            last_name='Dizon',
        )
        UserProfile.objects.create(user=self.worker2, field_office='fo2')

        # Create children in separate databases (both with low IDs that can collide)
        self.child_default = Child.objects.using('default').create(
            user_id=self.admin.id,
            first_name='Liam',
            last_name='Navarro',
            date_of_birth=date(2021, 3, 10),
            gender='Male',
            address='Default Zone 1',
        )
        self.child_fo1 = Child.objects.using('fo1_db').create(
            user_id=self.worker1.id,
            first_name='Sofia',
            last_name='Ramos',
            date_of_birth=date(2020, 7, 14),
            gender='Female',
            address='Ayala District',
        )
        self.child_fo2 = Child.objects.using('fo2_db').create(
            user_id=self.worker2.id,
            first_name='Lucas',
            last_name='Bautista',
            date_of_birth=date(2022, 1, 5),
            gender='Male',
            address='Sta. Barbara District',
        )
        self.flag_fo1 = Flag.objects.using('fo1_db').create(
            child=self.child_fo1,
            flag_type='Illness',
            note='Fever reported',
        )
        self.client.force_login(self.admin)

    def test_superuser_sees_all_field_offices_on_dashboard_directory_search_report(self):
        dash = self.client.get(reverse('dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'System Administrator')
        self.assertContains(dash, 'Users &amp; Offices')
        self.assertContains(dash, 'Liam Navarro')
        self.assertContains(dash, 'Sofia Ramos')
        self.assertContains(dash, 'Lucas Bautista')

        directory = self.client.get(reverse('child_record'))
        self.assertEqual(directory.status_code, 200)
        self.assertContains(directory, 'Liam Navarro')
        self.assertContains(directory, 'Sofia Ramos')
        self.assertContains(directory, 'Lucas Bautista')

        search_res = self.client.get(reverse('search') + '?q=Sofia')
        self.assertContains(search_res, 'Sofia Ramos')

        rep = self.client.get(reverse('report'))
        self.assertEqual(rep.status_code, 200)
        self.assertContains(rep, 'Sofia Ramos')
        self.assertContains(rep, 'Fever reported')

    def test_superuser_scope_switcher_filters_by_field_office(self):
        resp = self.client.post(reverse('set_admin_scope'), {
            'scope': 'fo2',
            'next': reverse('child_record'),
        })
        self.assertRedirects(resp, reverse('child_record'))

        directory = self.client.get(reverse('child_record'))
        self.assertContains(directory, 'Lucas Bautista')
        self.assertNotContains(directory, 'Sofia Ramos')
        self.assertNotContains(directory, 'Liam Navarro')

    def test_superuser_crud_and_flags_across_databases(self):
        # View and edit child in fo1_db
        detail = self.client.get(reverse('view_child', args=[self.child_fo1.id]) + '?db=fo1_db')
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'Sofia Ramos')
        self.assertContains(detail, 'Elena Cruz')

        edit = self.client.post(reverse('edit_child', args=[self.child_fo1.id]) + '?db=fo1_db', {
            'db_alias': 'fo1_db',
            'first_name': 'Sofia Marie',
            'last_name': 'Ramos',
            'date_of_birth': '2020-07-14',
            'gender': 'Female',
            'address': 'Ayala District',
        })
        self.assertEqual(edit.status_code, 302)
        self.child_fo1.refresh_from_db(using='fo1_db')
        self.assertEqual(self.child_fo1.first_name, 'Sofia Marie')

        # Resolve flag in fo1_db via AJAX
        resolve = self.client.post(
            reverse('resolve_flag', args=[self.flag_fo1.id]) + '?db=fo1_db',
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resolve.status_code, 200)
        self.assertEqual(resolve.json()['status'], 'success')
        self.flag_fo1.refresh_from_db(using='fo1_db')
        self.assertTrue(self.flag_fo1.is_resolved)

        # Enroll new child into fo2_db assigned to worker2
        create = self.client.post(reverse('child_record'), {
            'target_office': 'fo2',
            'assigned_user_id': str(self.worker2.id),
            'first_name': 'Mateo',
            'last_name': 'Lim',
            'date_of_birth': '2021-06-01',
            'gender': 'Male',
            'address': 'Zone 2, Sta. Barbara',
        })
        self.assertEqual(create.status_code, 302)
        mateo = Child.objects.using('fo2_db').get(first_name='Mateo')
        self.assertEqual(mateo.user_id, self.worker2.id)

        # Delete child in fo2_db
        delete = self.client.post(reverse('delete_child', args=[mateo.id]) + '?db=fo2_db', {'db_alias': 'fo2_db'})
        self.assertEqual(delete.status_code, 302)
        self.assertFalse(Child.objects.using('fo2_db').filter(id=mateo.id).exists())

    def test_superuser_attendance_and_reports_across_databases(self):
        today_str = timezone.localdate().strftime('%Y-%m-%d')
        post = self.client.post(reverse('attendance'), {
            'target_date': today_str,
            f'status_default__{self.child_default.id}': 'Present',
            f'status_fo1_db__{self.child_fo1.id}': 'Absent',
            f'status_fo2_db__{self.child_fo2.id}': 'Present',
        })
        self.assertEqual(post.status_code, 302)
        self.assertEqual(Attendance.objects.using('fo1_db').get(child=self.child_fo1).status, 'Absent')
        self.assertEqual(Attendance.objects.using('fo2_db').get(child=self.child_fo2).status, 'Present')

        now = timezone.localdate()
        preview = self.client.get(reverse('attendance_monthly_preview') + f'?year={now.year}&month={now.month}')
        self.assertEqual(preview.status_code, 200)
        self.assertContains(preview, 'Ramos, Sofia')
        self.assertContains(preview, 'Bautista, Lucas')

        excel = self.client.get(reverse('export_attendance_excel') + f'?year={now.year}&month={now.month}')
        self.assertEqual(excel.status_code, 200)
        self.assertGreater(len(excel.content), 1000)

        pdf = self.client.get(reverse('export_attendance_pdf') + f'?year={now.year}&month={now.month}')
        self.assertEqual(pdf.status_code, 200)
        self.assertGreater(len(pdf.content), 1000)

    def test_admin_users_console_and_non_superuser_forbidden(self):
        # Superuser can load /manage/users/ and create a new worker
        res = self.client.get(reverse('admin_users'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'worker_fo1')

        create_res = self.client.post(reverse('admin_users'), {
            'action': 'create_user',
            'first_name': 'Carla',
            'last_name': 'Mendoza',
            'username': 'carlam',
            'email': 'carla@example.com',
            'password': 'StrongPassword2026!',
            'field_office': 'fo3',
            'role': 'worker',
            'is_active': 'on',
        })
        self.assertRedirects(create_res, reverse('admin_users'))
        carla = User.objects.get(username='carlam')
        self.assertTrue(carla.is_active)
        self.assertEqual(carla.profile.field_office, 'fo3')

        # Update worker1's field office to fo4 and disable them
        self.client.post(reverse('admin_users'), {
            'action': 'update_office',
            'user_id': str(self.worker1.id),
            'field_office': 'fo4',
        })
        self.worker1.profile.refresh_from_db()
        self.assertEqual(self.worker1.profile.field_office, 'fo4')

        self.client.post(reverse('admin_users'), {
            'action': 'toggle_active',
            'user_id': str(self.worker1.id),
        })
        self.worker1.refresh_from_db()
        self.assertFalse(self.worker1.is_active)

        # Non-superuser worker2 is forbidden from admin routes and still isolated to fo2
        self.client.force_login(self.worker2)
        self.assertEqual(self.client.get(reverse('admin_users')).status_code, 403)
        self.assertEqual(self.client.post(reverse('set_admin_scope'), {'scope': 'all'}).status_code, 403)
        worker_dir = self.client.get(reverse('child_record'))
        self.assertContains(worker_dir, 'Lucas Bautista')
        self.assertNotContains(worker_dir, 'Sofia Ramos')


class ProfileCustomizationTestCase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='ana_santos',
            email='ana@example.com',
            password='StrongPassword2026!',
            first_name='Ana',
            last_name='Santos',
        )
        self.other_user = User.objects.create_user(
            username='marco_reyes',
            email='marco@example.com',
            password='StrongPassword2026!',
            first_name='Marco',
            last_name='Reyes',
        )
        self.client.force_login(self.user)

    def _payload(self, **overrides):
        data = {
            'first_name': self.user.first_name,
            'last_name': self.user.last_name,
            'username': self.user.username,
            'email': self.user.email,
        }
        data.update(overrides)
        return data

    def test_profile_renders_edit_profile_form(self):
        resp = self.client.get(reverse('profile'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Edit Profile')
        self.assertContains(resp, 'value="Ana"')
        self.assertContains(resp, 'value="Santos"')
        self.assertContains(resp, 'value="ana_santos"')
        self.assertContains(resp, 'value="ana@example.com"')

    def test_user_can_customize_all_profile_fields_and_login_with_new_credentials(self):
        resp = self.client.post(reverse('profile'), {
            'first_name': '  Anita  ',
            'last_name': '  Villanueva  ',
            'username': '  teacher.anita  ',
            'email': '  ANITA.V@example.com  ',
        }, follow=True)
        self.assertRedirects(resp, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Anita')
        self.assertEqual(self.user.last_name, 'Villanueva')
        self.assertEqual(self.user.username, 'teacher.anita')
        self.assertEqual(self.user.email, 'anita.v@example.com')
        self.assertContains(resp, 'Anita Villanueva')
        self.assertContains(resp, 'teacher.anita')
        self.assertContains(resp, 'anita.v@example.com')
        # User stays authenticated after updating profile
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

        # Dashboard reflects updated first name
        dash = self.client.get(reverse('dashboard'))
        self.assertContains(dash, 'Anita.')

        # Logging out and back in works with the new username and new email, not the old username
        self.client.logout()
        old_login = self.client.post(reverse('index'), {
            'username': 'ana_santos',
            'password': 'StrongPassword2026!',
        })
        self.assertEqual(old_login.status_code, 200)
        self.assertContains(old_login, 'Incorrect username or password')

        new_login = self.client.post(reverse('index'), {
            'username': 'teacher.anita',
            'password': 'StrongPassword2026!',
        })
        self.assertRedirects(new_login, reverse('dashboard'), fetch_redirect_response=False)

        self.client.logout()
        email_login = self.client.post(reverse('index'), {
            'username': 'anita.v@example.com',
            'password': 'StrongPassword2026!',
        })
        self.assertRedirects(email_login, reverse('dashboard'), fetch_redirect_response=False)

    def test_user_can_change_own_username_casing_and_keep_own_email(self):
        resp = self.client.post(reverse('profile'), self._payload(username='Ana_Santos'))
        self.assertRedirects(resp, reverse('profile'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'Ana_Santos')

    def test_duplicate_username_or_email_is_rejected_case_insensitively(self):
        dup_username = self.client.post(reverse('profile'), self._payload(username='MARCO_REYES'))
        self.assertEqual(dup_username.status_code, 200)
        self.assertContains(dup_username, 'This username is already taken. Please choose another.')

        dup_email = self.client.post(reverse('profile'), self._payload(email='MARCO@example.com'))
        self.assertEqual(dup_email.status_code, 200)
        self.assertContains(dup_email, 'An account with this email address already exists.')

        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'ana_santos')
        self.assertEqual(self.user.email, 'ana@example.com')

    def test_invalid_profile_fields_are_rejected(self):
        short_name = self.client.post(reverse('profile'), self._payload(first_name='A', last_name='B'))
        self.assertEqual(short_name.status_code, 200)
        self.assertContains(short_name, 'First name must be at least 2 characters.')
        self.assertContains(short_name, 'Last name must be at least 2 characters.')

        short_user = self.client.post(reverse('profile'), self._payload(username='ab'))
        self.assertEqual(short_user.status_code, 200)
        self.assertContains(short_user, 'Username must be at least 3 characters long.')

        bad_chars = self.client.post(reverse('profile'), self._payload(username='bad name!'))
        self.assertEqual(bad_chars.status_code, 200)
        self.assertContains(bad_chars, 'Username can only contain letters, numbers, and @/./+/-/_ characters.')

        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Ana')
        self.assertEqual(self.user.last_name, 'Santos')
        self.assertEqual(self.user.username, 'ana_santos')

    def test_profile_requires_authentication(self):
        self.client.logout()
        resp = self.client.post(reverse('profile'), self._payload(username='someone_else'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse('index'), resp.url)


