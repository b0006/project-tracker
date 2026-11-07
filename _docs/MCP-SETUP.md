# Подключение трекера к AI-ассистенту (MCP)

Трекер умеет работать по **MCP** (Model Context Protocol). Ваш AI-ассистент в редакторе может читать задачи, создавать новые, менять статусы и писать комментарии. Все изменения делаются **от вашего имени**, видны в истории задачи и рассылают уведомления, так же как правки через сайт.

> Трекер: **https://ulbi.soadap.com**. Логин и временный пароль выдаёт тимлид; при первом входе трекер сразу попросит задать свой пароль (без этого ни UI, ни API, ни MCP работать не будут).

## 1. Получите личный токен

1. Откройте трекер → **Settings → API tokens**.
2. Создайте токен, например с именем `mcp-vscode`. Скопируйте его сразу: он начинается с `skut_` и показывается **один раз**.
3. Токен = ваш пароль. **Не пересылайте его и не вставляйте в общие чаты.** Если он утёк, нажмите Revoke и создайте новый.

## 2. Выберите клиент

Claude (claude.ai, Claude Code), ChatGPT, Cursor и Copilot **недоступны из России**, а за вход через VPN Anthropic блокирует аккаунты. Поэтому ниже описаны клиенты с открытым кодом. Они работают с любой моделью: DeepSeek, Qwen, GLM, Mistral или локальной через Ollama / LM Studio.

Адрес MCP-сервера: `https://ulbi.soadap.com/mcp/`. Если в клиенте есть поле только для URL, а для заголовков нет, используйте `https://ulbi.soadap.com/mcp/t/skut_ВАШ_ТОКЕН/`.

### Cline (VS Code)
Панель Cline → иконка **MCP Servers** → **Configure** → **Configure MCP Servers**, затем добавьте:
```json
{
  "mcpServers": {
    "tracker": {
      "type": "streamableHttp",
      "url": "https://ulbi.soadap.com/mcp/",
      "headers": { "Authorization": "Bearer skut_ВАШ_ТОКЕН" },
      "disabled": false,
      "autoApprove": ["whoami", "my_work", "board", "list_tickets", "get_ticket", "search", "ticket_history"]
    }
  }
}
```
`"type": "streamableHttp"` обязателен: без него Cline пытается подключиться по устаревшему протоколу SSE.

### Roo Code / Kilo Code (VS Code)
Файл `mcp_settings.json` (MCP → Edit Global MCP):
```json
{
  "mcpServers": {
    "tracker": {
      "type": "streamable-http",
      "url": "https://ulbi.soadap.com/mcp/",
      "headers": { "Authorization": "Bearer skut_ВАШ_ТОКЕН" },
      "alwaysAllow": ["whoami", "my_work", "board", "list_tickets", "get_ticket", "search", "ticket_history"]
    }
  }
}
```

### OpenCode (терминал)
Добавьте в `opencode.json` в корне проекта или в `~/.config/opencode/opencode.json`. Токен лучше хранить в переменной окружения `TRACKER_TOKEN`.
```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "tracker": {
      "type": "remote",
      "url": "https://ulbi.soadap.com/mcp/",
      "oauth": false,
      "headers": { "Authorization": "Bearer {env:TRACKER_TOKEN}" }
    }
  }
}
```
`"oauth": false` обязателен: наш сервер авторизует по токену, а не по OAuth.

### Zed
Settings → AI → MCP Servers → **Add Remote Server**, или прямо в `settings.json`:
```json
{
  "context_servers": {
    "tracker": {
      "url": "https://ulbi.soadap.com/mcp/",
      "headers": { "Authorization": "Bearer skut_ВАШ_ТОКЕН" }
    }
  }
}
```

### Claude Code (только для тех, у кого есть легальный доступ)
```bash
claude mcp add --transport http tracker https://ulbi.soadap.com/mcp/ --header "Authorization: Bearer skut_ВАШ_ТОКЕН"
```

### SourceCraft Code Assistant / GigaCode
Поддерживают ли они удалённые MCP-серверы, мы пока не проверили. Если проверите, допишите сюда.

## 3. Проверка

Спросите ассистента: «**Кто я в трекере и что у меня в работе?**» Он должен вызвать `whoami` и `my_work` и ответить вашим именем и списком ваших задач.

## Что умеет ассистент

Всего 12 инструментов: 10 для задач и 2 для управления командой (только для лида).

| Инструмент | Что делает |
|---|---|
| `whoami` | Кто вы, список участников, допустимые статусы, области, типы и приоритеты |
| `my_work` | Ваши открытые задачи, сгруппированные по статусу |
| `board` | Доска: TODO / IN_PROGRESS / IN_REVIEW / BLOCKED. Можно отфильтровать по области или человеку |
| `list_tickets` | Список задач с фильтрами: статус, `view` (active / backlog / archive), область, тип, исполнитель, метка |
| `get_ticket` | Задача целиком, с комментариями |
| `search` | Полнотекстовый поиск по задачам и комментариям |
| `create_ticket` | Создать задачу. Исполнители указываются логинами, `me` — это вы |
| `update_ticket` | Изменить статус, исполнителей, метки, текст и т.д. |
| `add_comment` | Добавить комментарий |
| `ticket_history` | Кто и что менял в задаче |
| `set_user_role` | **Только лид.** Сделать участника лидом (`lead`) или обычным участником (`member`). Последнего активного лида понизить нельзя |
| `set_user_active` | **Только лид.** Отключить (`active=false`) или снова включить (`active=true`) участника. Его задачи и история остаются. Себя и последнего активного лида отключить нельзя |

**Удалять через MCP нельзя.** Чтобы закрыть задачу, поставьте статус `DONE` или `WONTFIX`.

**Создать аккаунт и сбросить пароль можно только в веб-интерфейсе**, на странице «Пользователи». Через MCP этого нет специально: временный пароль не должен проходить через AI-провайдера.

Если инструмент для лида вызывает обычный участник, ассистент получит ошибку с `(code: forbidden)`.

## Примеры запросов

- «Создай задачу во FRONTEND: форма логина, назначь на меня, метка auth»
- «Переведи задачу 42 в IN_REVIEW и напиши комментарий со ссылкой на PR»
- «Что сейчас на доске у бэкенда?»
- «Найди задачи про пагинацию»

## Правила

- **Автоподтверждение** (autoApprove / alwaysAllow) включайте только для инструментов, которые читают данные. Изменения подтверждайте вручную.
- Бесплатные модели иногда пишут ерунду. Проверяйте, что ассистент создаёт и меняет: всё видно в истории задачи.
