from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils import timezone
from django.views.generic import TemplateView

from .services import employee_overview, management_overview


class DashboardView(LoginRequiredMixin, TemplateView):
    """Choose the data source before loading any organization-wide statistics."""

    template_name = "dashboard/dashboard.html"

    def get_context_data(self, **kwargs):
        """Keep the original dashboard URL while tailoring content to the signed-in user."""
        context = super().get_context_data(**kwargs)
        user = self.request.user
        today = timezone.localdate()
        overview = management_overview if user.is_it_manager else employee_overview
        context.update(overview(user, today))
        context["today"] = today
        return context
