# Автоматизация откликов на HH через Docker Compose

Для личного использования с [HH Applicant Tool автора s3rgeym](https://github.com/s3rgeym/hh-applicant-tool). Папка deploy добавляет планировщик и команды для работы с письмом. Образ собирается из штатного Dockerfile. Условия использования и описание команд приведены в [README автора](../README.md).

## 1. Подготовка

Нужны Git и Docker Compose V2. В Windows запустите Docker Desktop в режиме Linux containers. В Linux запустите Docker Engine. Если репозиторий уже скачан, перейдите в deploy. Для чистой установки выполните в CMD или bash

```sh
git clone --branch docker-automation https://github.com/lazYaaaa/hh-applicant-tool.git
cd hh-applicant-tool/deploy
mkdir settings
mkdir captcha
docker compose version
docker compose build hh
```

На Linux разрешите UID 1000 контейнера запись в папку captcha командой `sudo chown 1000:1000 captcha`. На сервере вход выполняйте через интерактивный SSH. Все дальнейшие команды запускайте в deploy.

## 2. Подключение аккаунта

```sh
docker compose run --rm hh authorize
docker compose run --rm hh whoami
docker compose run --rm hh list-resumes
```

Введите телефон или почту, затем полученный код. При запросе капчи откройте указанный PNG в captcha до ввода ответа. На удалённой машине файл можно скачать по SFTP. Проверьте владельца аккаунта и скопируйте полный ID опубликованного резюме. Если длинный ID переносится в таблице, соедините строки без пробелов.

Сессии и настройки хранятся в Docker-томе profiles. Повторный вход требуется при истечении сессии или переносе на новую машину. Команда down -v удаляет том. На текущем компьютере штатные профили из прежнего проекта avtohhru доступны при использовании того же имени проекта и профиля, см. раздел 6.

## 3. Письмо и расписание

При первом запуске в Windows CMD

```bat
copy example.toml settings\main.toml
notepad settings\main.toml
notepad settings\main.txt
```

В Linux

```sh
cp example.toml settings/main.toml
nano settings/main.toml
nano settings/main.txt
```

В main.txt сохраните сопроводительное письмо в UTF-8. После каждого редактирования загрузите его в профиль и проверьте текст. Команды с перенаправлением ниже предназначены для CMD и bash.

```sh
docker compose run --rm -T hh save-letter < settings/main.txt
docker compose run --rm hh config general.cover_letter
```

В main.toml настройте параметры.

| Поле | Что указать |
|---|---|
| resume_id | Полный ID из list-resumes в кавычках |
| search | Поисковая строка HH, например "QA Automation Java" |
| excluded_filter | Регулярное выражение исключений по названию и описанию. Удалите строку, если фильтр не нужен. При отправке штатная утилита может добавить неподходящие вакансии в чёрный список |
| interval_minutes | Пауза после прохода в минутах. 60 означает час, 240 — четыре часа |
| max_responses | Максимум успешных откликов за один проход. Начните с 1 |

### Дни недели, время и лимиты

Добавьте в TOML профиля следующие параметры на верхнем уровне. Эти же значения действуют по умолчанию.

```toml
timezone = "Europe/Moscow"
weekdays = [1, 2, 3, 4, 5]
windows = ["09:00-13:00", "15:00-18:00"]
delay_min_seconds = 90
delay_max_seconds = 240
daily_limit = 20
```

- Дни нумеруются от 1 (понедельник) до 7 (воскресенье). Для вторника–субботы укажите [2, 3, 4, 5, 6].
- Время указано в часовом поясе timezone. Начало включено, конец исключён. В 13:00 процесс уже на паузе. Допустимо несколько окон, для круглосуточного режима укажите ["00:00-24:00"].
- Между попытками отправки планировщик выдерживает случайную паузу от 90 до 240 секунд. Фактический интервал может быть больше из-за поиска и обработки анкет. Для постоянного интервала задайте одинаковые границы.
- max_responses ограничивает успешные отклики за проход. interval_minutes задаёт паузу между проходами. daily_limit ограничивает число попыток отправки за календарный день профиля. Попытка учитывается до запроса HH, включая случаи обрыва связи. Счётчик сохраняется в томе и сбрасывается со сменой даты. Ручные команды и preview в него не входят.
- За пределами окон планировщик проверяет расписание каждые 30 секунд. Перед отправкой каждой анкеты или обычного отклика время проверяется повторно. Предпросмотр доступен в любое время.



## 4. Проверка и запуск

Предпросмотр использует dry-run. Проверьте ссылки в журнале и счётчик «Отправлено: 0». Штатная утилита может вывести финальную фразу «Отклики разосланы» и в этом режиме. Лимит успешных отправок не ограничивает число строк предпросмотра.

```sh
docker compose run --rm -T scheduler preview
```

**Следующая команда включает реальную отправку. Первый проход начинается в разрешённое время.**

```sh
docker compose up -d scheduler
```

Проверить состояние и журнал

```sh
docker compose ps -a
docker compose logs --tail 80 -f scheduler
```

Ctrl+C завершает просмотр журнала. Проверяйте результат также в [откликах HH](https://hh.ru/applicant/negotiations).

| Действие | Команда |
|---|---|
| Остановить | `docker compose stop scheduler` |
| Возобновить по расписанию | `docker compose start scheduler` |
| Обновить все доступные резюме | `docker compose run --rm hh update-resumes` |
| Выйти после остановки расписания | `docker compose run --rm hh logout` |

Настройки перечитываются перед очередным проходом. Изменение интервала не прерывает уже начатую паузу. При ошибке запуска следующая попытка через час. При запросе входа или капчи остановите расписание, повторите вход вручную и проверьте preview. Для непрерывной работы Docker должен оставаться запущенным.

## 5. Поднятие резюме по отдельному расписанию

В Linux добавьте через crontab -e строку с фактическими путями к deploy и docker. Пример запуска каждые четыре часа

```cron
15 */4 * * * cd /home/user/hh-applicant-tool/deploy && /usr/bin/docker compose run --rm -T hh update-resumes >> raise.log 2>&1
```

В Windows создайте задачу в планировщике с программой docker.exe, аргументами `compose run --rm -T hh update-resumes`, рабочей папкой deploy и повтором каждые четыре часа. Команда касается всех доступных резюме аккаунта. Выбор resume_id ограничивает только отклики.

## 6. Второй аккаунт и перенос

Создайте рядом с compose.yaml файл second.env со строкой `PROFILE=second`. Создайте settings/second.toml из example.toml и settings/second.txt с письмом нового владельца. Используйте отдельное имя Docker-проекта для независимого тома и расписания.

```sh
docker compose --env-file second.env -p hh-second run --rm hh authorize
docker compose --env-file second.env -p hh-second run --rm hh whoami
docker compose --env-file second.env -p hh-second run --rm hh list-resumes
docker compose --env-file second.env -p hh-second run --rm -T hh save-letter < settings/second.txt
```

Впишите полученный ID в settings/second.toml и проверьте выдачу

```sh
docker compose --env-file second.env -p hh-second run --rm -T scheduler preview
```

Для реальной отправки вторым аккаунтом выполните `docker compose --env-file second.env -p hh-second up -d scheduler`. Для его остановки используйте `docker compose --env-file second.env -p hh-second stop scheduler`.

При переносе скопируйте личные файлы settings и соответствующий env-файл отдельно, соберите образ, авторизуйтесь и загрузите письмо. Для подключения прежнего локального тома используйте прежнее имя проекта с -p и укажите прежнее имя профиля в PROFILE. Остановите старое расписание перед запуском нового.

## 7. Город и ответы Gemini в планировщике

Добавьте в TOML выбранного профиля на верхнем уровне

```toml
local_city = "Москва"
answer_questions = true
candidate_context = "Укажите достоверные навыки, опыт и условия работы"
```

В указанном городе допускаются все форматы. В остальных городах нужен REMOTE в work_format или, если поле пустое, remote в schedule. Гибрид за пределами выбранного города пропускается. Если допускается несколько форматов, достаточно доступности удалённого. Пустая строка local_city отключает фильтр. Правило применяется в preview и run планировщика. Ручные команды CLI и send-one работают отдельно.

Создайте локальный файл .env рядом с compose.yaml. Для запуска с --env-file second.env заполните переменные в second.env. Вставьте свой ключ из [Google AI Studio](https://aistudio.google.com/apikey) вместо примера.

```dotenv
GEMINI_API_KEY=YOUR_KEY_HERE
GEMINI_MODEL=gemini-3.5-flash-lite
```

Проверьте доступ и два контрольных ответа из CMD или bash

```sh
docker compose run --rm -T hh check-ai
```

Затем запустите preview из раздела 4. Он проверяет поиск без решения реальных анкет. После замены ключа пересоздайте сервис командой ниже только при готовности к реальной отправке. Первый проход начинается в разрешённое время.

```sh
docker compose up -d --force-recreate scheduler
```

При answer_questions = true в Gemini отправляются формулировка вопроса, варианты и candidate_context. Не включайте в этот текст ключи и контакты. Ответы автоматически уходят работодателю при реальном отклике. Модель может ошибаться. При SKIP, сбое Gemini или неточном выборе варианта анкета пропускается. При answer_questions = false вакансии с тестами пропускаются целиком. Капча решается вручную через PNG в интерактивной команде. Если HH запросил проверку, остановите расписание и пройдите её в терминале. Храните .env вне Git.
