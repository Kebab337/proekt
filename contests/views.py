import logging
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import DatabaseError, connection, transaction
from django.db.models import F, OuterRef, Subquery
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from .forms import AccountForm, ArchiveForm, DeadlineForm, EntryForm, EventForm
from .models import DeadlineChange, Entry, Event, Submission
from .uploads import archive_storage

logger = logging.getLogger(__name__)


@require_GET
@never_cache
def health_check(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return HttpResponse("Database unavailable", status=503, content_type="text/plain")
    return HttpResponse("OK", content_type="text/plain")


@login_required
@never_cache
@require_GET
def dashboard(request):
    return render(request, "dashboard.html", {
        "organized": request.user.organized_events.order_by("deadline", "pk"),
        "entries": request.user.contest_entries.select_related("event").order_by("event__deadline", "pk"),
        "reviews": request.user.jury_events.order_by("deadline", "pk"),
    })


@login_required
@permission_required("contests.add_event", raise_exception=True)
@never_cache
@require_http_methods(["GET", "POST"])
def create_event(request):
    form = EventForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        event = form.save(commit=False)
        event.organizer = request.user
        event.save()
        messages.success(request, "Мероприятие создано. Приём работ открыт.")
        return redirect("event_detail", event_id=event.pk)
    return render(request, "create_event.html", {"form": form, "time_zone": timezone.get_current_timezone_name()})


def event_page(request, event, *, status=200, **form_overrides):
    is_organizer = event.organizer_id == request.user.pk
    is_jury = event.jury.filter(pk=request.user.pk).exists()
    own_entry = event.entries.filter(submitter=request.user).first()
    if not (is_organizer or is_jury or own_entry):
        raise Http404
    context = {
        "event": event,
        "is_open": event.is_open(),
        "is_organizer": is_organizer,
        "is_jury": is_jury,
        "own_entry": own_entry,
        "latest": own_entry.latest if own_entry else None,
        "archive_form": ArchiveForm(),
        "time_zone": timezone.get_current_timezone_name(),
    }
    if is_organizer:
        context.update(
            entry_form=EntryForm(),
            jury_form=AccountForm(),
            deadline_form=DeadlineForm(),
            jurors=event.jury.order_by("username"),
            deadline_changes=event.deadline_changes.select_related("changed_by").order_by("-pk"),
        )
    if is_organizer or is_jury:
        latest_id = Submission.objects.filter(entry_id=OuterRef("pk")).order_by("-pk").values("pk")[:1]
        entries = list(event.entries.annotate(latest_id=Subquery(latest_id)).order_by("label", "pk"))
        latest_by_id = Submission.objects.in_bulk(entry.latest_id for entry in entries if entry.latest_id)
        context["rows"] = [(entry, latest_by_id.get(entry.latest_id)) for entry in entries]
    context.update(form_overrides)
    return render(request, "event.html", context, status=status)


@login_required
@never_cache
@require_GET
def event_detail(request, event_id):
    return event_page(request, get_object_or_404(Event, pk=event_id))


@login_required
@never_cache
@require_POST
def add_entry(request, event_id):
    event = get_object_or_404(Event, pk=event_id, organizer=request.user)
    form = EntryForm(request.POST)
    if form.is_valid():
        _, created = event.entries.get_or_create(
            submitter=form.cleaned_data["username"],
            defaults={"kind": form.cleaned_data["kind"], "label": form.cleaned_data["label"]},
        )
        if created:
            messages.success(request, "Доступ к сдаче работ выдан.")
            return redirect("event_detail", event_id=event.pk)
        form.add_error("username", "У этого аккаунта уже есть заявка на мероприятие.")
    return event_page(request, event, status=400, entry_form=form)


@login_required
@never_cache
@require_POST
def add_jury(request, event_id):
    event = get_object_or_404(Event, pk=event_id, organizer=request.user)
    form = AccountForm(request.POST)
    if form.is_valid():
        event.jury.add(form.cleaned_data["username"])
        messages.success(request, "Доступ жюри выдан.")
        return redirect("event_detail", event_id=event.pk)
    return event_page(request, event, status=400, jury_form=form)


@login_required
@never_cache
@require_POST
def revoke_jury(request, event_id, user_id):
    event = get_object_or_404(Event, pk=event_id, organizer=request.user)
    event.jury.remove(user_id)
    messages.success(request, "Доступ жюри отозван.")
    return redirect("event_detail", event_id=event.pk)


@login_required
@never_cache
@require_POST
def extend_deadline(request, event_id):
    event = get_object_or_404(Event, pk=event_id, organizer=request.user)
    form = DeadlineForm(request.POST)
    if form.is_valid():
        new_deadline = form.cleaned_data["deadline"]
        with transaction.atomic():
            event = Event.objects.select_for_update().get(pk=event.pk)
            if new_deadline <= max(event.deadline, timezone.now()):
                form.add_error("deadline", "Новый срок должен быть позже текущего срока и текущего времени.")
            else:
                DeadlineChange.objects.create(
                    event=event,
                    changed_by=request.user,
                    previous_deadline=event.deadline,
                    new_deadline=new_deadline,
                )
                event.deadline = new_deadline
                event.save(update_fields=["deadline"])
        if not form.errors:
            messages.success(request, "Дедлайн продлён. Приём работ открыт до нового срока.")
            return redirect("event_detail", event_id=event.pk)
    return event_page(request, event, status=400, deadline_form=form)


@login_required
@never_cache
@require_POST
def submit_archive(request, event_id):
    entry = get_object_or_404(Entry.objects.select_related("event"), event_id=event_id, submitter=request.user)
    event = entry.event
    form = ArchiveForm(request.POST, request.FILES)
    if getattr(request, "archive_too_large", False):
        form.add_error("archive", "Размер ZIP-архива превышает лимит 100 МБ.")
        return event_page(request, event, status=413, archive_form=form)
    if not event.is_open():
        messages.error(request, "Приём работ закрыт.")
        return event_page(request, event, status=409)
    if not form.is_valid():
        return event_page(request, event, status=400, archive_form=form)

    archive = form.cleaned_data["archive"]
    storage = archive_storage()
    key = f"{uuid4().hex}.zip"
    submission = None
    try:
        key = storage.save(key, archive)
        # Serialize acceptance and deadline changes after the archive has been saved.
        with transaction.atomic():
            event = Event.objects.select_for_update().get(pk=event_id)
            accepted_at = timezone.now()
            accepted = accepted_at < event.deadline
            if accepted:
                saved = Submission.objects.create(
                    entry=entry, storage_key=key, original_name=archive.name,
                    size=archive.size, accepted_at=accepted_at,
                )
        if accepted:
            submission = saved
    except OSError:
        logger.exception("Could not store an archive for entry %s", entry.pk)
        messages.error(request, "Сохранить архив не удалось. Попробуйте загрузить его ещё раз.")
        return event_page(request, event, status=503)
    finally:
        if submission is None:
            try:
                storage.delete(key)
            except OSError:
                logger.exception("Could not clean up archive for entry %s", entry.pk)

    if submission is None:
        messages.error(request, "Приём закрылся до завершения загрузки.")
        return event_page(request, event, status=409)
    messages.success(request, f"Работа принята. Номер отправки — {submission.pk}.")
    return redirect("event_detail", event_id=event.pk)


@login_required
@never_cache
@require_GET
def download_archive(request, submission_id):
    latest_id = Submission.objects.filter(entry_id=OuterRef("entry_id")).order_by("-pk").values("pk")[:1]
    available = Submission.objects.filter(entry__event__jury=request.user).annotate(latest_id=Subquery(latest_id))
    submission = get_object_or_404(available, pk=submission_id, latest_id=F("pk"))
    try:
        archive = archive_storage().open(submission.storage_key, "rb")
    except FileNotFoundError as exc:
        raise Http404 from exc
    return FileResponse(archive, as_attachment=True, filename=submission.original_name, content_type="application/zip")
