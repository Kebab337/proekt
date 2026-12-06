from datetime import timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from django.contrib.auth import get_user_model
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Entry, Event, Submission


def zip_bytes(content):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("README.txt", content)
    return buffer.getvalue()


class SubmissionWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.organizer = users.create_superuser("organizer", password="temporary-test-password")
        cls.captain = users.create_user("captain")
        cls.juror = users.create_user("juror")
        cls.other_user = users.create_user("other")
        cls.event = Event.objects.create(
            title="Тестовый хакатон", organizer=cls.organizer, deadline=timezone.now() + timedelta(hours=1),
        )
        cls.event.jury.add(cls.juror)
        cls.entry = Entry.objects.create(event=cls.event, submitter=cls.captain, kind=Entry.Kind.TEAM, label="Вектор")

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.enterContext(override_settings(ARCHIVE_ROOT=Path(self.directory.name)))
        self.client.force_login(self.captain)
        self.submit_url = reverse("archive_submit", args=[self.event.pk])
        self.detail_url = reverse("event_detail", args=[self.event.pk])

    def upload(self, content=b"work", name="project.zip"):
        return self.client.post(self.submit_url, {"archive": SimpleUploadedFile(name, zip_bytes(content))})

    def test_confirmation_and_latest_archive_download(self):
        self.assertRedirects(self.upload(b"original"), self.detail_url)
        first = self.entry.latest
        self.assertRedirects(self.upload(b"new version", name="проект.zip"), self.detail_url)
        latest = self.entry.latest
        page = self.client.get(self.detail_url)
        self.assertContains(page, "проект.zip")
        self.assertContains(page, f"Отправка №{latest.pk}")
        self.assertNotContains(page, "Скачать ZIP")
        latest_url = reverse("archive_download", args=[latest.pk])
        self.assertEqual(self.client.get(latest_url).status_code, 404)
        self.client.force_login(self.juror)
        self.assertContains(self.client.get(self.detail_url), latest_url)
        self.assertEqual(self.client.get(reverse("archive_download", args=[first.pk])).status_code, 404)
        response = self.client.get(latest_url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Disposition"].startswith("attachment;"))
        with ZipFile(BytesIO(b"".join(response.streaming_content))) as archive:
            self.assertEqual(archive.read("README.txt"), b"new version")
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.get(latest_url).status_code, 404)
        self.client.post(reverse("jury_revoke", args=[self.event.pk, self.juror.pk]))
        self.client.force_login(self.juror)
        self.assertEqual(self.client.get(latest_url).status_code, 404)

    def test_unassigned_user_cannot_access_event_submit_or_extend(self):
        self.client.force_login(self.other_user)
        self.assertEqual(self.client.get(self.detail_url).status_code, 404)
        self.assertEqual(self.upload().status_code, 404)
        self.assertEqual(self.client.post(reverse("deadline_extend", args=[self.event.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("event_create")).status_code, 403)

    def test_invalid_or_oversized_archive_preserves_previous_version(self):
        self.upload()
        previous = self.entry.latest
        response = self.client.post(self.submit_url, {"archive": SimpleUploadedFile("fake.zip", b"not a zip")})
        self.assertContains(response, "Выберите файл в формате ZIP.", status_code=400)
        with override_settings(MAX_ARCHIVE_BYTES=500):
            response = self.upload(b"x" * 1000)
        self.assertContains(response, "Размер ZIP-архива превышает лимит", status_code=413)
        self.assertEqual(self.entry.latest.pk, previous.pk)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [Path(self.directory.name) / previous.storage_key])

    def test_deadline_expiring_during_save_discards_late_upload(self):
        self.upload()
        previous = self.entry.latest
        save = FileSystemStorage.save

        def save_then_close(storage, *args, **kwargs):
            key = save(storage, *args, **kwargs)
            Event.objects.filter(pk=self.event.pk).update(deadline=timezone.now() - timedelta(seconds=1))
            return key

        with patch.object(FileSystemStorage, "save", save_then_close):
            self.assertEqual(self.upload(b"late").status_code, 409)
        self.assertEqual(self.entry.latest.pk, previous.pk)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [Path(self.directory.name) / previous.storage_key])

    def test_organizer_reopens_closed_event_and_logs_change(self):
        old_deadline = timezone.now() - timedelta(minutes=1)
        Event.objects.filter(pk=self.event.pk).update(deadline=old_deadline)
        self.assertEqual(self.upload().status_code, 409)
        self.assertFalse(Submission.objects.exists())
        self.client.force_login(self.organizer)
        new_deadline = timezone.localtime() + timedelta(hours=2)
        response = self.client.post(reverse("deadline_extend", args=[self.event.pk]), {
            "deadline": new_deadline.strftime("%Y-%m-%dT%H:%M"),
        })
        self.assertRedirects(response, self.detail_url)
        self.event.refresh_from_db()
        self.assertTrue(self.event.is_open())
        change = self.event.deadline_changes.get()
        self.assertEqual(change.previous_deadline, old_deadline)
        self.assertEqual(change.new_deadline, self.event.deadline)
        self.assertEqual(change.changed_by, self.organizer)
        self.client.force_login(self.captain)
        self.assertRedirects(self.upload(), self.detail_url)

    def test_organizer_creates_event_and_assigns_accounts(self):
        self.client.logout()
        self.assertRedirects(self.client.post(reverse("login"), {
            "username": self.organizer.username, "password": "temporary-test-password",
        }), reverse("dashboard"))
        future = timezone.localtime() + timedelta(hours=2)
        response = self.client.post(reverse("event_create"), {
            "title": "Олимпиада", "description": "Правила", "deadline": future.strftime("%Y-%m-%dT%H:%M"),
        })
        event = Event.objects.get(title="Олимпиада")
        detail_url = reverse("event_detail", args=[event.pk])
        self.assertRedirects(response, detail_url)
        self.assertRedirects(self.client.post(reverse("entry_add", args=[event.pk]), {
            "kind": "individual", "label": "Анна", "username": self.other_user.username,
        }), detail_url)
        self.assertRedirects(self.client.post(reverse("jury_add", args=[event.pk]), {
            "username": self.juror.username,
        }), detail_url)
        self.assertEqual(event.entries.get().submitter, self.other_user)
        self.assertEqual(event.jury.get(), self.juror)
