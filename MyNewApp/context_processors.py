import os
from django.contrib.auth.models import User
from MyNewApp.db_router import get_office_definitions


def admin_scope_context(request):
    """Provides system-wide admin metadata and Field Office switcher options to templates."""
    admin_url = '/' + os.getenv('ADMIN_URL', 'manage-portal/').strip('/') + '/'
    user = getattr(request, 'user', None)
    if not (user and user.is_authenticated and user.is_superuser):
        return {
            'is_system_admin': False,
            'admin_portal_url': admin_url,
            'pending_approval_count': 0,
        }

    office_defs = get_office_definitions()
    scope_choices = [('all', 'All Field Offices (System-Wide)')] + [
        (key, label) for key, _, label, _ in office_defs
    ]
    label_map = dict(scope_choices)

    scope = request.session.get('admin_office_scope', 'all') if hasattr(request, 'session') else 'all'
    if scope not in label_map:
        scope = 'all'

    try:
        pending_approval_count = User.objects.using('default').filter(
            is_active=False,
            email_verification__isnull=True,
        ).count()
    except Exception:
        pending_approval_count = 0

    return {
        'is_system_admin': True,
        'admin_portal_url': admin_url,
        'admin_office_scope': scope,
        'admin_office_label': label_map.get(scope, 'All Field Offices (System-Wide)'),
        'admin_office_choices': scope_choices,
        'pending_approval_count': pending_approval_count,
    }
