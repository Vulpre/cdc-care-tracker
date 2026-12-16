import re
from datetime import timedelta

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from MyNewApp import otp
from MyNewApp.models import EmailVerification

PASSWORD = 'Sunflower-Garden-42'


def _code_from_last_email():
    return re.search(r'\b(\d{6})\b', mail.outbox[-1].body).group(1)


class EmailOTPTests(TestCase):
    def register(self, **overrides):
        data = {
            'field_office': 'fo1', 'first_name': 'Maria', 'last_name': 'Santos',
            'username': 'maria', 'email': 'maria@example.com',
            'password': PASSWORD, 'confirm_password': PASSWORD,
        }
        data.update(overrides)
        return self.client.post(reverse('register'), data)

    def test_register_creates_inactive_user_and_emails_code(self):
        resp = self.register()
        self.assertRedirects(resp, reverse('verify_email'))
        user = User.objects.get(username='maria')
        self.assertFalse(user.is_active)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['maria@example.com'])
        # Only a hash is stored, never the code itself
        self.assertNotIn(_code_from_last_email(), user.email_verification.code_hash)

    def test_correct_code_verifies_but_waits_for_approval(self):
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.register()
        resp = self.client.post(reverse('verify_email'), {'code': _code_from_last_email()})
        self.assertRedirects(resp, reverse('account_pending'), fetch_redirect_response=False)
        user = User.objects.get(username='maria')
        self.assertFalse(user.is_active)  # not usable until an admin approves
        self.assertFalse(EmailVerification.objects.filter(user=user).exists())
        self.assertNotIn('_auth_user_id', self.client.session)
        # The admin is told, with a link to the in-app Users & Offices console
        self.assertEqual(mail.outbox[-1].to, ['boss@example.com'])
        self.assertIn(reverse('admin_users'), mail.outbox[-1].body)
        self.assertContains(self.client.get(reverse('account_pending')), 'approve your account')

    def test_code_with_space_is_accepted(self):
        self.register()
        code = _code_from_last_email()
        resp = self.client.post(reverse('verify_email'), {'code': f'{code[:3]} {code[3:]}'})
        self.assertRedirects(resp, reverse('account_pending'), fetch_redirect_response=False)

    def _verify(self):
        self.register()
        self.client.post(reverse('verify_email'), {'code': _code_from_last_email()})
        return User.objects.get(username='maria')

    def test_login_while_waiting_for_approval_says_so(self):
        self._verify()
        resp = self.client.post(reverse('index'), {'username': 'maria', 'password': PASSWORD})
        self.assertContains(resp, 'waiting for an administrator')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_wrong_password_does_not_reveal_pending_account(self):
        self._verify()
        resp = self.client.post(reverse('index'), {'username': 'maria', 'password': 'nope'})
        self.assertContains(resp, 'Incorrect username or password')

    def test_admin_approve_action_activates_and_emails(self):
        user = self._verify()
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.login(username='boss', password=PASSWORD)
        self.client.post(reverse('admin:auth_user_changelist'),
                         {'action': 'approve_accounts', '_selected_action': [user.pk]})
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(mail.outbox[-1].to, ['maria@example.com'])
        self.assertIn('approved', mail.outbox[-1].subject)
        self.client.logout()
        resp = self.client.post(reverse('index'), {'username': 'maria', 'password': PASSWORD})
        self.assertRedirects(resp, '/dashboard/', fetch_redirect_response=False)

    def test_approve_action_skips_unverified_accounts(self):
        self.register()
        user = User.objects.get(username='maria')
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.login(username='boss', password=PASSWORD)
        self.client.post(reverse('admin:auth_user_changelist'),
                         {'action': 'approve_accounts', '_selected_action': [user.pk]})
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_in_app_admin_approve_activates_and_emails(self):
        user = self._verify()
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.login(username='boss', password=PASSWORD)

        console = self.client.get(reverse('admin_users'))
        self.assertEqual(console.status_code, 200)
        self.assertContains(console, 'Pending Account Approvals')
        self.assertContains(console, 'Awaiting Approval')

        resp = self.client.post(reverse('admin_users'), {
            'action': 'approve_user',
            'user_id': str(user.pk),
        })
        self.assertRedirects(resp, reverse('admin_users'))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(mail.outbox[-1].to, ['maria@example.com'])
        self.assertIn('approved', mail.outbox[-1].subject)

        self.client.logout()
        login_resp = self.client.post(reverse('index'), {'username': 'maria', 'password': PASSWORD})
        self.assertRedirects(login_resp, '/dashboard/', fetch_redirect_response=False)

    def test_in_app_approve_skips_unverified_accounts(self):
        self.register()
        user = User.objects.get(username='maria')
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.login(username='boss', password=PASSWORD)
        resp = self.client.post(reverse('admin_users'), {
            'action': 'approve_user',
            'user_id': str(user.pk),
        })
        self.assertRedirects(resp, reverse('admin_users'))
        user.refresh_from_db()
        self.assertFalse(user.is_active)

    def test_in_app_reject_pending_account_removes_user(self):
        user = self._verify()
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.login(username='boss', password=PASSWORD)
        resp = self.client.post(reverse('admin_users'), {
            'action': 'reject_user',
            'user_id': str(user.pk),
        })
        self.assertRedirects(resp, reverse('admin_users'))
        self.assertFalse(User.objects.filter(pk=user.pk).exists())

    def test_non_superuser_cannot_approve_or_reject(self):
        pending = self._verify()
        worker = User.objects.create_user('worker', 'worker@example.com', PASSWORD, is_active=True)
        self.client.force_login(worker)
        res_approve = self.client.post(reverse('admin_users'), {
            'action': 'approve_user',
            'user_id': str(pending.pk),
        })
        res_reject = self.client.post(reverse('admin_users'), {
            'action': 'reject_user',
            'user_id': str(pending.pk),
        })
        self.assertEqual(res_approve.status_code, 403)
        self.assertEqual(res_reject.status_code, 403)
        pending.refresh_from_db()
        self.assertFalse(pending.is_active)

    def test_dashboard_and_sidebar_show_pending_approval_count(self):
        self._verify()
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.client.login(username='boss', password=PASSWORD)
        dash = self.client.get(reverse('dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, '1 Awaiting Approval')

    def test_wrong_code_is_rejected_and_locks_after_max_attempts(self):
        self.register()
        right = _code_from_last_email()
        wrong = '000000' if right != '000000' else '111111'
        for _ in range(otp.MAX_ATTEMPTS):
            resp = self.client.post(reverse('verify_email'), {'code': wrong})
            self.assertEqual(resp.status_code, 200)
        # Even the right code fails once locked
        resp = self.client.post(reverse('verify_email'), {'code': right})
        self.assertContains(resp, 'Too many wrong tries')
        self.assertFalse(User.objects.get(username='maria').is_active)

    def test_expired_code_is_rejected(self):
        self.register()
        code = _code_from_last_email()
        EmailVerification.objects.update(created_at=EmailVerification.objects.get().created_at - otp.CODE_TTL - timedelta(seconds=1))
        resp = self.client.post(reverse('verify_email'), {'code': code})
        self.assertContains(resp, 'expired')
        self.assertFalse(User.objects.get(username='maria').is_active)

    def test_resend_respects_cooldown_and_replaces_code(self):
        self.register()
        self.client.post(reverse('resend_verification'))
        self.assertEqual(len(mail.outbox), 1)  # still in cooldown
        v = EmailVerification.objects.get()
        v.created_at -= otp.RESEND_COOLDOWN
        v.save()
        old_code = _code_from_last_email()
        self.client.post(reverse('resend_verification'))
        self.assertEqual(len(mail.outbox), 2)
        new_code = _code_from_last_email()
        if new_code != old_code:
            resp = self.client.post(reverse('verify_email'), {'code': old_code})
            self.assertContains(resp, 'That code isn')

    def test_login_before_verifying_sends_to_verify_page(self):
        self.register()
        self.client.logout()
        resp = self.client.post(reverse('index'), {'username': 'maria', 'password': PASSWORD})
        self.assertRedirects(resp, reverse('verify_email'))

    def test_login_with_wrong_password_does_not_reveal_unverified_account(self):
        self.register()
        resp = self.client.post(reverse('index'), {'username': 'maria', 'password': 'nope'})
        self.assertContains(resp, 'Incorrect username or password')

    def test_inactive_account_without_code_is_not_offered_verification(self):
        User.objects.create_user('old', 'old@example.com', PASSWORD, is_active=False)
        resp = self.client.post(reverse('index'), {'username': 'old', 'password': PASSWORD})
        self.assertNotIn('verify', resp.get('Location', ''))
        self.assertContains(resp, 'waiting for an administrator')

    def test_start_over_deletes_unverified_account(self):
        self.register()
        resp = self.client.post(reverse('cancel_verification'))
        self.assertRedirects(resp, reverse('register'))
        self.assertFalse(User.objects.filter(username='maria').exists())

    def test_verify_page_without_pending_signup_redirects_to_login(self):
        resp = self.client.get(reverse('verify_email'))
        self.assertRedirects(resp, reverse('index'))
