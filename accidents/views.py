from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, CharField, Count, Q, Value, When
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.core.exceptions import PermissionDenied
from django.views.generic import CreateView, DetailView, ListView, UpdateView
from django.views.decorators.http import require_POST

from .forms import (
    AccidentFilterForm,
    AccidentCommentForm,
    AccidentForm,
    AccidentPhotoForm,
    ParticipantEntryForm,
)
from .models import Accident, AccidentOwnership, EmergencyMessage, Participant, Vehicle


def can_change(request, accident):
    if not request.user.is_authenticated:
        return False
    if request.user.is_staff or request.user.has_perm(
        "accidents.manage_any_accident"
    ):
        return True
    return AccidentOwnership.objects.filter(
        accident=accident, user=request.user
    ).exists()


class DataMixin:
    """Общие данные классовых представлений карточки ДТП."""

    def get_success_url(self):
        return reverse("accidents:detail", kwargs={"accident_id": self.object.pk})


class AccidentListView(DataMixin, ListView):
    model = Accident
    template_name = "accidents/accident_list.html"
    context_object_name = "accidents"
    paginate_by = 9

    def get_filter_form(self):
        if not hasattr(self, "filter_form"):
            self.filter_form = AccidentFilterForm(self.request.GET or None)
        return self.filter_form

    def get_queryset(self):
        accidents = Accident.objects.annotate(
            participant_count=Count("participants", distinct=True),
            severity_label=Case(
                When(
                    Q(has_injured=True) | Q(has_fire=True),
                    then=Value("Повышенная опасность"),
                ),
                default=Value("Без пострадавших"),
                output_field=CharField(),
            ),
        )
        form = self.get_filter_form()
        if form.is_valid():
            data = form.cleaned_data
            if data["severity"] == "emergency":
                accidents = accidents.filter(Q(has_injured=True) | Q(has_fire=True))
            elif data["severity"] == "regular":
                accidents = accidents.filter(has_injured=False, has_fire=False)
            elif data["severity"] == "injured":
                accidents = accidents.filter(has_injured=True)
            elif data["severity"] == "fire":
                accidents = accidents.filter(has_fire=True)
            if data["location"]:
                accidents = accidents.filter(location__icontains=data["location"])
            if data["status"]:
                accidents = accidents.filter(status=data["status"])
            if data["hide_cancelled"]:
                accidents = accidents.exclude(status=Accident.STATUS_CANCELLED)
        return accidents.order_by("-occurred_at", "-id")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET.copy()
        params.pop("page", None)
        context.update(
            filter_form=self.get_filter_form(), query_params=params.urlencode()
        )
        return context


