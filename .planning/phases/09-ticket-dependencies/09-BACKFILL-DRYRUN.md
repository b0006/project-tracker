# Dependency backfill report

> Phase 9 dry run (D-11, D-14). The input is a JSON copy of the live tickets taken on 2026-11-12
> (169 tickets), read with `backfill-dependencies --from-json` (preview only). Nothing was written
> to any database, and no live API was called. Applying it on production waits for the lead's
> separate yes; see "How to apply" at the end.

Source: `tickets.json`. Mode: preview, nothing was written. Credited to: nobody (a file preview).

## Summary

- tickets: 169 read, 167 with a dependency line
- links: 423 to add on 163 tickets
- skipped: 0 self_link, 0 missing_target, 0 already_linked, 0 would_loop, 0 too_many
- ambiguous (not linked): 16 findings on 14 tickets (1 hedged_item, 9 keys_after_semicolon, 2 no_key_item, 1 no_needs_clause, 3 prose_item)
- info: 2 explicit_none, 1 key_in_parentheses, 39 mentioned_elsewhere, 2 no_dependency_line
- Разблокирует cross-check (informational): 84 unblocks_not_mirrored, 176 need_not_claimed, 1 unblocks_missing_target, 2 unblocks_range

## Will link

| Ticket | Status | Needs (links to add) |
|---|---|---|
| UL-6 | DONE | UL-4, UL-5 |
| UL-7 | DONE | UL-4, UL-5, UL-8 |
| UL-8 | DONE | UL-4 |
| UL-9 | DONE | UL-4, UL-5 |
| UL-11 | DONE | UL-6, UL-7, UL-8 |
| UL-12 | DONE | UL-6 |
| UL-47 | BACKLOG | UL-183, UL-178, UL-181 |
| UL-48 | BACKLOG | UL-184, UL-189, UL-47 |
| UL-49 | BACKLOG | UL-183, UL-195 |
| UL-50 | BACKLOG | UL-124, UL-184 |
| UL-51 | BACKLOG | UL-183, UL-189, UL-192, UL-195 |
| UL-52 | BACKLOG | UL-184, UL-189 |
| UL-53 | BACKLOG | UL-145, UL-189, UL-195 |
| UL-54 | BACKLOG | UL-132, UL-47, UL-48, UL-50 |
| UL-55 | BACKLOG | UL-7, UL-8, UL-162, UL-164, UL-173 |
| UL-56 | BACKLOG | UL-8, UL-145, UL-178 |
| UL-57 | BACKLOG | UL-55, UL-56 |
| UL-58 | BACKLOG | UL-145, UL-56 |
| UL-59 | BACKLOG | UL-189, UL-192, UL-56, UL-57, UL-58 |
| UL-60 | BACKLOG | UL-187, UL-197, UL-58 |
| UL-61 | BACKLOG | UL-7, UL-146, UL-145 |
| UL-62 | BACKLOG | UL-61, UL-189, UL-192, UL-138 |
| UL-63 | BACKLOG | UL-61, UL-138, UL-59 |
| UL-64 | BACKLOG | UL-61, UL-63 |
| UL-65 | BACKLOG | UL-51, UL-61, UL-63 |
| UL-66 | BACKLOG | UL-61, UL-191, UL-63 |
| UL-67 | BACKLOG | UL-55, UL-61 |
| UL-68 | BACKLOG | UL-61 |
| UL-69 | BACKLOG | UL-68, UL-138 |
| UL-70 | BACKLOG | UL-68, UL-69, UL-54 |
| UL-71 | BACKLOG | UL-69 |
| UL-72 | BACKLOG | UL-63, UL-64, UL-67, UL-69 |
| UL-73 | BACKLOG | UL-68, UL-69 |
| UL-74 | BACKLOG | UL-55, UL-61, UL-67 |
| UL-75 | BACKLOG | UL-61, UL-49, UL-78 |
| UL-76 | BACKLOG | UL-145, UL-178, UL-163, UL-169 |
| UL-77 | BACKLOG | UL-55, UL-76, UL-169 |
| UL-78 | BACKLOG | UL-77, UL-61 |
| UL-79 | BACKLOG | UL-78, UL-68, UL-64 |
| UL-80 | BACKLOG | UL-78, UL-195, UL-55 |
| UL-81 | BACKLOG | UL-63, UL-78 |
| UL-82 | BACKLOG | UL-76, UL-79, UL-73 |
| UL-83 | BACKLOG | UL-198, UL-62, UL-69, UL-79, UL-80, UL-81 |
| UL-84 | BACKLOG | UL-83, UL-164, UL-199 |
| UL-85 | BACKLOG | UL-55, UL-49, UL-51, UL-67, UL-72, UL-78 |
| UL-86 | BACKLOG | UL-85, UL-184, UL-138 |
| UL-87 | BACKLOG | UL-85, UL-155 |
| UL-88 | BACKLOG | UL-163, UL-155, UL-169 |
| UL-89 | BACKLOG | UL-85, UL-87, UL-88 |
| UL-90 | BACKLOG | UL-85, UL-77, UL-74, UL-89 |
| UL-91 | BACKLOG | UL-145, UL-195, UL-196 |
| UL-92 | BACKLOG | UL-91, UL-189, UL-48 |
| UL-93 | BACKLOG | UL-55, UL-85, UL-51, UL-145 |
| UL-94 | BACKLOG | UL-93, UL-51, UL-66, UL-81 |
| UL-95 | BACKLOG | UL-51, UL-145, UL-138 |
| UL-96 | BACKLOG | UL-95, UL-61, UL-63 |
| UL-97 | BACKLOG | UL-91, UL-93, UL-94 |
| UL-98 | BACKLOG | UL-55, UL-8 |
| UL-99 | BACKLOG | UL-98, UL-55, UL-196, UL-51 |
| UL-100 | BACKLOG | UL-99, UL-91, UL-145, UL-76 |
| UL-101 | BACKLOG | UL-100, UL-98 |
| UL-102 | BACKLOG | UL-184, UL-138 |
| UL-103 | BACKLOG | UL-47, UL-98, UL-101 |
| UL-104 | BACKLOG | UL-93, UL-94, UL-98, UL-101 |
| UL-105 | BACKLOG | UL-98, UL-61, UL-62, UL-102 |
| UL-106 | BACKLOG | UL-98, UL-64, UL-72, UL-78, UL-76, UL-104, UL-102 |
| UL-107 | BACKLOG | UL-95, UL-51, UL-98, UL-105 |
| UL-108 | BACKLOG | UL-100, UL-101 |
| UL-109 | BACKLOG | UL-189, UL-183, UL-186, UL-162, UL-174, UL-132 |
| UL-110 | BACKLOG | UL-60, UL-97, UL-108 |
| UL-111 | BACKLOG | UL-98, UL-56, UL-193 |
| UL-112 | BACKLOG | UL-171, UL-172, UL-173, UL-55 |
| UL-113 | BACKLOG | UL-11, UL-134, UL-136 |
| UL-115 | BACKLOG | UL-109, UL-110, UL-113, UL-114 |
| UL-116 | BACKLOG | UL-163, UL-171 |
| UL-117 | BACKLOG | UL-116, UL-145, UL-179, UL-187 |
| UL-118 | BACKLOG | UL-116, UL-117 |
| UL-119 | BACKLOG | UL-118, UL-117 |
| UL-120 | BACKLOG | UL-118, UL-63, UL-51, UL-62 |
| UL-123 | TODO | UL-7, UL-8 |
| UL-124 | TODO | UL-123, UL-7, UL-8 |
| UL-125 | TODO | UL-7 |
| UL-126 | TODO | UL-125 |
| UL-127 | TODO | UL-124, UL-125 |
| UL-128 | TODO | UL-6, UL-125, UL-127 |
| UL-129 | TODO | UL-128 |
| UL-130 | TODO | UL-125, UL-127, UL-128, UL-129 |
| UL-131 | TODO | UL-126, UL-128 |
| UL-132 | TODO | UL-124, UL-127 |
| UL-133 | TODO | UL-130, UL-132, UL-126 |
| UL-134 | TODO | UL-126, UL-130, UL-133 |
| UL-135 | TODO | UL-129, UL-130, UL-131, UL-133 |
| UL-136 | TODO | UL-3 |
| UL-137 | TODO | UL-7 |
| UL-138 | TODO | UL-6, UL-137 |
| UL-139 | TODO | UL-6, UL-7, UL-8, UL-137 |
| UL-140 | TODO | UL-139 |
| UL-141 | TODO | UL-140 |
| UL-142 | TODO | UL-141 |
| UL-143 | TODO | UL-140 |
| UL-144 | TODO | UL-143, UL-138 |
| UL-145 | TODO | UL-136, UL-143 |
| UL-146 | TODO | UL-143, UL-144, UL-145 |
| UL-147 | TODO | UL-146 |
| UL-148 | TODO | UL-143, UL-144, UL-145 |
| UL-149 | TODO | UL-148 |
| UL-150 | TODO | UL-148 |
| UL-151 | TODO | UL-144, UL-145, UL-148 |
| UL-152 | TODO | UL-151 |
| UL-153 | TODO | UL-6 |
| UL-154 | TODO | UL-153 |
| UL-155 | TODO | UL-140, UL-144 |
| UL-156 | TODO | UL-146 |
| UL-157 | TODO | UL-141, UL-142, UL-207 |
| UL-158 | TODO | UL-139, UL-140, UL-207 |
| UL-159 | TODO | UL-139, UL-140 |
| UL-160 | TODO | UL-141, UL-158 |
| UL-161 | TODO | UL-141, UL-159, UL-207 |
| UL-162 | TODO | UL-8, UL-123 |
| UL-163 | TODO | UL-162 |
| UL-164 | TODO | UL-163, UL-7 |
| UL-165 | TODO | UL-164 |
| UL-166 | TODO | UL-163, UL-164 |
| UL-168 | TODO | UL-7 |
| UL-169 | TODO | UL-168 |
| UL-170 | TODO | UL-162, UL-167, UL-169 |
| UL-171 | TODO | UL-162 |
| UL-172 | TODO | UL-170, UL-171 |
| UL-173 | TODO | UL-7, UL-171 |
| UL-174 | TODO | UL-172, UL-173, UL-124, UL-125 |
| UL-175 | TODO | UL-162, UL-167 |
| UL-176 | TODO | UL-168, UL-169, UL-175 |
| UL-177 | TODO | UL-6, UL-175 |
| UL-178 | TODO | UL-144, UL-145, UL-146 |
| UL-179 | TODO | UL-178 |
| UL-180 | TODO | UL-178 |
| UL-181 | TODO | UL-178, UL-179 |
| UL-182 | TODO | UL-181 |
| UL-183 | TODO | UL-125, UL-130, UL-134, UL-178 |
| UL-184 | TODO | UL-124, UL-128, UL-132, UL-134, UL-141, UL-178 |
| UL-185 | TODO | UL-183, UL-184 |
| UL-186 | TODO | UL-184, UL-185 |
| UL-187 | TODO | UL-179, UL-152, UL-185, UL-132, UL-157 |
| UL-188 | TODO | UL-183 |
| UL-189 | TODO | UL-183, UL-185, UL-188 |
| UL-190 | TODO | UL-189 |
| UL-191 | TODO | UL-183 |
| UL-192 | TODO | UL-183, UL-191 |
| UL-193 | TODO | UL-183, UL-185 |
| UL-194 | TODO | UL-193 |
| UL-195 | TODO | UL-183, UL-185 |
| UL-196 | TODO | UL-195 |
| UL-197 | TODO | UL-207, UL-156 |
| UL-198 | TODO | UL-146, UL-148, UL-179, UL-185, UL-187 |
| UL-199 | TODO | UL-198, UL-165, UL-166 |
| UL-200 | TODO | UL-183, UL-195, UL-145 |
| UL-201 | TODO | UL-183, UL-192, UL-193 |
| UL-202 | TODO | UL-75, UL-74, UL-195 |
| UL-203 | TODO | UL-68, UL-69 |
| UL-204 | TODO | UL-78, UL-79, UL-82 |
| UL-205 | TODO | UL-76, UL-78, UL-80 |
| UL-206 | TODO | UL-85, UL-87, UL-89 |
| UL-207 | TODO | UL-140, UL-142, UL-156 |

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

Only after the lead's yes (D-11): run the same command against the production database inside the api container with `--as <lead>` to preview it there, then add `--apply`. It writes through the ticket service with notifications off (no bell, no Telegram), never removes a link and never edits a body, and a second run adds nothing.
