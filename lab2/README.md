# Лабораторная работа № 2. SAST (Static Application Security Testing)

## Цель работы
Освоить методику статического анализа безопасности исходного кода (SAST) и аудита зависимостей (SCA) на примере FastAPI-приложения с использованием инструментов Bandit, Safety / pip-audit и Semgrep, интерпретировать результаты и устранить обнаруженные уязвимости.

## Освоенные навыки
* Статический анализ Python-кода с помощью **Bandit** (генерация отчётов TXT/JSON/HTML, фильтрация по уровню критичности, конфигурация `.bandit`).
* Аудит зависимостей Python на известные CVE с помощью **pip-audit** и **Safety**.
* Расширенный статический анализ по правилам безопасности с помощью **Semgrep** (`p/security-audit`).
* Устранение типовых уязвимостей (`eval`, отключение проверки TLS/SSL, небезопасный `/tmp`, захардкоженные секреты, `assert` в production, устаревшие зависимости).
* Интеграция SAST-инструментов в `pre-commit` и CI/CD (`.gitlab-ci.yml`).

---

## Пошаговая реализация

### 1. Подготовка окружения и первичный прогон SAST («ДО исправлений»)
Создано FastAPI-приложение (`app/main.py`, `app/scanner.py`, `app/utils.py`) с эндпоинтами `/`, `/health`, `/cpu`, `/metrics`, `/calc`, `/check` и преднамеренно добавленными уязвимостями, а также файлом `requirements.txt` с устаревшими версиями пакетов (`fastapi==0.95.0`, `starlette==0.26.1`, `requests==2.28.0`, `urllib3==1.26.5`).

Выполнены сканирования:
* `bandit -r ./app -f txt`, сохранены `reports/bandit-report.json` и `reports/bandit-report.html`, выполнен отбор `bandit -r ./app --severity-level medium`.
* `pip-audit -r requirements.txt` (сохранён `reports/pip-audit-report.json`) — выявлено **43 известные уязвимости** в 4 пакетах (`safety 3.8.1` установлен, но `safety scan` требует интерактивной авторизации в облачном аккаунте, поэтому аудит CVE выполнен через `pip-audit`).
* `semgrep scan ./app --config p/security-audit` (сохранён `reports/semgrep-report.json`) — выявлены **2 блокирующие находки**.

![Bandit и pip-audit до исправлений](screenshots/01_scans_before.png)

![Semgrep до исправлений](screenshots/02_semgrep_before.png)

### 2. Сводная таблица найденных уязвимостей

| Инструмент | Уязвимость / ID | Критичность | Файл и строка | Рекомендация / Исправление |
|---|---|---|---|---|
| **Bandit** | `B501` (CWE-295): отключена проверка SSL (`verify=False`) | High | `app/scanner.py:5` | Включить `verify=True` и проверку схемы HTTPS / allowlist хостов |
| **Bandit / Semgrep** | `B307` (CWE-78) / `eval-detected`: вызов `eval(expr)` | Medium / Blocking | `app/utils.py:3` | Заменить на безопасный `ast.literal_eval()` с обработкой исключений |
| **Semgrep** | `disabled-cert-validation`: `requests.get(..., verify=False)` | Blocking | `app/scanner.py:5` | Включить валидацию сертификатов (`verify=True`) |
| **Bandit** | `B108` (CWE-377): жёсткий путь `/tmp/fastapi_sast.log` | Medium | `app/main.py:8` | Использовать `tempfile.gettempdir()` |
| **Bandit** | `B105` (CWE-259): захардкоженный секрет `API_SECRET` | Low | `app/main.py:9` | Загружать секрет через `os.getenv("API_SECRET")` |
| **Bandit** | `B101` (CWE-703): `assert` в production-коде | Low | `app/main.py:27` | Заменить на валидацию FastAPI (`Query(gt=0)`) / исключения |
| **pip-audit** | `PYSEC-2024-38` (`fastapi 0.95.0`) | High | `requirements.txt` | Обновить `fastapi>=0.115.0` (исправлено в `0.109.1+`) |
| **pip-audit** | `PYSEC-2023-83`, `PYSEC-2026-249` и др. (`starlette 0.26.1`) | High | `requirements.txt` | Обновить `starlette` (подтягивается с актуальным `fastapi`) |
| **pip-audit** | `PYSEC-2023-74`, `PYSEC-2026-2275` (`requests 2.28.0`) | Medium | `requirements.txt` | Обновить `requests>=2.33.0` |
| **pip-audit** | `PYSEC-2023-192`, `PYSEC-2023-212`, `PYSEC-2026-4177` (`urllib3 1.26.5`) | High | `requirements.txt` | Обновить `urllib3>=2.8.0` |

