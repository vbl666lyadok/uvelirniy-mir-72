# Ювелирный мир: рабочий комплект сайта

В этой папке всё, что нужно для работы сайта: сервер, страницы витрины и админки, снимок каталога из 1С с фото и рабочие данные. Пересобирается из проекта командой `python3 scripts/build_site_folder.py`.

Устройство и технологии — `docs/ARCHITECTURE.md`. Структура баз — `docs/DATABASE.md`.

## Запуск
```
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m customer.server --port 8767 --url http://127.0.0.1:8767
```
- Сайт: http://127.0.0.1:8767
- Админка: http://127.0.0.1:8767/admin
- Данные сервера — `.local/customer/` (параметр `--data`).

Обновление каталога из 1С (FTP, раз в 15 минут на сервере): `.venv/bin/python -m integration.ftp_catalog`.

Тесты: `.venv/bin/python -m unittest discover -s checks -p 'test_*.py'` и `node --test checks/variants.test.cjs checks/pricing.test.cjs`.

## Состав
| Папка | Что внутри |
|---|---|
| `customer/` | сервер сайта, админка, заказы, скидки, SEO |
| `integration/` | приём и публикация выгрузки 1С, группировка моделей, обмен с 1С по HTTPS |
| `preview/` | страницы и скрипты; `data.js` и `assets/1c/media` — снимок каталога и фото из 1С |
| `content/` | стартовые новости для пустой базы |
| `scripts/` | сборка страниц и этой папки |
| `checks/` | автотесты |
| `docs/` | архитектура и структура баз |
| `.local/` | **секретно**: базы сайта, доступ к FTP и 1С, состояние выгрузки. Не передавать и не публиковать. |
