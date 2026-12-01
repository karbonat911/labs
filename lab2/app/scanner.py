from urllib.parse import urlparse
import requests

ALLOWED_HOSTS = {"example.com", "httpbin.org"}


def fetch_external_status(url: str) -> int:
    """Безопасный HTTPS-запрос с проверкой сертификата и валидацией хоста."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise ValueError("Разрешены только HTTPS-запросы к доверенным хостам")
    response = requests.get(url, verify=True, timeout=5)
    return response.status_code
