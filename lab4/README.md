# Лабораторная работа № 4. Обследование и логирование облачных систем (FastAPI + Prometheus + Grafana в Kubernetes)

## Цель работы
Освоить методы сбора, анализа и корреляции логов и метрик для расследования инцидентов в облачном приложении на основе стека FastAPI, Prometheus, Loki/Promtail и Grafana в локальном кластере Kubernetes (Minikube).

## Освоенные навыки
* Настройка структурированного JSON-логирования и HTTP-middleware в FastAPI, подключение экспортера метрик `/metrics`.
* Развёртывание микросервиса `fastapi-app` (2 реплики) в Minikube и обследование состояния кластера (`kubectl cluster-info`, `get nodes`, `top nodes`, `top pods`, `get svc`, `logs`).
* Развёртывание стека логирования (`Loki` + `Promtail` + `Grafana`) и мониторинга (`Prometheus`) в Kubernetes.
* Построение дашборда `Incident Investigation Dashboard` в Grafana и расследование имитированного инцидента на эндпоинте `/crash`.

---

## Пошаговая реализация

### 1. Приложение со структурированными JSON-логами и деплой в Minikube
В `app/main.py` реализован форматтер `JSONFormatter` (вывод в `stdout` в формате JSON с `timestamp`, `level`, `message`, `module`, `function`, `line`, `method`, `path`, `status_code`, `duration`, `client_ip`, `user_agent`), добавлены эндпоинты `/`, `/health`, `/cpu`, `/crash` (имитация отказа с вероятностью 30%, `HTTP 500`), `/items/{item_id}` и `/metrics`. Образ `fastapi-logging:latest` собран и развёрнут через `k8s/deployment.yaml` (2 реплики `fastapi-app`).

### 2. Обследование кластера и сбор логов
Проверены состояние узла `minikube` (`Ready`), утилизация CPU/памяти через `kubectl top nodes` и `kubectl top pods`, сервисы (`kubectl get svc`) и JSON-логи подов (`kubectl logs`).

![Обследование кластера Minikube, метрики ресурсов и JSON-логи подов](screenshots/01_k8s_inspection.jpg)

Установлены стек логирования (`loki`, `promtail`, `grafana` в namespace `logging`) и `prometheus` в namespace `monitoring`, подключены источники данных в Grafana и импортирован дашборд `Incident Investigation Dashboard` (`incident-dashboard.json`).

![Дашборд Incident Investigation Dashboard в Grafana](screenshots/02_grafana_dashboard.jpg)

### 3. Отчёт о расследовании инцидента (Этап 6 и Задание 3)
* **Время обнаружения:** серия запросов к эндпоинту `/crash` в ходе нагрузочного теста (2026-12-01), рост числа ошибок `ERROR` в Loki и появление записей `HTTP 500` в логах подов.
* **Затронутые компоненты:** поды `fastapi-app` в namespace `default` (`GET /crash`), конвейер сбора логов `Promtail → Loki → Grafana`.
* **Причина инцидента:** эндпоинт `/crash` содержит намеренную логику случайного сбоя (`random.random() < 0.30`), возвращающую `HTTP 500` и пишущую `Simulated crash triggered on /crash` с уровнем `ERROR`.
* **Рекомендации по устранению:** удалить/изолировать тестовый эндпоинт `/crash` перед продакшеном, добавить graceful error handling, настроить алерт в Grafana при росте `ERROR` (`{app="fastapi-app"} |= "ERROR"`) более 5 раз за 1 минуту и ввести rate limiting / circuit breaker.

---

## Ответы на контрольные вопросы
1. **JSON-логи vs текстовые в облаке:** JSON-логи легко парсятся и индексируются системами сбора логов (Loki, Elasticsearch), позволяют фильтровать и агрегировать события по конкретным полям (`level`, `path`, `status_code`, `duration`) без сложных регулярных выражений.
2. **LogQL за последний час для ERROR:** `{app="fastapi-app"} |= "ERROR"` с выбранным окном времени `Last 1h` (или агрегация `sum(count_over_time({app="fastapi-app"} |= "ERROR" [1h]))`).
3. **Корреляция логов и метрик:** по временному окну (timestamp) — находят всплеск ошибок `5xx` или латентности на графике метрик и открывают логи за тот же интервал времени, сопоставляя `pod`, `path` и `status_code`.
4. **Elasticsearch (ELK) vs Loki:** Elasticsearch индексирует полное содержимое каждого лога и требует значительных ресурсов CPU/RAM/диска, но даёт мощный полнотекстовый поиск по тексту. Loki индексирует только метаданные (labels) по аналогии с Prometheus, а сами строки логов хранит сжатыми чанками — он дешевле и проще в эксплуатации для Kubernetes.
5. **Сбор логов в Kubernetes:** container runtime (`containerd`) пишет `stdout` и `stderr` каждого контейнера в файлы JSON на узле (`/var/log/pods/<namespace>_<pod>_<uid>/<container>/<n>.log`, симлинки в `/var/log/containers/`), а агенты вроде Promtail или Filebeat читают их и отправляют в хранилище логов.
6. **Пошаговый план расследования инцидента:** (1) обнаружение и фиксация временного окна по алертам/метрикам; (2) оценка масштаба и состояния подов/ресурсов (`kubectl get pods`, `top`, `events`); (3) анализ логов и трассировок в том же интервале; (4) локализация корневой причины; (5) применение фикса/отката и проверка восстановления метрик и логов; (6) постмортем.
7. **Панели дашборда для быстрого обследования:** RPS / трафик, доля ошибок `4xx/5xx`, латентность (`p95`/`p99`), загрузка CPU и памяти по подам, а также поток последних логов с ошибками и распределение ошибок по экземплярам.
8. **Алертинг по логам и метрикам:** задаются пороговые правила оценки за интервал времени (например, рост `5xx` или `count_over_time(... |= "ERROR" [1m]) > 5`), а при срабатывании уведомления отправляются через Alertmanager / Grafana Alerting в Telegram, Slack, email или webhook.
9. **Аудиторские логи Kubernetes (Audit Logs):** фиксируют хронологию запросов к `kube-apiserver` (кто, когда, откуда, каким действием и над каким ресурсом обратился к API). Включаются передачей флагов `--audit-policy-file` и `--audit-log-path` (или webhook) в манифест `kube-apiserver`.