### 3. Устранение уязвимостей и повторный прогон («ПОСЛЕ исправлений»)
* В `app/utils.py` функция `eval()` заменена на `ast.literal_eval()`.
* В `app/scanner.py` включено `verify=True` и добавлена валидация схемы (`https`) и доверенных доменов (`ALLOWED_HOSTS`).
* В `app/main.py` убран `assert`, добавлена валидация входных данных через `Pydantic` (`CalcRequest`) и `Query(gt=0, le=1_000_000)`, секрет вынесен в `os.getenv()`, путь к логу переведён на `tempfile.gettempdir()`.
* В `requirements.txt` зависимости обновлены до защищённых версий.
* Созданы конфиги `.bandit` (исключение `tests,venv` и пропуск `B101`), `.pre-commit-config.yaml` и `.gitlab-ci.yml`.

Повторный прогон всех трёх сканеров показал **0 уязвимостей**:

![Результаты SAST после исправлений](screenshots/03_scans_after.png)

---

## Выполнение самостоятельных заданий
1. **Глубокий анализ Bandit:** выполнен запуск `bandit -r ./app --severity-level medium`. Находка уровня **High** — `B501` в `app/scanner.py:5` (`requests.get(url, verify=False)`), устранена включением `verify=True` и проверкой URL. Создан конфиг `.bandit` с `exclude_dirs = tests,venv`.
2. **Анализ зависимостей:** с помощью `pip-audit -r requirements.txt` выявлено 43 уязвимости в 4 пакетах (`fastapi`, `starlette`, `requests`, `urllib3`), зависимости обновлены до пропатченных версий (`0 vulnerabilities`).
3. **Исправление уязвимостей (`eval`):** в `app/utils.py` создана функция с `eval(expr)`, зафиксирована Bandit (`B307`) и Semgrep (`eval-detected`), заменена на `ast.literal_eval()`, повторная проверка подтвердила устранение.

---

## Ответы на контрольные вопросы
1. **SAST vs DAST:** SAST (Static Application Security Testing) анализирует исходный код, байт-код или зависимости без запуска приложения («белый ящик»), позволяя находить ошибки на этапе разработки и в CI. DAST (Dynamic Application Security Testing) тестирует уже запущенное приложение снаружи («чёрный ящик»), выявляя проблемы конфигурации, аутентификации и бизнес-логики в runtime.
2. **Bandit и CI/CD:** Bandit ищет типовые уязвимости Python-кода по AST: инъекции (`eval`, `exec`, `subprocess` с `shell=True`), небезопасную десериализацию (`pickle`, `yaml.load`), слабую криптографию, отключённую проверку TLS (`verify=False`), хардкод паролей. В CI/CD интегрируется через `.pre-commit-config.yaml` (локально до коммита) и отдельную job в GitLab CI / GitHub Actions с порогом падения (`--severity-level medium`).
3. **Зачем сканировать зависимости (Safety / pip-audit):** современное приложение на 70–90% состоит из сторонних библиотек; даже при идеально написанном собственном коде уязвимость CVE в `starlette`, `urllib3` или `requests` позволяет атаковать сервис. SCA-сканеры сверяют версии пакетов с базами уязвимостей (PyPA/OSV/CVE) и указывают безопасные версии для обновления.
4. **Преимущества Semgrep перед Bandit:** Semgrep поддерживает десятки языков, гибкие пользовательские YAML-правила с семантическим сопоставлением паттернов и анализ потоков данных (taint analysis) с учётом контекста фреймворка (FastAPI, Flask, Django) — например, отслеживает попадание пользовательского ввода из параметров эндпоинта в опасные функции.
5. **Борьба с False Positives:** тонкая настройка правил через конфигурационные файлы (`.bandit`, `.semgrepignore`), исключение тестовых директорий (`tests`, `venv`), точечное подавление проверенных строк с обоснованием (`# nosec B101` в Bandit или `# nosemgrep` в Semgrep) и регулярный пересмотр исключений на code review.
6. **OWASP Top 10 и SAST:** SAST эффективно выявляет `A01 Broken Access Control` (частично, например отсутствие проверок/небезопасные настройки), `A02 Cryptographic Failures` (слабые хеши, `verify=False`, хардкод ключей), `A03 Injection` (SQLi, Command Injection, `eval`/`exec`, XSS), `A06 Vulnerable and Outdated Components` (в связке с SCA — Safety/pip-audit) и `A08 Software and Data Integrity Failures` (небезопасная десериализация `pickle`/`yaml`).
