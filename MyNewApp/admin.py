from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
# pyrefly: ignore [missing-import]
from MyNewApp.models import (Child, AboutMe, MyModel, TestModel, Attendance, Flag, UserProfile,
                             EmailVerification, FAQCategory, FAQ, SupportRequest)
from MyNewApp import approval
from django.contrib import messages


# ── UserProfile inline — shown inside the User edit page ─────
class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name = 'Field Office Assignment'
    verbose_name_plural = 'Field Office Assignment'
    fields = ('field_office',)


# ── Extended User admin ───────────────────────────────────────
class UserAdmin(BaseUserAdmin):
    inlines = (UserProfileInline,)
    list_display  = ('username', 'email', 'first_name', 'last_name', 'get_field_office', 'is_staff', 'is_active')
    list_filter   = ('is_staff', 'is_superuser', 'is_active', 'profile__field_office')
    search_fields = ('username', 'email', 'first_name', 'last_name', 'profile__field_office')
    actions = ['approve_accounts']

    @admin.action(description='Approve selected accounts')
    def approve_accounts(self, request, queryset):
        approved = skipped = 0
        for user in queryset.filter(is_active=False):
            if EmailVerification.objects.filter(user=user).exists():
                skipped += 1  # hasn't verified their email yet
                continue
            user.is_active = True
            user.save(update_fields=['is_active'])
            approval.notify_approved(request, user)
            approved += 1
        if approved:
            self.message_user(request, f'Approved {approved} account(s). Each person was emailed.', messages.SUCCESS)
        if skipped:
            self.message_user(request, f"Skipped {skipped} account(s) that haven't verified their email yet.", messages.WARNING)
        if not approved and not skipped:
            self.message_user(request, 'No accounts waiting for approval were selected.', messages.INFO)

    def save_model(self, request, obj, form, change):
        # Ticking "Active" on a user who was waiting for approval counts as approving them.
        was_waiting = change and approval.is_awaiting_approval(User.objects.get(pk=obj.pk))
        super().save_model(request, obj, form, change)
        if was_waiting and obj.is_active:
            approval.notify_approved(request, obj)

    @admin.display(description='Field Office')
    def get_field_office(self, obj):
        try:
            return obj.profile.get_field_office_display()
        except UserProfile.DoesNotExist:
            return '—'


# Unregister the default User admin and register the extended one
admin.site.unregister(User)
admin.site.register(User, UserAdmin)


# ── UserProfile standalone admin ─────────────────────────────
@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display  = ('user', 'get_full_name', 'field_office')
    list_filter   = ('field_office',)
    search_fields = ('user__username', 'user__first_name', 'user__last_name', 'user__email')
    autocomplete_fields = ('user',)

    @admin.display(description='Full Name')
    def get_full_name(self, obj):
        return obj.user.get_full_name() or '—'



@admin.register(Child)
class ChildAdmin(admin.ModelAdmin):
    list_display = ('first_name', 'last_name', 'date_of_birth', 'gender', 'barangay', 'nutritional_status', 'user_id')
    search_fields = ('first_name', 'last_name', 'barangay', 'address')
    list_filter = ('gender', 'nutritional_status')

@admin.register(AboutMe)
class AboutMeAdmin(admin.ModelAdmin):
    list_display  = ('full_name', 'initials', 'course', 'year_section', 'role', 'updated_at')
    search_fields = ('full_name',)
    fieldsets = (
        ('Personal Info', {
            'fields': ('full_name', 'initials', 'course', 'year_section', 'role')
        }),
        ('Content', {
            'fields': ('bio', 'skills')
        }),
    )

@admin.register(MyModel)
class MyModelAdmin(admin.ModelAdmin):
    list_display  = ('name', 'age', 'email', 'phone_number', 'created_at')
    search_fields = ('name', 'email', 'phone_number')

@admin.register(TestModel)
class TestModelAdmin(admin.ModelAdmin):
    list_display  = ('title', 'number', 'is_active', 'created_at')
    search_fields = ('title',)
    list_filter   = ('is_active',)



@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display  = ('child', 'date', 'status', 'created_at')
    search_fields = ('child__first_name', 'child__last_name')
    list_filter   = ('status', 'date')

@admin.register(Flag)
class FlagAdmin(admin.ModelAdmin):
    list_display  = ('child', 'flag_type', 'is_resolved', 'created_at')
    search_fields = ('child__first_name', 'child__last_name', 'note')
    list_filter   = ('flag_type', 'is_resolved')





# ── Help Center ──────────────────────────────────────────────
class FAQInline(admin.TabularInline):
    model = FAQ
    fields = ('question', 'order', 'is_popular', 'is_published')
    extra = 0
    show_change_link = True


@admin.register(FAQCategory)
class FAQCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'icon', 'order', 'faq_count')
    list_editable = ('order',)
    prepopulated_fields = {'slug': ('name',)}
    inlines = (FAQInline,)

    @admin.display(description='Questions')
    def faq_count(self, obj):
        return obj.faqs.count()


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ('question', 'category', 'order', 'is_popular', 'is_published', 'updated_at')
    list_editable = ('order', 'is_popular', 'is_published')
    list_filter = ('category', 'is_popular', 'is_published')
    search_fields = ('question', 'answer', 'keywords')
    filter_horizontal = ('related',)
    fieldsets = (
        (None, {'fields': ('category', 'question', 'answer', 'keywords')}),
        ('Display', {'fields': ('order', 'is_popular', 'is_published', 'related')}),
    )


@admin.register(SupportRequest)
class SupportRequestAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'name', 'email', 'topic', 'page', 'is_resolved')
    list_filter = ('is_resolved', 'topic')
    list_editable = ('is_resolved',)
    search_fields = ('name', 'email', 'message')
    readonly_fields = ('user', 'name', 'email', 'topic', 'message', 'page', 'created_at')
    actions = ['mark_resolved']

    @admin.action(description='Mark selected as resolved')
    def mark_resolved(self, request, queryset):
        self.message_user(request, f'Marked {queryset.update(is_resolved=True)} request(s) resolved.')
