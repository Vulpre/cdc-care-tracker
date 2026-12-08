"""
Admin approval of new accounts.

After a person verifies their email the account stays inactive (is_active=False)
until an administrator approves it in the Django admin. "Waiting for approval"
means: inactive, and no pending email code (see views._is_unverified).
"""
from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.urls import reverse

from MyNewApp.models import EmailVerification


def is_awaiting_approval(user):
    return (user is not None and not user.is_active
            and not EmailVerification.objects.filter(user=user).exists())


def notify_admins(request, user):
    """Email every superuser that a verified account is waiting for approval."""
    recipients = list(User.objects.filter(is_superuser=True, is_active=True)
                      .exclude(email='').values_list('email', flat=True))
    if not recipients:
        return
    try:
        office = user.profile.get_field_office_display()
    except Exception:
        office = 'not set'
    link = request.build_absolute_uri(reverse('admin:auth_user_change', args=[user.pk]))
    send_mail(
        subject=f'New account waiting for approval: {user.get_full_name() or user.username}',
        message=(
            f'{user.get_full_name() or user.username} created an account and verified their email.\n\n'
            f'Username: {user.username}\n'
            f'Email: {user.email}\n'
            f'Field office: {office}\n\n'
            f'Review and approve it here (tick "Active", then save):\n{link}\n\n'
            f'— CDC Care Tracker'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=recipients,
        fail_silently=True,  # the sign-up must not fail because an admin email bounced
    )


def notify_approved(request, user):
    """Tell the person their account is approved and they can log in."""
    if not user.email:
        return
    send_mail(
        subject='Your CDC Care Tracker account is approved',
        message=(
            f'Hi {user.first_name or user.username},\n\n'
            f'An administrator approved your account. You can log in now:\n'
            f'{request.build_absolute_uri(reverse("index"))}\n\n'
            f'— CDC Care Tracker'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )
