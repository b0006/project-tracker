# Dependency backfill report

> Phase 9 dry run (D-11, D-14). The input is a JSON copy of the live tickets taken on 2026-11-12
> (169 tickets), read with `backfill-dependencies --from-json` (preview only). Nothing was written
> to any database, and no live API was called. Applying it on production waits for the lead's
> separate yes; see "How to apply" at the end.
>
> **Regenerated on 2026-11-13 after the code review (09-REVIEW.md CR-01, IN-04, WR-03)**, from the
> same copy with the same command. What changed in the rule:
>
> - **CR-01:** the hedge check now reads the whole item, its note in parentheses included, so
>   `UL-7 (опционально)`, `UL-7 (или UL-9)` or `UL-7 (не обязательно)` is a `hedged_item`
>   suggestion, never a link. The hedge words add `либо`, `необязательн…`, `по/при возможности`,
>   `вместо`, `взамен` and `альтернатив…`. A name quoted in «» or backticks is not a hedge.
> - **IN-04:** a `.` after an abbreviation (`т. д.`, `см.`) no longer ends the needs clause; keys
>   after it would be a `keys_after_abbreviation` suggestion.
> - **WR-03:** a link someone removed once is skipped as `previously_removed` (always 0 for a file
>   preview, which has no history).
> - **Will link** now shows each linked item as written, its note included, so you can see what each
>   link rests on.
>
> **Result: the numbers are unchanged: 423 links on 163 tickets, 16 ambiguous findings on 14 tickets.**
> No live note hedges a linked item. One item came close: UL-206's `UL-87 («Не беспокоить» и рабочие
> часы)`, where `Не` is part of a quoted feature name, so UL-87 stays linked. Two items you may want
> to read before saying yes: UL-62's `UL-189 / UL-192 (лента и композер)` (a slash joins two needs,
> as it did before the review) and UL-75's `UL-78 (данные о запросах ревью; до него группа может
> быть пустой)` (the note says UL-75 can start without it). Both are linked; remove either by hand
> after the apply if it is not a real need, and later runs leave it removed.

Source: `tickets.json`. Mode: preview, nothing was written. Credited to: nobody (a file preview).

## Summary

- tickets: 169 read, 167 with a dependency line
- links: 423 to add on 163 tickets
- skipped: 0 self_link, 0 missing_target, 0 already_linked, 0 previously_removed, 0 would_loop, 0 too_many
- ambiguous (not linked): 16 findings on 14 tickets (1 hedged_item, 9 keys_after_semicolon, 2 no_key_item, 1 no_needs_clause, 3 prose_item)
- info: 2 explicit_none, 1 key_in_parentheses, 39 mentioned_elsewhere, 2 no_dependency_line
- Разблокирует cross-check (informational): 84 unblocks_not_mirrored, 176 need_not_claimed, 1 unblocks_missing_target, 2 unblocks_range

## Will link

| Ticket | Status | Needs (links to add) | As written (each item, its note included) |
|---|---|---|---|
| UL-6 | DONE | UL-4, UL-5 | UL-4 и UL-5 (готовы) |
| UL-7 | DONE | UL-4, UL-5, UL-8 | UL-4 · UL-5 (готовы) и UL-8 (Postgres из docker-compose для `prisma migrate dev`) |
| UL-8 | DONE | UL-4 | UL-4 (готов) |
| UL-9 | DONE | UL-4, UL-5 | UL-4 · UL-5 (готовы) |
| UL-11 | DONE | UL-6, UL-7, UL-8 | UL-6 · UL-7 · UL-8 (иначе нечего описывать) |
| UL-12 | DONE | UL-6 | UL-6 (каркас web с shadcn) |
| UL-47 | BACKLOG | UL-183, UL-178, UL-181 | UL-183 · UL-178 · UL-181 |
| UL-48 | BACKLOG | UL-184, UL-189, UL-47 | UL-184 · UL-189 · UL-47 |
| UL-49 | BACKLOG | UL-183, UL-195 | UL-183 · UL-195 (правка пересчитывает) |
| UL-50 | BACKLOG | UL-124, UL-184 | UL-124 · UL-184 |
| UL-51 | BACKLOG | UL-183, UL-189, UL-192, UL-195 | UL-183 · UL-189 · UL-192 · UL-195 |
| UL-52 | BACKLOG | UL-184, UL-189 | UL-184 · UL-189 |
| UL-53 | BACKLOG | UL-145, UL-189, UL-195 | UL-145 · UL-189 · UL-195 |
| UL-54 | BACKLOG | UL-132, UL-47, UL-48, UL-50 | UL-132 (стенд) · UL-47 · UL-48 · UL-50 |
| UL-55 | BACKLOG | UL-7, UL-8, UL-162, UL-164, UL-173 | UL-7 · UL-8 · UL-162 и UL-164 (контейнер в prod compose и релизе) · UL-173 (метрики) |
| UL-56 | BACKLOG | UL-8, UL-145, UL-178 | UL-8 (S3 в compose) · UL-145 · UL-178 |
| UL-57 | BACKLOG | UL-55, UL-56 | UL-55 · UL-56 |
| UL-58 | BACKLOG | UL-145, UL-56 | UL-145 · UL-56 |
| UL-59 | BACKLOG | UL-189, UL-192, UL-56, UL-57, UL-58 | UL-189 · UL-192 · UL-56 · UL-57 · UL-58 |
| UL-60 | BACKLOG | UL-187, UL-197, UL-58 | UL-187 · UL-197 (каркас Playwright) · UL-58 |
| UL-61 | BACKLOG | UL-7, UL-146, UL-145 | UL-7 (NestJS + Prisma) · UL-146 (`Project` с `key`) · UL-145 (`AccessService`) |
| UL-62 | BACKLOG | UL-61, UL-189, UL-192, UL-138 | UL-61 (модель задач) · UL-189 / UL-192 (лента и композер) · UL-138 (Orval + MSW для фронта на моках) |
| UL-63 | BACKLOG | UL-61, UL-138, UL-59 | UL-61 (API задач) · UL-138 (Orval + MSW) · UL-59 (UI загрузки — переиспользовать) |
| UL-64 | BACKLOG | UL-61, UL-63 | UL-61 (события уже пишутся) · UL-63 (карточка, куда встаёт вкладка) |
| UL-65 | BACKLOG | UL-51, UL-61, UL-63 | UL-51 (ветки) · UL-61 · UL-63 (карточка) |
| UL-66 | BACKLOG | UL-61, UL-191, UL-63 | UL-61 (ключи) · UL-191 (рендер Markdown) · UL-63 (карточка, куда ведёт ссылка) |
| UL-67 | BACKLOG | UL-55, UL-61 | UL-55 (worker + outbox relay) · UL-61 |
| UL-68 | BACKLOG | UL-61 | UL-61 (модель задач) |
| UL-69 | BACKLOG | UL-68, UL-138 | UL-68 (API перемещения) · UL-138 (Orval + MSW) |
| UL-70 | BACKLOG | UL-68, UL-69, UL-54 | UL-68 · UL-69 · UL-54 (стенд двух инстансов) |
| UL-71 | BACKLOG | UL-69 | UL-69 (доска) |
| UL-72 | BACKLOG | UL-63, UL-64, UL-67, UL-69 | UL-63 (карточка) · UL-64 (история) · UL-67 (паттерн outbox-события) · UL-69 (пометка на доске) |
| UL-73 | BACKLOG | UL-68, UL-69 | UL-68 (колонки и fractional-ключи) · UL-69 (DnD на доске) |
| UL-74 | BACKLOG | UL-55, UL-61, UL-67 | UL-55 (worker и очереди) · UL-61 · UL-67 (паттерн события) |
| UL-75 | BACKLOG | UL-61, UL-49, UL-78 | UL-61 · UL-49 (таблица упоминаний) · UL-78 (данные о запросах ревью; до него группа может быть пустой) |
| UL-76 | BACKLOG | UL-145, UL-178, UL-163, UL-169 | UL-145 (`AccessService`) · UL-178 (каналы) · UL-163 (прод-домен для callback) · UL-169 (redact в логах) |
| UL-77 | BACKLOG | UL-55, UL-76, UL-169 | UL-55 (очереди) · UL-76 (App и секрет) · UL-169 (redact) |
| UL-78 | BACKLOG | UL-77, UL-61 | UL-77 (приём вебхука) · UL-61 (ключи задач) |
| UL-79 | BACKLOG | UL-78, UL-68, UL-64 | UL-78 (связи и `drives`) · UL-68 (категории и перемещение) · UL-64 (история) |
| UL-80 | BACKLOG | UL-78, UL-195, UL-55 | UL-78 (снапшот PR) · UL-195 (правка и `version`) · UL-55 (worker) |
| UL-81 | BACKLOG | UL-63, UL-78 | UL-63 (карточка) · UL-78 (снапшоты PR) |
| UL-82 | BACKLOG | UL-76, UL-79, UL-73 | UL-76 (API подключения) · UL-79 (применение правил) · UL-73 (категории колонок) |
| UL-83 | BACKLOG | UL-198, UL-62, UL-69, UL-79, UL-80, UL-81 | UL-198 · UL-62 · UL-69 · UL-79 · UL-80 · UL-81 |
| UL-84 | BACKLOG | UL-83, UL-164, UL-199 | UL-83 (зелёный E2E) · UL-164 (`release.yml`) · UL-199 (опыт демо 1) |
| UL-85 | BACKLOG | UL-55, UL-49, UL-51, UL-67, UL-72, UL-78 | UL-55 (worker и outbox relay) · UL-49 (упоминания) · UL-51 (ветки) · UL-67 и UL-72 (события назначения и блокировки) · UL-78 (запросы ревью) |
| UL-86 | BACKLOG | UL-85, UL-184, UL-138 | UL-85 (API и события) · UL-184 (сокет-слой клиента) · UL-138 (Orval + MSW) |
| UL-87 | BACKLOG | UL-85, UL-155 | UL-85 (`NotificationService`) · UL-155 (профиль с часовым поясом) |
| UL-88 | BACKLOG | UL-163, UL-155, UL-169 | UL-163 (прод с TLS — Telegram шлёт webhook только на HTTPS) · UL-155 (страница настроек для отвязки) · UL-169 (redact в логах) |
| UL-89 | BACKLOG | UL-85, UL-87, UL-88 | UL-85 · UL-87 (DND и рабочие часы) · UL-88 (привязка) |
| UL-90 | BACKLOG | UL-85, UL-77, UL-74, UL-89 | UL-85 · UL-77 (вебхук GitHub с дедупом delivery) · UL-74 (планировщик «срок приближается») · UL-89 (ретрай `telegram.send`) |
| UL-91 | BACKLOG | UL-145, UL-195, UL-196 | UL-145 (AccessService) · UL-195 · UL-196 (правка и мягкое удаление) |
| UL-92 | BACKLOG | UL-91, UL-189, UL-48 | UL-91 (API поиска) · UL-189 (лента) · UL-48 (переход по `aroundSeq`) |
| UL-93 | BACKLOG | UL-55, UL-85, UL-51, UL-145 | UL-55 (worker) · UL-85 (напоминания идут через `NotificationService`) · UL-51 (ветки) · UL-145 (роли проекта) |
| UL-94 | BACKLOG | UL-93, UL-51, UL-66, UL-81 | UL-93 (API стендапов) · UL-51 (панель ветки) · UL-66 (ссылки на задачи) · UL-81 (отображение PR) |
| UL-95 | BACKLOG | UL-51, UL-145, UL-138 | UL-51 (ветки) · UL-145 (права проекта) · UL-138 (Orval) |
| UL-96 | BACKLOG | UL-95, UL-61, UL-63 | UL-95 (модель и вкладка) · UL-61 (задачи) · UL-63 (карточка задачи — показать связанные решения) |
| UL-97 | BACKLOG | UL-91, UL-93, UL-94 | UL-91 · UL-93 · UL-94 |
| UL-98 | BACKLOG | UL-55, UL-8 | UL-55 (воркер и очереди: ключи держат только воркеры) · UL-8 (Redis) |
| UL-99 | BACKLOG | UL-98, UL-55, UL-196, UL-51 | UL-98 (клиент `embed`) · UL-55 (воркер и outbox relay) · UL-196 (мягкое удаление — сюда добавляется удаление чанков) · UL-51 (ветки: один чанк на ветку) |
| UL-100 | BACKLOG | UL-99, UL-91, UL-145, UL-76 | UL-99 (чанки) · UL-91 (FTS по сообщениям) · UL-145 (`AccessService.listReadableChannelIds`) · UL-76 |
| UL-101 | BACKLOG | UL-100, UL-98 | UL-100 · UL-98 |
| UL-102 | BACKLOG | UL-184, UL-138 | UL-184 (сокет-слой и состояние соединения) · UL-138 (Orval + MSW) |
| UL-103 | BACKLOG | UL-47, UL-98, UL-101 | UL-47 (`last_read_seq`) · UL-98 · UL-101 (схема источников и проверка цитат) |
| UL-104 | BACKLOG | UL-93, UL-94, UL-98, UL-101 | UL-93 (стендапы и тред дня) · UL-94 (ответы) · UL-98 · UL-101 (цитаты) |
| UL-105 | BACKLOG | UL-98, UL-61, UL-62, UL-102 | UL-98 · UL-61 и UL-62 (модель задач и путь создания) · UL-102 (панель) |
| UL-106 | BACKLOG | UL-98, UL-64, UL-72, UL-78, UL-76, UL-104, UL-102 | UL-98 · UL-64 (история задач) · UL-72 (блокировки) · UL-78 (снапшот PR) · UL-76 (видимость репозиториев) · UL-104 (стендапы для отчёта) · UL-102 (панель) |
| UL-107 | BACKLOG | UL-95, UL-51, UL-98, UL-105 | UL-95 («Сохранить как решение») · UL-51 (ветки) · UL-98 · UL-105 (схема черновика) |
| UL-108 | BACKLOG | UL-100, UL-101 | UL-100 · UL-101 |
| UL-109 | BACKLOG | UL-189, UL-183, UL-186, UL-162, UL-174, UL-132 | UL-189 (виртуализация ленты) · UL-183 и UL-186 (идемпотентная отправка и догрузка) · UL-162 (два инстанса за Traefik) · UL-174 (метрика задержки) · UL-132 (тест двух инстансов как образец) |
| UL-110 | BACKLOG | UL-60, UL-97, UL-108 | UL-60 (файлы) · UL-97 (поиск и стендапы) · UL-108 (ИИ) |
| UL-111 | BACKLOG | UL-98, UL-56, UL-193 | UL-98 (лимит ИИ — тот же механизм) · UL-56 (проверка размера загрузки) · UL-193 (failed-состояние композера) |
| UL-112 | BACKLOG | UL-171, UL-172, UL-173, UL-55 | UL-171 · UL-172 (Prometheus и provisioning Grafana) · UL-173 (метрики api) · UL-55 (метрики очередей собирает воркер) |
| UL-113 | BACKLOG | UL-11, UL-134, UL-136 | UL-11 (первый README и `.env.example`) · UL-134 · UL-136 |
| UL-115 | BACKLOG | UL-109, UL-110, UL-113, UL-114 | UL-109 · UL-110 · UL-113 (демо-сценарий) · UL-114 |
| UL-116 | BACKLOG | UL-163, UL-171 | UL-163 (сервер, Traefik, TLS) · UL-171 (Prometheus) |
| UL-117 | BACKLOG | UL-116, UL-145, UL-179, UL-187 | UL-116 · UL-145 (`AccessService`) · UL-179 (закрытые каналы) · UL-187 (поток удаления из канала — сюда добавляется `removeParticipant`) |
| UL-118 | BACKLOG | UL-116, UL-117 | UL-116 · UL-117 (токен комнаты) |
| UL-119 | BACKLOG | UL-118, UL-117 | UL-118 · UL-117 (`canPublishSources` с `SCREEN_SHARE`) |
| UL-120 | BACKLOG | UL-118, UL-63, UL-51, UL-62 | UL-118 · UL-63 (карточка задачи) · UL-51 (ветки) · UL-62 (задача из сообщения) |
| UL-123 | TODO | UL-7, UL-8 | UL-7 (каркас NestJS) · UL-8 (compose с Redis) |
| UL-124 | TODO | UL-123, UL-7, UL-8 | UL-123 · UL-7 · UL-8 |
| UL-125 | TODO | UL-7 | UL-7 (Prisma 7 в каркасе) |
| UL-126 | TODO | UL-125 | UL-125 |
| UL-127 | TODO | UL-124, UL-125 | UL-124 · UL-125 |
| UL-128 | TODO | UL-6, UL-125, UL-127 | UL-6 (каркас web) · UL-125 · UL-127 |
| UL-129 | TODO | UL-128 | UL-128 |
| UL-130 | TODO | UL-125, UL-127, UL-128, UL-129 | UL-125 · UL-127 · UL-128 · UL-129 |
| UL-131 | TODO | UL-126, UL-128 | UL-126 · UL-128 |
| UL-132 | TODO | UL-124, UL-127 | UL-124 · UL-127 |
| UL-133 | TODO | UL-130, UL-132, UL-126 | UL-130 · UL-132 · UL-126 |
| UL-134 | TODO | UL-126, UL-130, UL-133 | UL-126 · UL-130 · UL-133 (ADR описывает то, что реально заработало) |
| UL-135 | TODO | UL-129, UL-130, UL-131, UL-133 | UL-129 · UL-130 · UL-131 · UL-133 |
| UL-136 | TODO | UL-3 | UL-3 (формат ADR) |
| UL-137 | TODO | UL-7 | UL-7 (каркас api) |
| UL-138 | TODO | UL-6, UL-137 | UL-6 (каркас web) · UL-137 |
| UL-139 | TODO | UL-6, UL-7, UL-8, UL-137 | UL-6 · UL-7 · UL-8 · UL-137 (`ZodValidationPipe`) |
| UL-140 | TODO | UL-139 | UL-139 |
| UL-141 | TODO | UL-140 | UL-140 |
| UL-142 | TODO | UL-141 | UL-141 |
| UL-143 | TODO | UL-140 | UL-140 |
| UL-144 | TODO | UL-143, UL-138 | UL-143 (API списка и создания уже есть) · UL-138 (хуки) |
| UL-145 | TODO | UL-136, UL-143 | UL-136 · UL-143 |
| UL-146 | TODO | UL-143, UL-144, UL-145 | UL-143 · UL-144 (сайдбар) · UL-145 |
| UL-147 | TODO | UL-146 | UL-146 |
| UL-148 | TODO | UL-143, UL-144, UL-145 | UL-143 · UL-144 · UL-145 |
| UL-149 | TODO | UL-148 | UL-148 |
| UL-150 | TODO | UL-148 | UL-148 |
| UL-151 | TODO | UL-144, UL-145, UL-148 | UL-144 · UL-145 · UL-148 (чтобы в пространстве был второй участник) |
| UL-152 | TODO | UL-151 | UL-151 |
| UL-153 | TODO | UL-6 | UL-6 |
| UL-154 | TODO | UL-153 | UL-153 |
| UL-155 | TODO | UL-140, UL-144 | UL-140 · UL-144 (шапка) |
| UL-156 | TODO | UL-146 | UL-146 (таблицы пользователей, пространств и проектов уже есть) |
| UL-157 | TODO | UL-141, UL-142, UL-207 | UL-141 · UL-142 · UL-207 (обвязка e2e) |
| UL-158 | TODO | UL-139, UL-140, UL-207 | UL-139 · UL-140 · UL-207 (обвязка e2e) |
| UL-159 | TODO | UL-139, UL-140 | UL-139 · UL-140 |
| UL-160 | TODO | UL-141, UL-158 | UL-141 · UL-158 |
| UL-161 | TODO | UL-141, UL-159, UL-207 | UL-141 · UL-159 (ограничение попыток) · UL-207 (обвязка e2e) |
| UL-162 | TODO | UL-8, UL-123 | UL-8 · UL-123 |
| UL-163 | TODO | UL-162 | UL-162 |
| UL-164 | TODO | UL-163, UL-7 | UL-163 · UL-7 (настоящий образ api и `prisma migrate deploy`) |
| UL-165 | TODO | UL-164 | UL-164 |
| UL-166 | TODO | UL-163, UL-164 | UL-163 · UL-164 (на проде живая версия) |
| UL-168 | TODO | UL-7 | UL-7 |
| UL-169 | TODO | UL-168 | UL-168 |
| UL-170 | TODO | UL-162, UL-167, UL-169 | UL-162 · UL-167 · UL-169 |
| UL-171 | TODO | UL-162 | UL-162 |
| UL-172 | TODO | UL-170, UL-171 | UL-170 · UL-171 |
| UL-173 | TODO | UL-7, UL-171 | UL-7 · UL-171 (чтобы проверить сбор) |
| UL-174 | TODO | UL-172, UL-173, UL-124, UL-125 | UL-172 · UL-173 · UL-124 (сокет) · UL-125 (отправка) |
| UL-175 | TODO | UL-162, UL-167 | UL-162 · UL-167 |
| UL-176 | TODO | UL-168, UL-169, UL-175 | UL-168 · UL-169 · UL-175 |
| UL-177 | TODO | UL-6, UL-175 | UL-6 · UL-175 |
| UL-178 | TODO | UL-144, UL-145, UL-146 | UL-144 (сайдбар) · UL-145 (AccessService) · UL-146 (проекты) |
| UL-179 | TODO | UL-178 | UL-178 |
| UL-180 | TODO | UL-178 | UL-178 |
| UL-181 | TODO | UL-178, UL-179 | UL-178 · UL-179 (участники канала) |
| UL-182 | TODO | UL-181 | UL-181 |
| UL-183 | TODO | UL-125, UL-130, UL-134, UL-178 | UL-125 · UL-130 · UL-134 · UL-178 |
| UL-184 | TODO | UL-124, UL-128, UL-132, UL-134, UL-141, UL-178 | UL-124 · UL-128 · UL-132 · UL-134 · UL-141 (токен и его обновление) · UL-178 (каналы и членство) |
| UL-185 | TODO | UL-183, UL-184 | UL-183 · UL-184 |
| UL-186 | TODO | UL-184, UL-185 | UL-184 · UL-185 (API `afterSeq` есть с UL-183) |
| UL-187 | TODO | UL-179, UL-152, UL-185, UL-132, UL-157 | UL-179 (удаление из канала) · UL-152 (удаление из пространства) · UL-185 · UL-132 (стенд двух приложений) · UL-157 (завершение сессии) |
| UL-188 | TODO | UL-183 | UL-183 (таблица сообщений и API истории) |
| UL-189 | TODO | UL-183, UL-185, UL-188 | UL-183 · UL-185 · UL-188 |
| UL-190 | TODO | UL-189 | UL-189 |
| UL-191 | TODO | UL-183 | UL-183 (сообщения на странице канала) |
| UL-192 | TODO | UL-183, UL-191 | UL-183 (отправка уже работает) · UL-191 |
| UL-193 | TODO | UL-183, UL-185 | UL-183 · UL-185 |
| UL-194 | TODO | UL-193 | UL-193 |
| UL-195 | TODO | UL-183, UL-185 | UL-183 · UL-185 |
| UL-196 | TODO | UL-195 | UL-195 |
| UL-197 | TODO | UL-207, UL-156 | UL-207 (базовая обвязка) · UL-156 (seed) |
| UL-198 | TODO | UL-146, UL-148, UL-179, UL-185, UL-187 | UL-146 · UL-148 · UL-179 · UL-185 · UL-187 |
| UL-199 | TODO | UL-198, UL-165, UL-166 | UL-198 · UL-165 (релиз с откатом) · UL-166 (доступность прода) |
| UL-200 | TODO | UL-183, UL-195, UL-145 | UL-183 (сообщения) · UL-195 (меню сообщения) · UL-145 (`AccessService`) |
| UL-201 | TODO | UL-183, UL-192, UL-193 | UL-183 · UL-192 (композер) · UL-193 (надёжная отправка) |
| UL-202 | TODO | UL-75, UL-74, UL-195 | UL-75 (раздел «Моя работа») · UL-74 (планировщик — тот же механизм) · UL-195 (меню сообщения) |
| UL-203 | TODO | UL-68, UL-69 | UL-68 (API перемещения) · UL-69 (доска) |
| UL-204 | TODO | UL-78, UL-79, UL-82 | UL-78 (обработчик событий PR) · UL-79 (правила автопереходов) · UL-82 (экран правил) |
| UL-205 | TODO | UL-76, UL-78, UL-80 | UL-76 (подключение репозитория) · UL-78 (снапшот PR) · UL-80 (сообщение о PR — та же карточка) |
| UL-206 | TODO | UL-85, UL-87, UL-89 | UL-85 (сервис уведомлений) · UL-87 («Не беспокоить» и рабочие часы) · UL-89 (доставка в Telegram — образец второго канала) |
| UL-207 | TODO | UL-140, UL-142, UL-156 | UL-140 (вход) · UL-142 (выход) · UL-156 (seed) |

## Skipped

Nothing skipped.

## Ambiguous (not linked)

| Reason | Ticket | Suggested keys | Excerpt |
|---|---|---|---|
| hedged_item | UL-197 | UL-162, UL-123 | compose с двумя api — прод-compose из UL-162 или dev-compose из UL-123 |
| keys_after_semicolon | UL-99 | UL-61, UL-95, UL-93 | источники задач, решений и стендапов — UL-61, UL-95, UL-93 |
| keys_after_semicolon | UL-103 | UL-102 | показ — через панель UL-102 |
| keys_after_semicolon | UL-110 | UL-76, UL-77 | GitHub — UL-76, UL-77 |
| keys_after_semicolon | UL-114 | UL-83 | UL-83 (E2E полного сценария ТЗ) как готовый чек-лист прохода |
| keys_after_semicolon | UL-115 | UL-164 | UL-164 (`release.yml`) |
| keys_after_semicolon | UL-116 | UL-115 | по роадмапу фаза идёт после фазы 14 (UL-115) |
| keys_after_semicolon | UL-120 | UL-105 | предложение задач по итогу — UL-105, если он сделан |
| keys_after_semicolon | UL-127 | UL-126 | повтор проверяется после UL-126 |
| keys_after_semicolon | UL-175 | UL-163 | на сервер — после UL-163 |
| no_key_item | UL-114 | — | основные тикеты фазы 13 на проде |
| no_key_item | UL-199 | — | остальные тикеты фазы 5 |
| no_needs_clause | UL-10 | UL-9 | Бесплатный CodeRabbit нужен публичный репозиторий: решение лида (README «Repository rules and the GitHub Free gap», UL-9). Подключение GitHub App к организации… |
| prose_item | UL-102 | UL-101 | контракт `AiRequest` и событий из UL-101 |
| prose_item | UL-110 | UL-187 | готовые тесты-кирпичи UL-187 (сокет) |
| prose_item | UL-198 | UL-197, UL-143 | UL-197 и готовые шаги сценария: UL-143 |

## Info

| Reason | Ticket | Keys | Excerpt |
|---|---|---|---|
| explicit_none | UL-3 | — | Ничего не ждёт. Разблокирует: распределение UL-6…UL-12 (у каждого исполнитель и пара), правила ревью для UL-9 / UL-10, первый пятничный отчёт. |
| explicit_none | UL-167 | — | Ничего не нужно. Разблокирует: UL-170 (Alloy), UL-175 (GlitchTip). |
| key_in_parentheses | UL-186 | UL-183 | UL-185 (API `afterSeq` есть с UL-183) |
| mentioned_elsewhere | UL-6 | UL-9 | . Job `steiger` в `ci.yml` и его обязательность — вместе с лидом (`.github/` под CODEOWNERS, CI-тикет UL-9 у лида). . |
| mentioned_elsewhere | UL-9 | UL-6, UL-12 | . Решение лида о публичности репозитория. Обязательную проверку `steiger` добавляет UL-6, сборку Storybook — UL-12. . |
| mentioned_elsewhere | UL-47 | UL-49 | . Счётчик упоминаний считает по таблице `mentions` из UL-49 — договоритесь о схеме заранее. . |
| mentioned_elsewhere | UL-49 | UL-55 | . Долговечное уведомление через outbox — после UL-55. . |
| mentioned_elsewhere | UL-86 | UL-48 | . Переходы к сообщению — по механике UL-48. . |
| mentioned_elsewhere | UL-99 | UL-8 | . Новых пакетов нет: pgvector уже в образе Postgres (UL-8). . |
| mentioned_elsewhere | UL-115 | UL-199, UL-84 | . Так же проходили UL-199 и UL-84. . |
| mentioned_elsewhere | UL-125 | UL-183 | . . В фазе 5 этот код переезжает на настоящие каналы в UL-183. |
| mentioned_elsewhere | UL-132 | UL-9 | . Изменения в `ci.yml` — вместе с лидом (`.github/` под CODEOWNERS, UL-9). . |
| mentioned_elsewhere | UL-135 | UL-199 | . Запись пригодится на демо 1 (UL-199). |
| mentioned_elsewhere | UL-140 | UL-139 | . Макет экрана входа: если его нет — см. правило в UL-139. . |
| mentioned_elsewhere | UL-142 | UL-140, UL-144 | . Кнопка временно живёт на странице из UL-140; в шапку её перенесёт UL-144. . |
| mentioned_elsewhere | UL-143 | UL-139 | . Макет экрана создания: если его нет — см. правило в UL-139. . |
| mentioned_elsewhere | UL-146 | UL-139 | . Макет списка и формы проекта: если его нет — см. правило в UL-139. . |
| mentioned_elsewhere | UL-148 | UL-139 | . Макет окна приглашения и страницы принятия: если его нет — см. правило в UL-139. . |
| mentioned_elsewhere | UL-149 | UL-139 | . Макет списка приглашений: если его нет — см. правило в UL-139. |
| mentioned_elsewhere | UL-150 | UL-139 | . Макет сообщений на странице приглашения: если его нет — см. правило в UL-139. |
| mentioned_elsewhere | UL-151 | UL-139 | . Макет экрана участников: если его нет — см. правило в UL-139. . |
| mentioned_elsewhere | UL-153 | UL-139 | . Макет лендинга нужен до начала. Экран регистрации (UL-139) желателен: без него CTA ведёт на заглушку. . |
| mentioned_elsewhere | UL-155 | UL-139, UL-87, UL-93 | . Макет экрана настроек: если его нет — см. правило в UL-139. Дальше на часовой пояс опираются рабочие часы (UL-87) и стендапы (UL-93). |
| mentioned_elsewhere | UL-157 | UL-139, UL-155, UL-187 | . Макет раздела «Устройства»: если его нет — см. правило в UL-139. Раздел живёт на экране настроек из UL-155; если его ещё нет — на отдельной странице, которую… |
| mentioned_elsewhere | UL-158 | UL-139 | . На проде почта идёт через Resend: домен отправителя и API-ключ заводит лид, ключ лежит только в секретах. Тикет закрывается на dev-почте; проверка на проде —… |
| mentioned_elsewhere | UL-159 | UL-161 | . Макет не нужен: меняются только тексты ошибок. Когда появится 2FA (UL-161), минимальную длину для таких аккаунтов можно снизить до 8 — это отдельное решение,… |
| mentioned_elsewhere | UL-160 | UL-139, UL-76 | . Макет кнопки и раздела настроек: если его нет — см. правило в UL-139. Это не то же самое, что подключение репозитория в фазе 10 (UL-76): там GitHub App проек… |
| mentioned_elsewhere | UL-161 | UL-157, UL-139, UL-160 | . Раздел живёт рядом с «Устройствами» из UL-157. Макет: если его нет — см. правило в UL-139. Вход через GitHub (UL-160) второго шага не требует: фактор проверя… |
| mentioned_elsewhere | UL-170 | UL-163 | . Проверить можно локально на прод-compose, на сервер выкатывается после UL-163. . |
| mentioned_elsewhere | UL-179 | UL-178 | . Макет участников канала: если его нет — см. правило в UL-178. . |
| mentioned_elsewhere | UL-180 | UL-178, UL-183, UL-192 | . Макет настроек канала: если его нет — см. правило в UL-178. `assertCanWrite` используют отправка (UL-183) и композер (UL-192): если они сделаны раньше, подкл… |
| mentioned_elsewhere | UL-181 | UL-178 | . Макет раздела ЛС: если его нет — см. правило в UL-178. . |
| mentioned_elsewhere | UL-182 | UL-178 | . Макет окна выбора людей: если его нет — см. правило в UL-178. |
| mentioned_elsewhere | UL-183 | UL-189, UL-192 | . Макет не нужен: список и поле временные, их заменят UL-189 и UL-192. . |
| mentioned_elsewhere | UL-184 | UL-186 | . Макет не нужен: индикатор временный, баннер делает UL-186. . |
| mentioned_elsewhere | UL-193 | UL-189, UL-192 | . Лучше после UL-189 и UL-192: иначе статусы придётся переносить из временного списка в ленту. Макет статусов сообщения: если его нет — собери из UI-кита и поп… |
| mentioned_elsewhere | UL-195 | UL-189 | . Лучше после UL-189, чтобы не переносить редактор из временного списка. Макет меню сообщения и редактора: если его нет — собери из UI-кита и поправь до закрыт… |
| mentioned_elsewhere | UL-201 | UL-74, UL-200 | . Очередь задач появляется в фазе 7 или 9 (планировщик UL-74): если её ещё нет, согласуй с BE-саблидом, кто её заводит. Макет: если его нет — см. правило в UL-… |
| mentioned_elsewhere | UL-202 | UL-85, UL-200 | . Уведомление идёт через сервис уведомлений фазы 11 (UL-85); если его ещё нет — сообщением от системного бота в личку. Макет: если его нет — см. правило в UL-2… |
| mentioned_elsewhere | UL-205 | UL-80 | . Макет: карточка из UL-80, отдельный не нужен, если она уже нарисована. |
| mentioned_elsewhere | UL-206 | UL-200 | . Макет подсказки и переключателя: если его нет — см. правило в UL-200. |
| mentioned_elsewhere | UL-207 | UL-9 | . Изменения в `ci.yml` — вместе с лидом (`.github/` под CODEOWNERS, UL-9). . |
| no_dependency_line | UL-4 | — | — |
| no_dependency_line | UL-5 | — | — |

## Разблокирует cross-check (informational)

Never an error and never a link: the `Разблокирует` sentences disagree with the needs often. Counts: 84 unblocks_not_mirrored, 176 need_not_claimed, 1 unblocks_missing_target, 2 unblocks_range.

### Claims with no matching need (the other ticket does not need it) (84)

- UL-3 unblocks UL-9
- UL-3 unblocks UL-10
- UL-6 unblocks UL-155
- UL-7 unblocks UL-140
- UL-7 unblocks UL-145
- UL-9 unblocks UL-10
- UL-12 unblocks UL-153
- UL-12 unblocks UL-140
- UL-47 unblocks UL-86
- UL-48 unblocks UL-86
- UL-49 unblocks UL-47
- UL-52 unblocks UL-85
- UL-54 unblocks UL-109
- UL-55 unblocks UL-49
- UL-56 unblocks UL-63
- UL-58 unblocks UL-110
- UL-62 unblocks UL-63
- UL-62 unblocks UL-66
- UL-65 unblocks UL-83
- UL-66 unblocks UL-83
- UL-67 unblocks UL-90
- UL-70 unblocks UL-79
- UL-70 unblocks UL-83
- UL-71 unblocks UL-83
- UL-73 unblocks UL-79
- UL-74 unblocks UL-85
- UL-75 unblocks UL-83
- UL-76 unblocks UL-78
- UL-77 unblocks UL-79
- UL-77 unblocks UL-80
- UL-82 unblocks UL-83
- UL-82 unblocks UL-84
- UL-86 unblocks UL-87
- UL-89 unblocks UL-93
- UL-90 unblocks UL-93
- UL-90 unblocks UL-110
- UL-96 unblocks UL-107
- UL-97 unblocks UL-108
- UL-100 unblocks UL-110
- UL-101 unblocks UL-102
- UL-101 unblocks UL-106
- UL-102 unblocks UL-103
- UL-102 unblocks UL-107
- UL-103 unblocks UL-113
- UL-103 unblocks UL-115
- UL-105 unblocks UL-120
- UL-111 unblocks UL-109
- UL-111 unblocks UL-110
- UL-112 unblocks UL-115
- UL-115 unblocks UL-116
- UL-123 unblocks UL-132
- UL-126 unblocks UL-193
- UL-128 unblocks UL-135
- UL-128 unblocks UL-185
- UL-129 unblocks UL-184
- UL-129 unblocks UL-186
- UL-130 unblocks UL-186
- UL-131 unblocks UL-193
- UL-132 unblocks UL-197
- UL-133 unblocks UL-198
- UL-136 unblocks UL-146
- UL-136 unblocks UL-148
- UL-136 unblocks UL-151
- UL-136 unblocks UL-178
- UL-136 unblocks UL-179
- UL-140 unblocks UL-142
- UL-145 unblocks UL-152
- UL-145 unblocks UL-179
- UL-163 unblocks UL-77
- UL-164 unblocks UL-199
- UL-168 unblocks UL-170
- UL-174 unblocks UL-112
- UL-184 unblocks UL-187
- UL-185 unblocks UL-190
- UL-186 unblocks UL-198
- UL-187 unblocks UL-110
- UL-188 unblocks UL-199
- UL-188 unblocks UL-109
- UL-190 unblocks UL-198
- UL-192 unblocks UL-193
- UL-193 unblocks UL-198
- UL-197 unblocks UL-198
- UL-197 unblocks UL-54
- UL-197 unblocks UL-83

### Needs not mirrored (the needed ticket's Разблокирует does not name it) (176)

- UL-6 needs UL-4
- UL-6 needs UL-5
- UL-7 needs UL-4
- UL-7 needs UL-5
- UL-8 needs UL-4
- UL-9 needs UL-4
- UL-9 needs UL-5
- UL-47 needs UL-178
- UL-47 needs UL-181
- UL-47 needs UL-183
- UL-48 needs UL-184
- UL-49 needs UL-183
- UL-50 needs UL-124
- UL-50 needs UL-184
- UL-51 needs UL-183
- UL-51 needs UL-192
- UL-51 needs UL-195
- UL-52 needs UL-184
- UL-52 needs UL-189
- UL-53 needs UL-145
- UL-53 needs UL-189
- UL-53 needs UL-195
- UL-54 needs UL-132
- UL-55 needs UL-7
- UL-55 needs UL-8
- UL-55 needs UL-162
- UL-55 needs UL-164
- UL-55 needs UL-173
- UL-56 needs UL-145
- UL-56 needs UL-178
- UL-58 needs UL-145
- UL-59 needs UL-189
- UL-61 needs UL-7
- UL-61 needs UL-145
- UL-61 needs UL-146
- UL-62 needs UL-138
- UL-62 needs UL-189
- UL-62 needs UL-192
- UL-63 needs UL-138
- UL-65 needs UL-61
- UL-66 needs UL-61
- UL-66 needs UL-191
- UL-67 needs UL-55
- UL-69 needs UL-138
- UL-70 needs UL-54
- UL-72 needs UL-69
- UL-74 needs UL-55
- UL-74 needs UL-61
- UL-75 needs UL-61
- UL-76 needs UL-145
- UL-76 needs UL-163
- UL-76 needs UL-169
- UL-76 needs UL-178
- UL-77 needs UL-169
- UL-78 needs UL-61
- UL-80 needs UL-55
- UL-80 needs UL-195
- UL-84 needs UL-164
- UL-84 needs UL-199
- UL-85 needs UL-51
- UL-85 needs UL-78
- UL-86 needs UL-138
- UL-86 needs UL-184
- UL-87 needs UL-155
- UL-88 needs UL-155
- UL-88 needs UL-163
- UL-88 needs UL-169
- UL-91 needs UL-145
- UL-91 needs UL-195
- UL-91 needs UL-196
- UL-92 needs UL-48
- UL-92 needs UL-189
- UL-93 needs UL-145
- UL-94 needs UL-51
- UL-94 needs UL-66
- UL-94 needs UL-81
- UL-95 needs UL-51
- UL-95 needs UL-138
- UL-95 needs UL-145
- UL-96 needs UL-61
- UL-96 needs UL-63
- UL-98 needs UL-8
- UL-98 needs UL-55
- UL-99 needs UL-196
- UL-100 needs UL-76
- UL-100 needs UL-145
- UL-102 needs UL-138
- UL-102 needs UL-184
- UL-105 needs UL-61
- UL-105 needs UL-62
- UL-106 needs UL-64
- UL-106 needs UL-72
- UL-106 needs UL-76
- UL-106 needs UL-78
- UL-109 needs UL-132
- UL-109 needs UL-162
- UL-109 needs UL-174
- UL-109 needs UL-183
- UL-109 needs UL-186
- UL-109 needs UL-189
- UL-111 needs UL-56
- UL-111 needs UL-193
- UL-112 needs UL-55
- UL-112 needs UL-171
- UL-112 needs UL-173
- UL-113 needs UL-134
- UL-113 needs UL-136
- UL-116 needs UL-163
- UL-116 needs UL-171
- UL-117 needs UL-145
- UL-117 needs UL-179
- UL-120 needs UL-51
- UL-120 needs UL-62
- UL-120 needs UL-63
- UL-123 needs UL-7
- UL-123 needs UL-8
- UL-133 needs UL-126
- UL-135 needs UL-130
- UL-136 needs UL-3
- UL-137 needs UL-7
- UL-139 needs UL-8
- UL-144 needs UL-138
- UL-148 needs UL-144
- UL-151 needs UL-144
- UL-155 needs UL-140
- UL-155 needs UL-144
- UL-156 needs UL-146
- UL-158 needs UL-139
- UL-158 needs UL-140
- UL-159 needs UL-139
- UL-159 needs UL-140
- UL-160 needs UL-141
- UL-161 needs UL-141
- UL-161 needs UL-159
- UL-164 needs UL-7
- UL-173 needs UL-7
- UL-174 needs UL-125
- UL-177 needs UL-6
- UL-181 needs UL-179
- UL-183 needs UL-125
- UL-184 needs UL-124
- UL-184 needs UL-178
- UL-187 needs UL-152
- UL-187 needs UL-157
- UL-188 needs UL-183
- UL-189 needs UL-185
- UL-191 needs UL-183
- UL-192 needs UL-183
- UL-197 needs UL-156
- UL-198 needs UL-146
- UL-198 needs UL-148
- UL-198 needs UL-179
- UL-198 needs UL-185
- UL-200 needs UL-145
- UL-200 needs UL-183
- UL-200 needs UL-195
- UL-201 needs UL-183
- UL-201 needs UL-192
- UL-201 needs UL-193
- UL-202 needs UL-74
- UL-202 needs UL-75
- UL-202 needs UL-195
- UL-203 needs UL-68
- UL-203 needs UL-69
- UL-204 needs UL-78
- UL-204 needs UL-79
- UL-204 needs UL-82
- UL-205 needs UL-76
- UL-205 needs UL-78
- UL-205 needs UL-80
- UL-206 needs UL-85
- UL-206 needs UL-87
- UL-206 needs UL-89
- UL-207 needs UL-140
- UL-207 needs UL-142
- UL-207 needs UL-156

### Claims a ticket that does not exist (1)

- UL-9 unblocks UL-31

### Ranges (kept as text, never expanded) (2)

- UL-3: UL-6…UL-12
- UL-98: UL-103–UL-107

## How to apply

Only after the lead's yes (D-11): run the same command against the production database inside the api container with `--as <lead>` to preview it there, then add `--apply`. It writes through the ticket service with notifications off (no bell, no Telegram), never removes a link and never edits a body. A second run adds nothing, and it never brings back a link someone removed (`previously_removed`).
