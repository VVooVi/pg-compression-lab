"""Скачать проверенный архив эксперимента из Dropbox."""

import argparse
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import urlopen
from urllib.parse import parse_qsl, urlencode, urlsplit

from src.datasets import ARCHIVE, SHA256

URL = "https://www.dropbox.com/scl/fi/uuwef7jkzge8qj6wn5722/compression-datasets.zip?rlkey=c91aoezm8traz7icp9vpzbhfj&dl=1"  # Ссылка на файл Dropbox с доступом для чтения.


def direct_url(url):
    link = urlsplit(url.strip())
    if link.scheme != "https" or not link.hostname:
        raise ValueError("Укажите ссылку Dropbox через --url или заполните URL в скрипте.")
    if link.hostname in {"dropbox.com", "www.dropbox.com"}:
        if link.path.startswith("/scl/fo/"):
            raise ValueError("Нужна ссылка на ZIP, а не на папку.")
        params = [(k, v) for k, v in parse_qsl(link.query, keep_blank_values=True)
                  if k not in {"dl", "raw"}]
        params.append(("dl", "1"))
        return link._replace(query=urlencode(params), fragment="").geturl()
    return url.strip()


def download(target=ARCHIVE, url=URL):
    if target.is_file():
        with target.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == SHA256:
                print("Архив уже загружен, SHA-256 совпадает.")
                return

    url = direct_url(url)
    target.parent.mkdir(parents=True, exist_ok=True)
    print("Скачивание compression-datasets.zip...")
    digest = hashlib.sha256()
    with urlopen(url, timeout=60) as response:
        tmp = NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False)
        path = Path(tmp.name)
        try:
            with tmp:
                while block := response.read(1024 * 1024):
                    tmp.write(block)
                    digest.update(block)
            if digest.hexdigest() != SHA256:
                raise ValueError("SHA-256 не совпадает. Проверьте версию архива.")
            path.replace(target)
        finally:
            path.unlink(missing_ok=True)
    print("Архив проверен и сохранён:", target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=URL, help="Ссылка Dropbox на архив")
    args = parser.parse_args()
    try:
        download(url=args.url)
    except HTTPError as exc:
        if exc.code == 404:
            parser.exit(1, "Архив не найден. Проверьте ссылку и доступ к файлу Dropbox.\n")
        parser.exit(1, f"Ошибка HTTP {exc.code}\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Ошибка загрузки: {exc}\n")
