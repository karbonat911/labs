#!/usr/bin/env bash
set -e

wait_server() {
  for i in $(seq 1 30); do
    if curl --noproxy '*' -sf http://127.0.0.1:8000/public-info >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.5
  done
  echo "Сервер не ответил за 15 секунд:"
  cat server.log
  exit 1
}

uvicorn app.main:app --host 127.0.0.1 --port 8000 > server.log 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT
wait_server

echo "=== 1. Публичные эндпоинты ==="
curl --noproxy '*' -s http://127.0.0.1:8000/ | jq .
curl --noproxy '*' -s http://127.0.0.1:8000/public-info | jq .

echo "=== 2. Регистрация user и admin (Задание 1) ==="
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/register \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","email":"user@example.com","password":"SecurePass123","role":"user"}'
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/register \
  -H "Content-Type: application/json" \
  -d '{"username":"adminuser","email":"admin@example.com","password":"AdminPass123","role":"admin"}'

echo "=== 3. Логин и получение токенов (/token/custom) ==="
USER_TOKENS=$(curl --noproxy '*' -s -X POST http://127.0.0.1:8000/token/custom \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"SecurePass123"}')
echo "$USER_TOKENS" | jq .
USER_ACCESS=$(echo "$USER_TOKENS" | jq -r .access_token)
USER_REFRESH=$(echo "$USER_TOKENS" | jq -r .refresh_token)

ADMIN_TOKENS=$(curl --noproxy '*' -s -X POST http://127.0.0.1:8000/token/custom \
  -H "Content-Type: application/json" \
  -d '{"username":"adminuser","password":"AdminPass123"}')
ADMIN_ACCESS=$(echo "$ADMIN_TOKENS" | jq -r .access_token)

echo "=== 4. Защищённый эндпоинт БЕЗ токена (ожидаем 401) ==="
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" http://127.0.0.1:8000/protected

echo "=== 5. Защищённый эндпоинт С токеном user (ожидаем 200) ==="
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -H "Authorization: Bearer $USER_ACCESS" http://127.0.0.1:8000/protected

echo "=== 6. /protected/admin для user (ожидаем 403) и для admin (ожидаем 200) ==="
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -H "Authorization: Bearer $USER_ACCESS" http://127.0.0.1:8000/protected/admin
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -H "Authorization: Bearer $ADMIN_ACCESS" http://127.0.0.1:8000/protected/admin

echo "=== 7. Обновление токена (/refresh) ==="
NEW_TOKENS=$(curl --noproxy '*' -s -X POST http://127.0.0.1:8000/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$USER_REFRESH\"}")
echo "$NEW_TOKENS" | jq .
NEW_REFRESH=$(echo "$NEW_TOKENS" | jq -r .refresh_token)

echo "=== 8. Выход (/logout) и повторное использование отозванного refresh (ожидаем 401) ==="
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/logout \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$NEW_REFRESH\"}"
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$NEW_REFRESH\"}"

echo "=== 9. Массовый отзыв (/token/revoke-all, Задание 2) ==="
FRESH_REFRESH=$(curl --noproxy '*' -s -X POST http://127.0.0.1:8000/token/custom \
  -H "Content-Type: application/json" \
  -d '{"username":"testuser","password":"SecurePass123"}' | jq -r .refresh_token)
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/token/revoke-all \
  -H "Authorization: Bearer $USER_ACCESS"
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/refresh \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$FRESH_REFRESH\"}"

echo "=== 10. Проверка без .env (Задание 3: запуск должен упасть) ==="
kill $SERVER_PID 2>/dev/null || true
wait $SERVER_PID 2>/dev/null || true
mv .env .env.bak
python3 -c "import app.main" 2>&1 || true
mv .env.bak .env

echo "=== 11. Смена SECRET_KEY (Задание 3: старый токен -> 401) ==="
cp .env .env.bak
sed -i '' 's/^SECRET_KEY=.*/SECRET_KEY=rotated-brand-new-secret-key-2026/' .env
uvicorn app.main:app --host 127.0.0.1 --port 8000 > server_rotated.log 2>&1 &
SERVER_PID=$!
wait_server
curl --noproxy '*' -s -w "\nHTTP %{http_code}\n" -H "Authorization: Bearer $USER_ACCESS" http://127.0.0.1:8000/protected
mv .env.bak .env

echo "=== 12. Аудит-логи сервера ==="
grep "auth.audit" server.log || true
