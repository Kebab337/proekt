import argparse
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

from django.core.management.utils import get_random_secret_key


def load_secret(secret_file):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=secret_file.parent, delete=False) as temporary:
        temporary.write(get_random_secret_key())
        temporary_path = Path(temporary.name)
    try:
        try:
            os.link(temporary_path, secret_file)
        except FileExistsError:
            pass
    finally:
        temporary_path.unlink()
    secret = secret_file.read_text(encoding="utf-8").strip()
    if len(secret) < 50:
        raise RuntimeError(f"Проверьте содержимое файла с секретным ключом {secret_file}.")
    return secret


def main():
    parser = argparse.ArgumentParser(
        description="Готовит проект и WSGI-файл для сайта на PythonAnywhere.",
    )
    parser.add_argument("--domain", required=True, help="Домен из вкладки Web без https://")
    args = parser.parse_args()
    domain = args.domain.strip().lower()
    domain_pattern = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+"
    if len(domain) > 253 or not re.fullmatch(domain_pattern, domain):
        parser.error("Укажите домен сайта без https://, порта и пути.")

    project_dir = Path(__file__).resolve().parent
    required_files = (
        "platforma/settings.py",
        "contests/models.py",
        "templates/base.html",
        "static/app.css",
    )
    missing_files = [name for name in required_files if not (project_dir / name).is_file()]
    if missing_files:
        parser.error(
            f"В каталоге {project_dir} отсутствуют файлы {', '.join(missing_files)}. "
            "Загрузите папки platforma, contests, templates и static из архива рядом с manage.py."
        )
    sys.path.insert(0, str(project_dir))
    runtime_dir = project_dir / ".pythonanywhere"
    runtime_dir.mkdir(mode=0o700, exist_ok=True)
    secret_file = runtime_dir / "secret.key"
    secret = load_secret(secret_file)
    os.environ.update({
        "DJANGO_SETTINGS_MODULE": "platforma.settings",
        "DJANGO_DEBUG": "0",
        "DJANGO_ALLOWED_HOSTS": domain,
        "DJANGO_SECRET_KEY": secret,
    })

    import django
    from django.core.management import call_command

    django.setup()
    call_command("migrate", interactive=False)
    call_command("collectstatic", interactive=False)
    call_command("check")

    from django.contrib.auth import get_user_model

    demo_names = ("demo-organizer", "demo-captain", "demo-jury")
    if not get_user_model().objects.filter(username__in=demo_names).exists():
        call_command("setup_demo")
    else:
        print("Найдены демонстрационные аккаунты. Используйте их текущие пароли.")

    wsgi_source = f'''import os
import sys
from pathlib import Path

project_dir = Path({str(project_dir)!r})
sys.path.insert(0, str(project_dir))

os.environ["DJANGO_SETTINGS_MODULE"] = "platforma.settings"
os.environ["DJANGO_DEBUG"] = "0"
os.environ["DJANGO_ALLOWED_HOSTS"] = {domain!r}
os.environ["DJANGO_SECRET_KEY"] = (
    project_dir / ".pythonanywhere" / "secret.key"
).read_text(encoding="utf-8").strip()

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
'''
    wsgi_file = runtime_dir / "wsgi.py"
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=runtime_dir, delete=False) as temporary:
        temporary.write(wsgi_source)
        temporary_path = Path(temporary.name)
    try:
        temporary_path.replace(wsgi_file)
    finally:
        temporary_path.unlink(missing_ok=True)

    print()
    print("Подготовка завершена. На вкладке Web укажите следующие значения.")
    print(f"Source code / Working directory — {project_dir}")
    print(f"Virtualenv — {sys.prefix}")
    print(f"Содержимое WSGI configuration file возьмите из {wsgi_file}")
    print(f"Для показа WSGI-файла выполните cat {str(wsgi_file)!r}")
    print("Включите Force HTTPS и нажмите Reload.")
    print(f"Адрес сайта — https://{domain}/")


if __name__ == "__main__":
    main()
