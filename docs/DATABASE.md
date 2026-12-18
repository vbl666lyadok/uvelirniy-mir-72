# Структура базы данных

Две базы SQLite в папке данных сервера (по умолчанию `.local/customer/`). Схема создаётся и обновляется сервером при запуске: `customer/schema.sql`, `customer/service.py` (покупатели, заказы), `customer/content.py` и `customer/backoffice.py` (админка, контент).

Каталог товаров в базе не хранится: это опубликованный снимок выгрузки 1С (`preview/data.js` и `preview/assets/catalog-details/`). Товары в базах указываются по ID модели (`model_id`) и ID позиции 1С (`source_id`).

## accounts.sqlite3 — Покупатели, заказы, заявки (`customer/service.py`)

**challenges**: id*, email, digest, expires, attempts, purpose

**counters**: name*, value

**favorites**: user_id* → users.id, model_id*, created

**leads**: id*, number, kind, status, name, phone, email, message, product, page, manager, note, consent_version, created, updated

**limits**: key*, count, expires

**mail**: id*, user_id → users.id, watch_id, dedupe, recipient, kind, payload, status, attempts, available, lease, created

**order_events**: id*, order_id → shop_orders.id, at, login, action, details

**orders**: id*, user_id → users.id, number, status, amount, created

**sessions**: digest*, user_id → users.id, csrf, expires

**shop_orders**: id*, number, user_id → users.id, kind, status, payment, payment_status, delivery, salon, address, name, phone, email, comment, amount, items, consent_version, created, exported, manager, note, updated, paid_at, cancel_reason, delivery_fee

**users**: id*, email, name, phone, city, address, created, consent_version, password_hash, email_verified, blocked

**watches**: id*, user_id → users.id, model_id, source_id, last_price, version, unsubscribe, created

**wishlist_items**: list_id* → wishlists.id, model_id*, source_id*, created

**wishlists**: id*, user_id → users.id, title, note, share_token, created

## content.sqlite3 — Админка и контент сайта (`customer/content.py`, `customer/backoffice.py`)

**admin_limits**: key*, count, expires

**admin_sessions**: digest*, login → admins.login, csrf, expires

**admins**: login*, password_hash, is_default, created, role, name, active

**articles**: id*, slug, type, title, kicker, lead, cover, body, status, publish_at, period, discount_id, show_home, seo_title, seo_description, position, created, updated

**audit**: id*, at, login, section, action, target, details

**banners**: id*, position, active, kicker, title, text, button, link, theme, align, image, image_mobile, focus, alt, starts, ends, created, updated

**categories**: name*, description, image, seo_title, seo_description, updated

**discounts**: id*, name, active, percent, priority, scope, min_price, max_price, starts, ends, note, created, updated

**groupings**: id*, kind, source, target, offers, name, login, created

**meta**: key*, value

**pages**: key*, title, lede, body, seo_title, seo_description, updated

**products**: model_id*, hidden, labels, description, photos, extra_photos, links, seo_title, seo_description, updated

**redirects**: source*, target, hits, created

**salons**: id*, warehouse, name, address, phone, hours, note, photo, pickup, position, updated

**settings**: key*, value

`*` — первичный ключ; `→` — внешний ключ.

## Связи без внешних ключей
- `model_id`, `source_id` в избранном, виш-листах, слежении за ценой, строках заказа и правках товаров → товар и позиция из снимка каталога 1С.
- `products`, `groupings` в content.sqlite3 → ручные правки каталога. Они хранятся отдельно от выгрузки и накладываются на каждую новую выгрузку (`customer/rules.py`, `apply_overrides`).
- `shop_orders.salon` → склад 1С из `UM_SALONS`; `salons.warehouse` связывает его с адресом салона на сайте.
