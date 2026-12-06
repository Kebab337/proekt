from datetime import timedelta
from secrets import token_urlsafe

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.utils import timezone

from contests.models import Entry, Event


class Command(BaseCommand):
    help = "Создаёт пробный хакатон и три аккаунта со случайными паролями."

    def handle(self, *args, **options):
        users = get_user_model().objects
        passwords = {
            "demo-organizer": token_urlsafe(18),
            "demo-captain": token_urlsafe(18),
            "demo-jury": token_urlsafe(18),
        }
        if users.filter(username__in=passwords).exists():
            raise CommandError("Один из логинов demo-* уже занят. Проверьте существующие аккаунты.")

        try:
            with transaction.atomic():
                organizer, captain, juror = [
                    users.create_user(username=username, password=password)
                    for username, password in passwords.items()
                ]
                organizer.user_permissions.add(
                    Permission.objects.get(content_type__app_label="contests", codename="add_event"),
                )
                event = Event.objects.create(
                    title="Пробный хакатон",
                    description="Загрузите ZIP с работой и инструкцией по запуску.",
                    organizer=organizer,
                    deadline=timezone.now() + timedelta(days=7),
                )
                Entry.objects.create(
                    event=event, kind=Entry.Kind.TEAM, label="Пробная команда", submitter=captain,
                )
                event.jury.add(juror)
        except IntegrityError as exc:
            raise CommandError("Не удалось создать комплект пробных аккаунтов.") from exc

        self.stdout.write(self.style.SUCCESS(f"Создан «{event.title}». Сохраните пароли из вывода."))
        for username, password in passwords.items():
            self.stdout.write(f"{username}\t{password}")
