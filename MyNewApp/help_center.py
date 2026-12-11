"""
Help Center helpers: loading FAQs for the page, picking the category that
matches the page someone came from, and emailing admins about support requests.
FAQ content itself lives in the database (models.FAQ / FAQCategory).
"""
from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import EmailMessage
from django.db.models import Prefetch
from django.urls import reverse

from MyNewApp.models import FAQ, FAQCategory

RELATED_LIMIT = 3

# URL name of the page a person came from -> FAQ category slug to show first.
# Pages not listed here simply show the Help Center without a suggestion.
PAGE_TOPIC = {
    'landing': 'getting-started', 'dashboard': 'getting-started',
    'attendance': 'attendance', 'attendance_saved': 'attendance',
    'child_record': 'children', 'view_child': 'children', 'edit_child': 'children',
    'delete_child': 'children', 'search': 'children',
    'add_flag': 'flags', 'flag_saved': 'flags',
    'report': 'reports', 'attendance_monthly_preview': 'reports',
    'profile': 'account', 'index': 'account', 'register': 'account', 'verify_email': 'account',
    'account_pending': 'account', 'password_reset': 'account', 'password_reset_done': 'account',
}


def load_categories():
    """Categories that have at least one published FAQ, each with .items and per-item .related_items."""
    published = FAQ.objects.filter(is_published=True)
    categories = list(
        FAQCategory.objects.prefetch_related(
            Prefetch('faqs', queryset=published.prefetch_related(
                Prefetch('related', queryset=published, to_attr='related_published'))))
    )
    categories = [c for c in categories if c.faqs.all()]
    for cat in categories:
        cat.items = list(cat.faqs.all())
        for faq in cat.items:
            related = faq.related_published or [f for f in cat.items if f.pk != faq.pk]
            faq.related_items = related[:RELATED_LIMIT]
    return categories


def topic_for(page_name, categories):
    slug = PAGE_TOPIC.get(page_name or '')
    return next((c for c in categories if c.slug == slug), None)


def notify_admins(request, support):
    """Email every superuser about a new support request. Reply goes straight to the person."""
    recipients = list(User.objects.filter(is_superuser=True, is_active=True)
                      .exclude(email='').values_list('email', flat=True))
    if not recipients:
        return
    link = request.build_absolute_uri(reverse('admin:MyNewApp_supportrequest_change', args=[support.pk]))
    EmailMessage(
        subject=f'Help request: {support.topic} — {support.name}',
        body=(
            f'{support.name} <{support.email}> sent a message from the Help Center.\n\n'
            f'Topic: {support.topic}\n'
            f'Came from: {support.page or "unknown"}\n'
            f'Account: {support.user.username if support.user else "not logged in"}\n\n'
            f'{support.message}\n\n'
            f'Reply to this email to answer them. Mark it resolved here:\n{link}\n\n'
            f'— CDC Care Tracker'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=recipients,
        reply_to=[support.email],
    ).send(fail_silently=True)  # the request is saved either way; admins also see it in the admin
