from pathlib import PurePosixPath
from zipfile import is_zipfile

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Entry, Event

DATETIME_FORMAT = "%Y-%m-%dT%H:%M"


def deadline_field(label):
    return forms.DateTimeField(
        label=label,
        input_formats=[DATETIME_FORMAT],
        widget=forms.DateTimeInput(format=DATETIME_FORMAT, attrs={"type": "datetime-local"}),
    )


class EventForm(forms.ModelForm):
    deadline = deadline_field("Дедлайн")

    class Meta:
        model = Event
        fields = ["title", "description", "deadline"]
        labels = {"title": "Название мероприятия", "description": "Правила и описание"}
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_deadline(self):
        deadline = self.cleaned_data["deadline"]
        if deadline <= timezone.now():
            raise forms.ValidationError("Укажите срок в будущем.")
        return deadline


class DeadlineForm(forms.Form):
    deadline = deadline_field("Новый дедлайн")


class AccountForm(forms.Form):
    username = forms.CharField(label="Логин", max_length=150)

    def clean_username(self):
        user = get_user_model().objects.filter(username=self.cleaned_data["username"], is_active=True).first()
        if user is None:
            raise forms.ValidationError("Активный аккаунт с таким логином не найден.")
        return user


class EntryForm(AccountForm):
    kind = forms.ChoiceField(label="Формат участия", choices=Entry.Kind.choices)
    label = forms.CharField(label="Имя участника или название команды", max_length=140)
    username = forms.CharField(label="Логин участника или капитана", max_length=150)
    field_order = ["kind", "label", "username"]


class ArchiveForm(forms.Form):
    archive = forms.FileField(label="ZIP-архив", widget=forms.ClearableFileInput(attrs={"accept": ".zip"}))

    def clean_archive(self):
        archive = self.cleaned_data["archive"]
        if archive.size > settings.MAX_ARCHIVE_BYTES:
            raise forms.ValidationError("Размер ZIP-архива превышает лимит 100 МБ.")
        name = PurePosixPath(archive.name.replace("\\", "/")).name
        if not name.lower().endswith(".zip") or not is_zipfile(archive):
            raise forms.ValidationError("Выберите файл в формате ZIP.")
        archive.seek(0)
        archive.name = name
        return archive
