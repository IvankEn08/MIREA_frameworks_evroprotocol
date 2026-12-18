from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, UpdateView, TemplateView

from .forms import ProfileForm, RegistrationForm


class RegisterView(CreateView):
    form_class = RegistrationForm
    template_name = "users/form.html"
    extra_context = {"heading": "Регистрация"}
    success_url = reverse_lazy("users:register_done")

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        return response


class ProfileView(LoginRequiredMixin, UpdateView):
    form_class = ProfileForm
    template_name = "users/form.html"
    extra_context = {"heading": "Профиль"}
    success_url = reverse_lazy("users:profile")

    def get_object(self, queryset=None):
        return self.request.user


class AboutView(TemplateView):
    template_name = "users/about.html"


class RegisterDoneView(LoginRequiredMixin, TemplateView):
    template_name = "users/register_done.html"