class AccidentDetailView(DataMixin, DetailView):
    model = Accident
    pk_url_kwarg = "accident_id"
    context_object_name = "accident"
    template_name = "accidents/accident_detail.html"

    def get_queryset(self):
        return Accident.objects.annotate(
            participant_count=Count("participants", distinct=True)
        ).prefetch_related(
            "participants__vehicle", "messages", "photos", "comments__author"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(
            participant_form=ParticipantEntryForm(),
            photo_form=AccidentPhotoForm(),
            comment_form=AccidentCommentForm(),
            can_change=can_change(self.request, self.object),
        )
        return context


@login_required
@require_POST
def accident_comment_add(request, accident_id):
    accident = get_object_or_404(Accident, pk=accident_id)
    form = AccidentCommentForm(request.POST)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.accident = accident
        comment.author = request.user
        comment.save()
        messages.success(request, "Комментарий добавлен.")
    else:
        messages.error(request, "Не удалось сохранить комментарий: проверьте текст.")
    return redirect("accidents:detail", accident_id=accident.pk)


class AccidentFormMixin(DataMixin):
    model = Accident
    form_class = AccidentForm
    template_name = "accidents/accident_form.html"

    def get_photo_form(self):
        if not hasattr(self, "photo_form"):
            self.photo_form = AccidentPhotoForm(
                self.request.POST if self.request.method == "POST" else None,
                self.request.FILES if self.request.method == "POST" else None,
            )
        return self.photo_form

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["photo_form"] = self.get_photo_form()
        return context

    def form_valid(self, form):
        photo_form = self.get_photo_form()
        if not photo_form.is_valid():
            return self.form_invalid(form)
        with transaction.atomic():
            self.object = form.save()
            photo = photo_form.save(commit=False)
            photo.accident = self.object
            if photo.image:
                photo.save()
        return redirect(self.get_success_url())


class AccidentCreateView(LoginRequiredMixin, AccidentFormMixin, CreateView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["mode"] = "create"
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        AccidentOwnership.objects.create(accident=self.object, user=self.request.user)
        messages.success(self.request, f"ДТП №{self.object.pk} зарегистрировано.")
        return response


class AccidentUpdateView(LoginRequiredMixin, AccidentFormMixin, UpdateView):
    pk_url_kwarg = "accident_id"

    def get_object(self, queryset=None):
        obj = super().get_object(queryset)
        if not can_change(self.request, obj):
            raise PermissionDenied("Изменять запись может её автор или администратор.")
        return obj

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(mode="edit", accident=self.object)
        return context

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, f"Сведения о ДТП №{self.object.pk} обновлены.")
        return response


def accident_list(request):
    filter_form = AccidentFilterForm(request.GET or None)
    accidents = Accident.objects.annotate(
        participant_count=Count("participants", distinct=True),
        severity_label=Case(
            When(
                Q(has_injured=True) | Q(has_fire=True),
                then=Value("Повышенная опасность"),
            ),
            default=Value("Без пострадавших"),
            output_field=CharField(),
        ),
    )
    if filter_form.is_valid():
        severity = filter_form.cleaned_data["severity"]
        location = filter_form.cleaned_data["location"]
        status = filter_form.cleaned_data["status"]
        hide_cancelled = filter_form.cleaned_data["hide_cancelled"]
        if severity == "emergency":
            accidents = accidents.filter(Q(has_injured=True) | Q(has_fire=True))
        elif severity == "regular":
            accidents = accidents.filter(has_injured=False, has_fire=False)
        elif severity == "injured":
            accidents = accidents.filter(has_injured=True)
        elif severity == "fire":
            accidents = accidents.filter(has_fire=True)
        if location:
            accidents = accidents.filter(location__icontains=location)
        if status:
            accidents = accidents.filter(status=status)
        if hide_cancelled:
            accidents = accidents.exclude(status=Accident.STATUS_CANCELLED)
    page_obj = Paginator(accidents.order_by("-occurred_at", "-id"), 9).get_page(
        request.GET.get("page")
    )
    query_params = request.GET.copy()
    query_params.pop("page", None)
    return render(
        request,
        "accidents/accident_list.html",
        {
            "accidents": page_obj.object_list,
            "page_obj": page_obj,
            "filter_form": filter_form,
            "query_params": query_params.urlencode(),
        },
    )


def accident_detail(request, accident_id):
    accident = (
        Accident.objects.annotate(
            participant_count=Count("participants", distinct=True)
        )
        .prefetch_related("participants__vehicle", "messages", "photos")
        .filter(pk=accident_id)
        .first()
    )
    if accident is None:
        raise Http404("ДТП не найдено")
    return render(
        request,
        "accidents/accident_detail.html",
        {
            "accident": accident,
            "participant_form": ParticipantEntryForm(),
            "photo_form": AccidentPhotoForm(),
        },
    )


def accident_search(request):
    filter_form = AccidentFilterForm(request.GET or None)
    accidents = Accident.objects.none()
    if filter_form.is_valid() and request.GET:
        severity = filter_form.cleaned_data["severity"]
        location = filter_form.cleaned_data["location"]
        status = filter_form.cleaned_data["status"]
        hide_cancelled = filter_form.cleaned_data["hide_cancelled"]
        accidents = Accident.objects.all()
        if severity == "emergency":
            accidents = accidents.filter(Q(has_injured=True) | Q(has_fire=True))
        elif severity == "regular":
            accidents = accidents.filter(has_injured=False, has_fire=False)
        elif severity == "injured":
            accidents = accidents.filter(has_injured=True)
        elif severity == "fire":
            accidents = accidents.filter(has_fire=True)
        if location:
            accidents = accidents.filter(location__icontains=location)
        if status:
            accidents = accidents.filter(status=status)
        if hide_cancelled:
            accidents = accidents.exclude(status=Accident.STATUS_CANCELLED)
        accidents = accidents.order_by("-occurred_at", "-id")
    return render(
        request,
        "accidents/accident_search.html",
        {
            "accidents": accidents,
            "filter_form": filter_form,
            "searched": bool(request.GET),
        },
    )


def accident_create(request):
    form = AccidentForm(request.POST if request.method == "POST" else None)
    photo_form = AccidentPhotoForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid() and photo_form.is_valid():
        with transaction.atomic():
            accident = form.save()
            photo = photo_form.save(commit=False)
            photo.accident = accident
            if photo.image:
                photo.save()
        messages.success(request, f"ДТП №{accident.pk} зарегистрировано.")
        return redirect("accidents:detail", accident_id=accident.pk)
    return render(
        request,
        "accidents/accident_form.html",
        {"form": form, "photo_form": photo_form, "mode": "create"},
    )


def accident_edit(request, accident_id):
    accident = get_object_or_404(Accident, pk=accident_id)
    form = AccidentForm(
        request.POST if request.method == "POST" else None,
        instance=accident,
    )
    photo_form = AccidentPhotoForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid() and photo_form.is_valid():
        with transaction.atomic():
            updated_accident = form.save()
            photo = photo_form.save(commit=False)
            photo.accident = updated_accident
            if photo.image:
                photo.save()
        messages.success(request, f"Сведения о ДТП №{accident.pk} обновлены.")
        return redirect("accidents:detail", accident_id=accident.pk)
    return render(
        request,
        "accidents/accident_form.html",
        {"form": form, "photo_form": photo_form, "mode": "edit", "accident": accident},
    )


@login_required
def participant_add(request, accident_id):
    accident = get_object_or_404(Accident, pk=accident_id)
    if not can_change(request, accident):
        raise PermissionDenied
    form = ParticipantEntryForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            data = form.cleaned_data
            vehicle = Vehicle.objects.filter(
                plate_number__iexact=data["plate_number"]
            ).first()
            if vehicle is None:
                vehicle = Vehicle.objects.create(
                    plate_number=data["plate_number"],
                    brand=data["brand"],
                    model=data["vehicle_model"],
                )
            Participant.objects.create(
                accident=accident,
                vehicle=vehicle,
                full_name=data["full_name"],
                phone=data["phone"],
            )
        messages.success(request, "Участник и его автомобиль добавлены в карточку ДТП.")
        return redirect("accidents:detail", accident_id=accident.pk)
    return render(
        request,
        "accidents/participant_form.html",
        {"form": form, "accident": accident},
    )


@login_required
def accident_photo_add(request, accident_id):
    accident = get_object_or_404(Accident, pk=accident_id)
    if not can_change(request, accident):
        raise PermissionDenied
    form = AccidentPhotoForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        if not form.cleaned_data["image"]:
            form.add_error("image", "Выберите изображение для загрузки.")
            return render(
                request,
                "accidents/photo_form.html",
                {"form": form, "accident": accident},
            )
        photo = form.save(commit=False)
        photo.accident = accident
        photo.save()
        messages.success(request, "Фотография добавлена к материалам ДТП.")
        return redirect("accidents:detail", accident_id=accident.pk)
    return render(
        request,
        "accidents/photo_form.html",
        {"form": form, "accident": accident},
    )


@require_POST
@login_required
def accident_cancel(request, accident_id):
    accident = get_object_or_404(Accident, pk=accident_id)
    if not can_change(request, accident):
        raise PermissionDenied
    if accident.status != Accident.STATUS_CANCELLED:
        accident.status = Accident.STATUS_CANCELLED
        accident.save(update_fields=["status"])
        messages.success(
            request,
            f"Регистрация ДТП №{accident.pk} отменена. Запись сохранена в журнале.",
        )
    return redirect("accidents:list")


def participant_list(request):
    participants = Participant.objects.select_related("accident", "vehicle").order_by(
        "-accident__occurred_at", "full_name"
    )
    return render(
        request,
        "accidents/participant_list.html",
        {"participants": participants},
    )


def statistics(request):
    category_expression = Case(
        When(
            Q(has_injured=True) | Q(has_fire=True),
            then=Value("Повышенная опасность"),
        ),
        default=Value("Без пострадавших"),
        output_field=CharField(),
    )
    by_category = (
        Accident.objects.annotate(category=category_expression)
        .values("category")
        .annotate(accident_count=Count("id"))
        .order_by("-accident_count", "category")
    )
    by_location = (
        Accident.objects.values("location")
        .annotate(accident_count=Count("id"))
        .filter(accident_count__gte=1)
        .order_by("-accident_count", "location")
    )
    totals = Accident.objects.aggregate(
        total=Count("id"),
        emergencies=Count("id", filter=Q(has_injured=True) | Q(has_fire=True)),
        closed=Count("id", filter=Q(status=Accident.STATUS_CLOSED)),
    )
    messages_by_service = (
        EmergencyMessage.objects.values("service_name")
        .annotate(message_count=Count("id"))
        .order_by("-message_count", "service_name")
    )
    context = {
        "by_category": by_category,
        "by_location": by_location,
        "totals": totals,
        "messages_by_service": messages_by_service,
    }
    return render(request, "accidents/statistics.html", context)
