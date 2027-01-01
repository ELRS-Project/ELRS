from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils import timezone
from django.views.generic import TemplateView

from .services import employee_overview, management_overview, manager_overview, manager_summary


class DashboardView(LoginRequiredMixin, TemplateView):
    """Choose the data source before loading any organization-wide statistics."""

    template_name = "dashboard/dashboard.html"

    def get_context_data(self, **kwargs):
        """Keep the original dashboard URL while tailoring content to the signed-in user."""
        context = super().get_context_data(**kwargs)
        user = self.request.user
        today = timezone.localdate()
        params = self.request.GET
        if user.is_admin:
            context.update(management_overview(user, today))
            context.update(manager_summary())
        elif user.is_it_manager:
            if params.get("scope") == "company":
                context.update(management_overview(user, today))
            else:
                context.update(manager_overview(user, today, params))
        else:
            context.update(employee_overview(user, today))
        context["today"] = today
        return context
