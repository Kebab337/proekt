# Приём работ

Платформа для сдачи ZIP-архивов на олимпиадах и хакатонах. Организатор создаёт мероприятие и назначает капитанов и жюри. Капитан сдаёт работу, а назначенное жюри скачивает последнюю принятую версию и проверяет её самостоятельно.

Публикация рассчитана на GitHub и бесплатный PythonAnywhere. PythonAnywhere запускает сайт в облаке, поэтому участники могут пользоваться им при выключенном компьютере организатора.

На бесплатном тарифе PythonAnywhere доступно 512 МиБ общего места для кода, библиотек, базы и работ. У веб-приложения месячный срок действия, который нужно своевременно продлевать на вкладке Web. Для проверки используйте небольшие архивы. Правила тарифа приведены в [официальной справке PythonAnywhere](https://help.pythonanywhere.com/pages/FreeAccountsFeatures/).

**1. Загрузите проект на GitHub**

Распакуйте архив. Откройте в Visual Studio папку, где находятся manage.py и requirements.txt. Выберите Git → Создать репозиторий Git → GitHub. Назовите репозиторий platforma-sdachi, выберите его видимость и нажмите Create and Push.

В корне репозитория должны находиться manage.py, configure_pythonanywhere.py, requirements.txt, README.md, папки .github, contests, platforma, static и templates. Папки и файлы с точкой в начале имени тоже входят в проект.

Файл .gitignore исключает локальные окружения env и .venv, настройки Visual Studio, базу, загруженные архивы и созданную при настройке папку .pythonanywhere с секретным ключом.

Если вы загружаете файлы через браузер GitHub, выберите Add file → Upload files и загрузите содержимое распакованного архива с сохранением папок.

Перетащите в окно загрузки и файлы, и целые папки .github, contests, platforma, static и templates. После Commit changes откройте репозиторий и проверьте, что папки отображаются рядом с manage.py. Файл настроек должен открываться по пути platforma/settings.py.

**2. Создайте сайт на PythonAnywhere**

Зарегистрируйтесь на https://www.pythonanywhere.com/ и выберите бесплатный аккаунт Beginner. На вкладке Web нажмите Add a new web app → Manual configuration → Python 3.12. Скопируйте домен сайта, показанный на этой вкладке.

Для аккаунта в европейской системе домен может оканчиваться на eu.pythonanywhere.com. В командах используйте фактический домен из Web.

**3. Подготовьте проект в облаке**

На PythonAnywhere откройте Consoles → Bash. В первой команде замените GITHUB_LOGIN своим логином GitHub. В последней команде замените PA_LOGIN.pythonanywhere.com доменом из вкладки Web. Выполняйте команды по очереди.

~~~bash
git clone https://github.com/GITHUB_LOGIN/platforma-sdachi.git
cd platforma-sdachi
mkvirtualenv --python=/usr/bin/python3.12 platforma
pip install --no-cache-dir -r requirements.txt
python configure_pythonanywhere.py --domain PA_LOGIN.pythonanywhere.com
~~~

Для приватного репозитория HTTPS-клонирование может запросить логин GitHub и персональный токен доступа с правом чтения репозитория. Токен вводится в консоли хостинга при запросе пароля.

Команда настройки создаст базу SQLite, применит миграции, подготовит оформление и сформирует WSGI-файл. При первом запуске она также создаст пробное мероприятие и аккаунты demo-organizer, demo-captain и demo-jury со случайными паролями. Сохраните пароли из консоли.

В конце настройки появятся готовые значения для полей Source code / Working directory и Virtualenv, а также путь к сформированному WSGI-файлу.

**4. Подключите приложение к веб-серверу**

На вкладке Web укажите Source code, Working directory и Virtualenv точно так, как напечатала команда настройки.

Откройте ссылку WSGI configuration file в разделе Code. Чтобы получить готовый текст для этого файла, выполните в Bash из папки проекта следующую команду.

~~~bash
cat .pythonanywhere/wsgi.py
~~~

Скопируйте весь выведенный код, замените им содержимое WSGI configuration file в панели PythonAnywhere и сохраните. На вкладке Web включите Force HTTPS и нажмите Reload.

Откройте адрес сайта из вкладки Web. Проверьте отправку ZIP под demo-captain и скачивание того же файла под demo-jury. Под demo-organizer проверьте продление дедлайна.

Порядок подключения Django и виртуального окружения описан в [официальной инструкции PythonAnywhere](https://help.pythonanywhere.com/pages/DeployExistingDjangoProject/).

**5. Создайте администратора для своих мероприятий**

В Bash-консоли PythonAnywhere активируйте окружение, перейдите в папку проекта и создайте администратора.

~~~bash
workon platforma
cd ~/platforma-sdachi
python manage.py createsuperuser
~~~

После входа под администратором откройте «Аккаунты» и создайте пользователей. Для организатора выдайте право Can add event для модели Event. Затем войдите под организатором, создайте мероприятие, назначьте капитана и жюри по логинам.

**Обновление после изменений на GitHub**

В Bash-консоли PythonAnywhere выполните команды ниже. Подставьте домен из вкладки Web.

~~~bash
workon platforma
cd ~/platforma-sdachi
git pull --ff-only
pip install --no-cache-dir -r requirements.txt
python configure_pythonanywhere.py --domain PA_LOGIN.pythonanywhere.com
~~~

После успешной настройки нажмите Reload на вкладке Web. Секретный ключ сохраняется между повторными запусками команды. Если найдены демонстрационные аккаунты, команда использует их текущие пароли.

**Локальная проверка на Windows**

В PowerShell из папки с manage.py выполните команды ниже.

~~~powershell
py -3.12 -m venv env
.\env\Scripts\python.exe -m pip install -r requirements.txt
.\env\Scripts\python.exe manage.py migrate
.\env\Scripts\python.exe manage.py setup_demo
.\env\Scripts\python.exe manage.py runserver
~~~

Откройте http://127.0.0.1:8000/. Если окружение env уже создано, начинайте с установки зависимостей. Если команда py недоступна, попробуйте python -m venv env при установленном Python 3.12.

Если демонстрационные аккаунты уже существуют, задайте нужному аккаунту новый пароль следующей командой.

~~~powershell
.\env\Scripts\python.exe manage.py changepassword demo-organizer
~~~

Для Linux и macOS используйте python3 -m venv env и пути env/bin/python вместо env\Scripts\python.exe.

**Правила приёма**

На одного участника или команду приходится один актуальный ZIP размером до 100 МБ, то есть 100 000 000 байт. Командную работу сдаёт назначенный капитан. Сервер регистрирует отправку после сохранения файла. При пересдаче жюри получает последнюю принятую версию.

Организатор может продлить приём после закрытия. Журнал хранит предыдущий и новый сроки, автора и время изменения. Доступ жюри выдаётся на конкретное мероприятие.

База и архивы используют место на диске хостинга. Учитывайте, что ранее принятые версии также занимают место.

**Настройки и проверки**

Локальный запуск и PythonAnywhere используют SQLite. Для PostgreSQL можно задать DATABASE_URL или переменные POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST и POSTGRES_PORT. Часовой пояс задаётся PLATFORM_TIME_ZONE, значение по умолчанию — Europe/Moscow. Каталог архивов задаётся PLATFORM_ARCHIVE_ROOT.

Для проверки кода выполните python manage.py test из активированного окружения. GitHub Actions запускает проверки на SQLite и PostgreSQL при изменениях в ветке main и в pull request.
