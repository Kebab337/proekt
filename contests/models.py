from django.conf import settings
from django.db import models
from django.utils import timezone


class Event(models.Model):
    title = models.CharField(max_length=140)
    description = models.TextField(blank=True, max_length=3000)
    deadline = models.DateTimeField()
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="organized_events",
    )
    jury = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="jury_events", blank=True)

    def is_open(self):
        return timezone.now() < self.deadline

    def __str__(self):
        return self.title


class Entry(models.Model):
    class Kind(models.TextChoices):
        INDIVIDUAL = "individual", "Индивидуальная работа"
        TEAM = "team", "Команда"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="entries")
    kind = models.CharField(max_length=10, choices=Kind)
    label = models.CharField(max_length=140)
    submitter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="contest_entries",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["event", "submitter"], name="one_entry_per_submitter"),
        ]

    @property
    def latest(self):
        return self.submissions.order_by("-pk").first()


class Submission(models.Model):
    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="submissions")
    storage_key = models.CharField(max_length=80, unique=True)
    original_name = models.CharField(max_length=255)
    size = models.PositiveIntegerField()
    accepted_at = models.DateTimeField()


class DeadlineChange(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="deadline_changes")
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    previous_deadline = models.DateTimeField()
    new_deadline = models.DateTimeField()
    changed_at = models.DateTimeField(auto_now_add=True)
