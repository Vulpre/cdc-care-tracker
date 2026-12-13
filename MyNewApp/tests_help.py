from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from MyNewApp.models import FAQ, FAQCategory, SupportRequest

PASSWORD = 'Sunflower-Garden-42'


class HelpCenterTests(TestCase):
    """FAQ content comes from migration 0013, which also runs for the test database."""

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)

    def test_public_help_page_lists_categories_and_answers(self):
        resp = self.client.get(reverse('help'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'auth_base.html')  # visitors get the glass layout
        for cat in FAQCategory.objects.all():
            self.assertContains(resp, f'id="{cat.slug}"')
        faq = FAQ.objects.get(question__startswith='I forgot my password')
        self.assertContains(resp, f'id="faq-{faq.pk}"')
        self.assertContains(resp, 'Forgot password?')  # answer text is on the page

    def test_logged_in_help_page_uses_app_shell(self):
        self.client.login(username='boss', password=PASSWORD)
        resp = self.client.get(reverse('help'))
        self.assertTemplateUsed(resp, 'base.html')
        self.assertContains(resp, 'aria-current="page"><i class="fa-solid fa-circle-question"')  # sidebar item active

    def test_unpublished_faqs_and_empty_categories_are_hidden(self):
        faq = FAQ.objects.get(question__startswith='How do I log out')
        faq.is_published = False
        faq.save()
        empty = FAQCategory.objects.create(name='Empty', slug='empty')
        resp = self.client.get(reverse('help'))
        self.assertNotContains(resp, f'id="faq-{faq.pk}"')
        self.assertNotContains(resp, f'id="{empty.slug}"')

    def test_related_questions_use_explicit_links_or_same_category(self):
        resp = self.client.get(reverse('help'))
        cats = {c.slug: c for c in resp.context['categories']}
        code = next(f for f in cats['account'].items if f.question.startswith("I didn't get"))
        self.assertEqual([f.question for f in code.related_items],
                         [f.question for f in code.related.all()][:3])
        logout = next(f for f in cats['account'].items if f.question.startswith('How do I log out'))
        self.assertTrue(logout.related_items)  # no explicit links: falls back to same category
        self.assertTrue(all(f.category_id == logout.category_id and f.pk != logout.pk for f in logout.related_items))

    def test_page_context_suggests_matching_topic(self):
        resp = self.client.get(reverse('help') + '?from=attendance')
        self.assertEqual(resp.context['topic'].slug, 'attendance')
        self.assertContains(resp, 'Help with daily attendance')
        self.assertIsNone(self.client.get(reverse('help') + '?from=nonsense').context['topic'])

    def test_help_is_linked_from_landing_login_and_app_pages(self):
        self.assertContains(self.client.get(reverse('landing')), '/help/?from=landing')
        self.assertContains(self.client.get(reverse('index')), '/help/?from=index')
        self.assertContains(self.client.get(reverse('register')), '/help/?from=register')
        self.client.login(username='boss', password=PASSWORD)
        resp = self.client.get(reverse('profile'))
        self.assertContains(resp, '/help/?from=profile', count=2)  # sidebar + mobile top bar

    def test_visitor_can_contact_support(self):
        resp = self.client.post(reverse('help') + '?from=index', {
            'name': 'Ana Cruz', 'email': 'ana@example.com', 'topic': 'Account or logging in',
            'message': 'I never received my verification code.', 'page': 'index'})
        self.assertRedirects(resp, reverse('help') + '?sent=1#contact', fetch_redirect_response=False)
        req = SupportRequest.objects.get()
        self.assertEqual((req.email, req.page, req.user), ('ana@example.com', 'index', None))
        self.assertEqual(mail.outbox[-1].to, ['boss@example.com'])
        self.assertEqual(mail.outbox[-1].reply_to, ['ana@example.com'])
        self.assertIn(reverse('admin:MyNewApp_supportrequest_change', args=[req.pk]), mail.outbox[-1].body)
        self.assertContains(self.client.get(reverse('help') + '?sent=1'), 'Message sent.')

    def test_logged_in_user_details_are_filled_in(self):
        user = User.objects.create_user('maria', 'maria@example.com', PASSWORD, first_name='Maria', last_name='Santos')
        self.client.login(username='maria', password=PASSWORD)
        self.assertContains(self.client.get(reverse('help')), 'maria@example.com')
        self.client.post(reverse('help'), {'name': 'Maria Santos', 'email': 'maria@example.com',
                                           'topic': 'Reports', 'message': 'The PDF will not download for me.'})
        self.assertEqual(SupportRequest.objects.get().user, user)

    def test_invalid_contact_form_shows_errors(self):
        resp = self.client.post(reverse('help'), {'name': '', 'email': 'nope', 'topic': 'Reports', 'message': 'short'})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Enter your name.')
        self.assertContains(resp, 'Enter an email like name@example.com.')
        self.assertContains(resp, 'at least 10 characters')
        self.assertFalse(SupportRequest.objects.exists())

    def test_second_message_within_a_minute_is_refused(self):
        data = {'name': 'Ana', 'email': 'ana@example.com', 'topic': 'Reports', 'message': 'First message here.'}
        self.client.post(reverse('help'), data)
        resp = self.client.post(reverse('help'), dict(data, message='Second message here.'))
        self.assertContains(resp, 'wait a minute')
        self.assertEqual(SupportRequest.objects.count(), 1)

    def test_honeypot_submissions_are_dropped(self):
        resp = self.client.post(reverse('help'), {'name': 'Bot', 'email': 'bot@example.com', 'topic': 'Reports',
                                                  'message': 'Buy cheap things now!!', 'website': 'spam.example'})
        self.assertEqual(resp.status_code, 302)
        self.assertFalse(SupportRequest.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_admin_can_manage_faqs_and_requests(self):
        self.client.login(username='boss', password=PASSWORD)
        for name in ('faq', 'faqcategory', 'supportrequest'):
            self.assertEqual(self.client.get(reverse(f'admin:MyNewApp_{name}_changelist')).status_code, 200)
        cat = FAQCategory.objects.get(slug='reports')
        resp = self.client.post(reverse('admin:MyNewApp_faq_add'), {
            'category': cat.pk, 'question': 'Can I export a whole year at once?',
            'answer': 'Not yet. Export each month separately.', 'keywords': 'year annual',
            'order': 99, 'is_published': 'on'})
        self.assertEqual(resp.status_code, 302)
        self.assertContains(self.client.get(reverse('help')), 'Can I export a whole year at once?')
