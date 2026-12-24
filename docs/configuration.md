# Every setting

All settings are environment variables. `thinqee` also reads them from a `.env` file in the folder you run
it in, and a variable that is already set wins over the file. The one thing you have to provide is access to
a model: `AI_API_KEY` for a hosted one or `AI_BASE_URL` for your own server. After a change, restart the
server. `thinqee doctor` tells you which settings cannot work.

## Persona

| Setting | Default | What it does |
|---|---|---|
| `PERSONA_NAME` | `unnamed` | The name visitors read. |
| `THINQEE_KB_PATH` | `knowledge` | The folder with your notes. |
| `THINQEE_FACES` | your `faces.json` | Another file with the face. |
| `THINQEE_DATA_DIR` | `data` | Where stored questions and cached answers live. Put it on a volume. |

## Model

| Setting | Default | What it does |
|---|---|---|
| `AI_MODEL` | `mistral:mistral-small-latest` | The model, as `provider:model`. With `AI_BASE_URL` it is the plain name your server knows. |
| `AI_API_KEY` | none | The key for it. The provider's own variable, such as `MISTRAL_API_KEY`, works too. |
| `AI_BASE_URL` | none | The address of any OpenAI-compatible server, local or hosted. |
| `AI_REASONING_EFFORT` | the provider's | `none`, `low`, `medium` or `high`, as far as the model knows them. |
| `AI_TEMPERATURE` | the provider's | A low value keeps an answer close to the notes. |
| `AI_MAX_OUTPUT_TOKENS` | the provider's | Caps the length and with it the price of one answer. |
| `AI_OUTPUT_MODE` | `tool` | `json_schema` for a server that cannot be forced to call a tool, or whose tool calls arrive garbled. Only with `AI_BASE_URL`. |
| `AI_MODEL_FAST` | `AI_MODEL` | Sorts a question before it is answered. |
| `AI_MODEL_JUDGE` | `AI_MODEL` | Grades the answers in `thinqee eval`. |
| `AI_MODEL_INTERVIEWER` | `AI_MODEL` | Asks you about a gap and drafts the note. |
| `AI_MODEL_LIBRARIAN` | `AI_MODEL` | Drafts notes from a document or a website. |
| `AI_MODEL_DIGEST` | `AI_MODEL` | Groups open questions in `thinqee queue digest`. |

## Your website

| Setting | Default | What it does |
|---|---|---|
| `THINQEE_ALLOWED_ORIGINS` | none | The addresses of the websites that show the widget, separated by commas. |
| `THINQEE_BASE_URL` | none | The address of your website. It turns the `page_path` of a note into a link. |
| `THINQEE_CONTACT_EMAIL` | none | The address behind "ask the real human". Every visitor can see it. |
| `THINQEE_PRIVACY_NOTE` | "Questions may be logged anonymously." | A short privacy notice below the widget, the same for every language. For one per language, reword `privacy` [in `voice.yaml`](#the-words-around-an-answer). |
| `THINQEE_CHIPS_EN`, `THINQEE_CHIPS_DE` … | `knowledge/chips.yaml` | Suggested questions for one language, separated by commas. |
| `THINQEE_SITE_CHIPS` | `knowledge/chips.yaml` | A JSON file with suggested questions for single pages. |

## Limits

| Setting | Default | What it does |
|---|---|---|
| `THINQEE_RATE_PER_MIN` | `10` | Questions one visitor may ask per minute … |
| `THINQEE_RATE_BURST` | `5` | … plus this many at once. |
| `THINQEE_RATE_PER_DAY` | `100` | Questions of one visitor per day that may reach the model. `0` switches this limit off. |
| `THINQEE_DAILY_BUDGET` | `500` | Questions of all visitors per day that may reach the model. After that there are cached answers only. |
| `THINQEE_ANSWER_TIMEOUT` | `25` | Seconds until a visitor hears that it did not work. |
| `THINQEE_TRUST_PROXY` | `0` | How many proxies are in front of the server. Without it, all visitors behind a proxy count as one. |

## Privacy

| Setting | Default | What it does |
|---|---|---|
| `THINQEE_UNRESOLVED_DAYS` | `180` | A stored question you have not reviewed is deleted after this many days. |
| `THINQEE_RESOLVED_DAYS` | `90` | The same for one you have reviewed. |
| `THINQEE_ACCESS_LOG` | `0` | `1` logs every request with the visitor's IP address. |
| `PHOENIX_COLLECTOR_ENDPOINT` | none | Where traces go. They contain the text of every question. |
| `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | none | The same with the standard variables of OpenTelemetry. |

## Owner

| Setting | Default | What it does |
|---|---|---|
| `THINQEE_OWNER_TOKEN` | none | Your key to the console, at least 32 characters. Without it there is no console. |
| `THINQEE_SERVER_URL` | none | The deployed server that `thinqee mcp --owner` works with. |
| `THINQEE_MCP` | `0` | `1` offers the persona to other people's agents at `/mcp`. |
| `SMTP_HOST` | none | The mail server for follow-ups and the digest. Without it no mail is sent. |
| `SMTP_PORT` | `587` | Its port. |
| `SMTP_USER`, `SMTP_PASSWORD` | none | The account there. |
| `SMTP_FROM` | `SMTP_USER` | The sender. |
| `THINQEE_TERMINAL_URL` | none | The page with your widget. The follow-up mail links to it. |

## Fixed lines

These are better kept in `knowledge/voice.yaml`, where each line can have several languages. A variable wins
over that file and holds for all languages.

| Setting | The line for |
|---|---|
| `THINQEE_DECLINE_LINE` | a question that is declined |
| `THINQEE_DECLINE_THIRD_PARTY` | a question about other people |
| `THINQEE_DECLINE_PRIVATE` | a question about private life |
| `THINQEE_NO_COVERAGE_MSG` | a question your notes don't cover |
| `THINQEE_RATE_LIMIT_MSG` | too many questions at once |
| `THINQEE_BUDGET_MSG` | a used-up day |
| `THINQEE_UNAVAILABLE_MSG` | a model that cannot be reached |
| `THINQEE_AI_NOTICE` | the notice that this is an AI, also the answer to "are you a real person?" |
| `THINQEE_FOLLOWUP_SUBJECT`, `THINQEE_FOLLOWUP_BODY` | the follow-up mail |

## The words around an answer

Buttons, labels and notices of the widget. To reword one, put it under `ui` in `knowledge/voice.yaml`:

```yaml
ui:
  de:
    noted: "Danke, das schaue ich mir an."
```

| Key | English | German |
|---|---|---|
| `thinking` | thinking | denke nach |
| `err` | Connection hiccup — try again. | Verbindungsproblem — nochmal versuchen. |
| `ask` | ask the real human → | frag den echten Menschen → |
| `send` | send | senden |
| `srcs` | sources | Quellen |
| `ph` | ask a question… | Frage stellen… |
| `helpful` | helpful | hilfreich |
| `unhelpful` | not helpful | nicht hilfreich |
| `thanks` | Thanks! | Danke! |
| `noted` | Noted — this goes to the owner. | Notiert und weitergegeben. |
| `fb_prompt` | Was this helpful? | War das hilfreich? |
| `cached` | cache ✓ | Cache ✓ |
| `tagline` | answers only from verified notes | antwortet nur aus geprüften Notizen |
| `understood` | understood as | verstanden als |
| `ai_notice` | You're talking to an AI — answers come only from signed notes. | Du sprichst mit einer KI — Antworten kommen nur aus signierten Notizen. |
| `privacy` | Questions may be logged anonymously. | Fragen können anonym gespeichert werden. |
| `open` | open chat | Chat öffnen |
| `close` | close chat | Chat schließen |
| `suggested` | suggested questions | Vorschläge |
| `question` | Your question | Deine Frage |
| `answer` | answer | Antwort |
| `decline` | declined | abgelehnt |
| `no_coverage` | no note | keine Notiz |
| `rate_limited` | too fast | zu schnell |
| `budget` | done for today | Tagesgrenze |
| `unavailable` | unavailable | nicht erreichbar |
| `error` | error | Fehler |
| `position` | Position | Position |
| `counter` | Strongest counterargument | Stärkstes Gegenargument |
| `would_change` | What would change it | Was daran etwas ändern würde |

`open`, `close`, `suggested`, `question` and `send` are read out by a screen reader and appear nowhere else.
The last three label the parts of a perspective.

## Another language

An answer comes in the language of the question, whichever that is. What the engine says itself and the
widget around it speak English and German. Three files in `knowledge/` add another language. The first tells
the engine how to recognise it, by words that are common there and rare elsewhere:

```yaml
# knowledge/languages.yaml
fr:
  markers:
    - '\b(bonjour|quel|quelle|pourquoi|comment|est|sont|vous|votre|les|dans)\b'
```

The second holds your lines and the words above. What is missing stays English:

```yaml
# knowledge/voice.yaml
no_coverage_line:
  en: "That isn't in my notes."
  fr: "Ce n'est pas dans mes notes."
ui:
  fr:
    ph: "posez une question…"
    send: "envoyer"
```

And the third has the suggested questions:

```yaml
# knowledge/chips.yaml
fr:
  - "Comment travaillez-vous ?"
```

## For development

| Setting | Default | What it does |
|---|---|---|
| `THINQEE_WARM` | `1` | `0` skips answering the suggested questions at the start. |
| `THINQEE_DEV` | `0` | `1` shows the API description at `/api/docs`. |
| `PROMPT_VERSION` | set by the engine | Part of the cache key. Another value makes the server answer everything anew. |
