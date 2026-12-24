# Privacy annex — a copy-ready building block (EN + DE)

> **Template, not legal advice.** This is a ready-to-adapt annex for the privacy policy of *your*
> deployment. It describes what the thinqee engine provably does (each point carries a code anchor for
> maintainers). Fill the `‹placeholders›`, and **have a lawyer review it before a public launch.**

thinqee is built to avoid the obligations it can and prepare the ones it can't. It sets **no tracking
identifiers**, does **no cross-session or cross-site recognition**, and adds **no device storage beyond
three strictly-functional values** — so under German law **no cookie/consent banner is required**
(§ 25 TDDDG covers device access; the functional values are "strictly necessary"). The duties that
remain — Art. 13 transparency, storage limitation, processor agreements, and the EU AI Act Art. 50
disclosure — are what this annex covers.

The disclosure is your duty even if your service is free and you didn't write the software: whoever puts a
chatbot into service under their own name counts as its provider, say the
[guidelines of the European Commission][guidelines]. Section 6 describes what the engine does about it. It
cannot put a watermark into a text. The EU's voluntary [code of practice][code] asks for one from 200 tokens
on. Most answers are shorter, and only the provider of your model could add it.

[guidelines]: https://digital-strategy.ec.europa.eu/en/library/guidelines-transparency-obligations-providers-and-deployers-ai-systems
[code]: https://digital-strategy.ec.europa.eu/en/policies/code-practice-ai-generated-content

Deployment-specific facts to fill in: `‹controller name & contact›`, `‹inference provider›`,
`‹hosting provider›`, `‹retention in days›`, `‹supervisory authority›` and, if you use one,
`‹trace collector›`.

---

## English

### 1. Questions you ask
The **text of a question** is stored server-side when the knowledge base has no answer to it, when it is
declined, or when you mark the answer as not helpful. This serves to improve the knowledge base
(purpose). It is stored **without any personal identifier** — no IP address, no user agent, no
fingerprint, no account.
<!-- code anchor: api/app.py `queue.log` + `log_unhelpful`; api/queue.py `_COLS` has no IP/UA/fingerprint column; test_privacy.py freezes this -->
- **Legal basis:** legitimate interest (Art. 6(1)(f) GDPR) in maintaining and improving the service.
- **Retention:** stored questions are deleted automatically after `‹retention in days›` days (default:
  180 days while nobody has reviewed them, 90 days after the review).
  <!-- code anchor: cli/main.py `serve` prunes at the start and once a day; THINQEE_UNRESOLVED_DAYS, THINQEE_RESOLVED_DAYS -->
- **Answers** are kept for up to 30 days, so that the same question need not be answered twice. What is
  kept is the answer with its sources. The question is not part of it.
  <!-- code anchor: api/cache.py, the key is a SHA-256 hash; api/app.py `_result_to_payload` -->
- **Please do not enter personal data.** The question field is free text; treat it as public.

### 2. Feedback
If you mark an answer helpful, a counter goes up. If you mark it not helpful, the question joins the
stored ones from § 1, so that the answer can be improved. There is **no free-text field**, and the
feedback is **not tied to your identity**.
<!-- code anchor: POST /api/feedback; api/queue.py `praise_increment` + `log_unhelpful` -->

### 3. Storage on your device (§ 25 TDDDG)
The widget writes exactly **three functional values** to your browser, all strictly necessary and
carrying **no identifier** — so no consent is required:
- `qee-announced:‹page›` (session storage): remembers that the greeting was already shown this session,
  so it isn't repeated. Value: the constant `"1"`.
- `qee-launcher-pos` (local storage): remembers where you dragged the chat button, **only if you
  actively move it**. Value: a position `{side, top}` — no identifier.
- `qee-ai-noticed` (session storage): remembers that the legally required AI disclosure (see § 6) was
  already shown this session, so it isn't repeated on every page. Value: the constant `"1"`.
<!-- code anchor: qee-chat.js/qee-terminal.js — the only three keys; test_widget_browser_storage_inventory allowlists them -->

If you are the **operator signed into the owner console**, one additional cookie is set: a session
cookie, `HttpOnly`, used only to keep you signed in. It is not set for visitors.
<!-- code anchor: api/owner.py, the owner console's session cookie -->

### 4. IP addresses
Your IP address is used **transiently, in memory only**, to rate-limit requests and prevent abuse
(Art. 6(1)(f)). It is forgotten after a day at the latest and is **not written to any log or database** by
default.
<!-- code anchor: api/ratelimit.py in-memory buckets, dropped when full; serve access_log=False by default -->

### 5. Recipients / processors
- **Inference provider** — `‹inference provider›` receives the question to generate an answer, and for a
  follow-up question the last turns of the conversation as well. Conclude
  a data-processing agreement (DPA) with them. An **EU provider** (e.g. Mistral, EU region) keeps
  processing in the EU; a **US provider** is a third-country transfer that needs its own safeguard
  (e.g. SCCs) — state which applies. Running a **local/self-hosted model** means no third party
  receives the question at all.
- **Hosting provider** — `‹hosting provider›` (e.g. an EU host such as Hetzner) hosts the service; DPA
  in place.
- **Observability** — off by default. If enabled, traces with the text of every question go to
  `‹trace collector›`. On a server of your own there is no third party.
  <!-- code anchor: observability/tracing.py; agents/pipeline.py sets `thinqee.question` -->

### 6. AI transparency (EU AI Act Art. 50)
The chat answers are generated by an **AI system**, not a human. The widget discloses this **at first
contact**: a notice line is shown before the first interaction, in the widget's language, once per
browsing session. The disclosure is default-active in the engine and can only be reworded, never
silenced — an empty override falls back to the engine's neutral copy. Whoever asks whether a person or a
machine is answering is told the same. Answers written by the AI carry a mark that machines can read.
<!-- code anchor: voice.py `ai_notice` (never-silent fallback in ui_strings); qee-terminal.js / qee-chat.js `.ai-note`; sessionStorage `qee-ai-noticed`; lang.py `ai_patterns`; qee-core.js `marked` -->

### 7. Follow-up email (optional)
If you *actively enter an email address* to be notified when your question is answered, that address is
used for **one** message and then **deleted** — no marketing, no newsletter, no reuse.
<!-- code anchor: learning/mailer.py `mark_dispatched` deletes the address, keeps only a timestamp -->

### 8. Your rights
You have the rights of access, rectification, erasure, restriction, portability, and objection, and the
right to lodge a complaint with `‹supervisory authority›`. To exercise them, contact
`‹controller name & contact›`. — *This annex is a template, not legal advice; have it reviewed before a
public launch.*

---

## Deutsch

### 1. Deine Fragen
Der **Text einer Frage** wird serverseitig gespeichert, wenn die Wissensbasis keine Antwort darauf hat,
wenn die Frage abgelehnt wird oder wenn du die Antwort als nicht hilfreich markierst. Das dient dazu, die
Wissensbasis zu verbessern (Zweck). Die Speicherung erfolgt **ohne jede Kennung** — keine IP-Adresse, kein
User-Agent, kein Fingerprint, kein Konto.
<!-- code anchor: api/app.py `queue.log` + `log_unhelpful`; api/queue.py `_COLS` ohne IP-/UA-/Fingerprint-Spalte; von test_privacy.py eingefroren -->
- **Rechtsgrundlage:** berechtigtes Interesse (Art. 6 Abs. 1 lit. f DSGVO) am Betrieb und der
  Verbesserung des Dienstes.
- **Speicherfrist:** Gespeicherte Fragen werden nach `‹Speicherfrist in Tagen›` Tagen automatisch gelöscht
  (Standard: 180 Tage, solange sie niemand bearbeitet hat, 90 Tage nach der Bearbeitung).
  <!-- code anchor: cli/main.py `serve` löscht beim Start und einmal am Tag; THINQEE_UNRESOLVED_DAYS, THINQEE_RESOLVED_DAYS -->
- **Antworten** werden bis zu 30 Tage aufbewahrt, damit dieselbe Frage nicht zweimal beantwortet werden
  muss. Gespeichert wird die Antwort mit ihren Quellen. Die Frage gehört nicht dazu.
  <!-- code anchor: api/cache.py, der Schlüssel ist ein SHA-256-Hash; api/app.py `_result_to_payload` -->
- **Bitte gib keine personenbezogenen Daten ein.** Das Fragefeld ist Freitext — behandle es als
  öffentlich.

### 2. Feedback
Markierst du eine Antwort als hilfreich, zählt ein Zähler hoch. Markierst du sie als nicht hilfreich,
kommt die Frage zu den gespeicherten Fragen aus § 1, damit die Antwort verbessert werden kann. Es gibt
**kein Freitextfeld** und das Feedback ist **nicht mit deiner Identität verknüpft**.
<!-- code anchor: POST /api/feedback; api/queue.py `praise_increment` + `log_unhelpful` -->

### 3. Speicherung auf deinem Gerät (§ 25 TDDDG)
Das Widget schreibt genau **drei funktionale Werte** in deinen Browser, alle unbedingt erforderlich
und **ohne Kennung** — daher ist keine Einwilligung nötig:
- `qee-announced:‹Seite›` (Session-Speicher): merkt sich, dass die Begrüßung in dieser Sitzung schon
  gezeigt wurde, damit sie sich nicht wiederholt. Wert: die Konstante `"1"`.
- `qee-launcher-pos` (lokaler Speicher): merkt sich, wohin du den Chat-Knopf verschoben hast — **nur
  wenn du ihn aktiv verschiebst**. Wert: eine Position `{side, top}` — keine Kennung.
- `qee-ai-noticed` (Session-Speicher): merkt sich, dass der gesetzlich vorgeschriebene KI-Hinweis
  (siehe § 6) in dieser Sitzung schon gezeigt wurde, damit er sich nicht auf jeder Seite wiederholt.
  Wert: die Konstante `"1"`.
<!-- code anchor: qee-chat.js/qee-terminal.js — die einzigen drei Keys; test_widget_browser_storage_inventory als Allowlist -->

Bist du der **in der Owner-Konsole angemeldete Betreiber**, wird zusätzlich ein Session-Cookie gesetzt
(`HttpOnly`), nur um dich angemeldet zu halten. Für Besucher wird es nicht gesetzt.
<!-- code anchor: api/owner.py, Session-Cookie der Owner-Konsole -->

### 4. IP-Adressen
Deine IP-Adresse wird **flüchtig, nur im Arbeitsspeicher** verarbeitet, um Anfragen zu begrenzen und
Missbrauch zu verhindern (Art. 6 Abs. 1 lit. f). Sie ist spätestens nach einem Tag vergessen und wird
standardmäßig **in kein Log und keine Datenbank geschrieben**.
<!-- code anchor: api/ratelimit.py In-Memory-Buckets, voll = vergessen; serve access_log=False als Default -->

### 5. Empfänger / Auftragsverarbeiter
- **Inferenz-Anbieter** — `‹Inferenz-Anbieter›` erhält die Frage zur Antworterzeugung, bei einer
  Rückfrage auch den letzten Teil des Gesprächs. Schließe einen
  Auftragsverarbeitungsvertrag (AVV) ab. Ein **EU-Anbieter** (z. B. Mistral, EU-Region) hält die
  Verarbeitung in der EU; ein **US-Anbieter** ist ein Drittlandtransfer und braucht eine eigene
  Garantie (z. B. Standardvertragsklauseln) — gib an, was zutrifft. Ein **lokal/selbst betriebenes
  Modell** bedeutet, dass **kein Dritter** die Frage erhält.
- **Hosting-Anbieter** — `‹Hosting-Anbieter›` (z. B. ein EU-Hoster wie Hetzner) betreibt den Dienst;
  AVV vorhanden.
- **Observability** — standardmäßig aus. Falls aktiviert, gehen Aufzeichnungen mit dem Text jeder Frage
  an `‹Kollektor›`. Auf einem eigenen Server ist kein Dritter beteiligt.
  <!-- code anchor: observability/tracing.py; agents/pipeline.py setzt `thinqee.question` -->

### 6. KI-Transparenz (EU AI Act Art. 50)
Die Antworten im Chat erzeugt ein **KI-System**, kein Mensch. Das Widget legt das **beim Erstkontakt**
offen: Vor der ersten Interaktion erscheint eine Hinweiszeile in der Sprache des Widgets, einmal pro
Sitzung. Der Hinweis ist im Engine-Standard aktiv und kann nur umformuliert, nie stummgeschaltet
werden — eine leere Überschreibung fällt auf die neutrale Engine-Fassung zurück. Auf die Frage, ob hier ein
Mensch oder eine Maschine antwortet, kommt derselbe Hinweis. Antworten der KI sind außerdem für Maschinen
lesbar gekennzeichnet.
<!-- code anchor: voice.py `ai_notice` (Nie-stumm-Fallback in ui_strings); qee-terminal.js / qee-chat.js `.ai-note`; sessionStorage `qee-ai-noticed`; lang.py `ai_patterns`; qee-core.js `marked` -->

### 7. Follow-up-E-Mail (optional)
Trägst du *aktiv eine E-Mail-Adresse ein*, um bei Beantwortung benachrichtigt zu werden, wird diese
Adresse für **eine** Nachricht genutzt und danach **gelöscht** — kein Marketing, kein Newsletter, keine
Weiterverwendung.
<!-- code anchor: learning/mailer.py `mark_dispatched` löscht die Adresse, behält nur einen Zeitstempel -->

### 8. Deine Rechte
Dir stehen die Rechte auf Auskunft, Berichtigung, Löschung, Einschränkung, Datenübertragbarkeit und
Widerspruch zu sowie das Beschwerderecht bei `‹Aufsichtsbehörde›`. Zur Ausübung wende dich an
`‹Verantwortlicher & Kontakt›`. — *Dieser Baustein ist eine Vorlage, keine Rechtsberatung; lass ihn vor
einem öffentlichen Launch anwaltlich prüfen.*
