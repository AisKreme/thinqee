# SPDX-License-Identifier: Apache-2.0
"""Consent follow-up mail (HITL gate 3): one plain-text mail, then the address is deleted.

A resolved queue item that carries an opt-in email gets exactly one follow-up — the owner
confirms each send (no auto-send). ``mark_dispatched`` then removes the address for good (§11).
"""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from typing import Callable, Protocol


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None: ...


class ConsoleMailer:
    """Records messages instead of sending — for dry runs and tests. Never touches the network."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send(self, to: str, subject: str, body: str) -> None:
        self.sent.append((to, subject, body))


class SMTPMailer:
    def __init__(self) -> None:
        self.host = os.environ["SMTP_HOST"]
        self.port = int(os.environ.get("SMTP_PORT", "587"))
        self.user = os.environ.get("SMTP_USER")
        self.password = os.environ.get("SMTP_PASSWORD")
        self.sender = os.environ.get("SMTP_FROM", self.user or "thinqee@localhost")

    def send(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        with smtplib.SMTP(self.host, self.port) as s:
            s.starttls()
            if self.user:
                s.login(self.user, self.password or "")
            s.send_message(msg)


def get_mailer() -> Mailer:
    """SMTP when configured, else a console mailer (safe default — no accidental sends)."""
    return SMTPMailer() if os.environ.get("SMTP_HOST") else ConsoleMailer()


def followup_message(
    question: str, answer_gist: str, terminal_url: str, lang: str, kb=None
) -> tuple[str, str]:
    """Subject + body for the consent follow-up, in the question's language. The copy is a voice line
    (``followup_subject``/``followup_body``): the persona owns it in ``voice.yaml``, the engine keeps a
    neutral default (thinqee/voice.py) — no language is hard-coded here (ADR-013)."""
    from thinqee import voice

    subject = voice.line("followup_subject", kb, lang=lang)
    body = voice.line("followup_body", kb, lang=lang).format(
        question=question, answer_gist=answer_gist, terminal_url=terminal_url
    )
    return subject, body


def dispatch_followups(
    queue,
    mailer: Mailer,
    *,
    terminal_url: str,
    answer_gist_for: Callable[[dict], str],
    confirm: Callable[[dict], bool] = lambda _item: True,
    lang: str | None = None,
    kb=None,
) -> int:
    """Send at most one mail per consenting resolved item, then delete the address. Returns sent count.
    ``kb`` lets the follow-up copy come from the persona's ``voice.yaml`` (else the neutral default);
    ``lang`` forces one language for the whole batch — left ``None``, each mail mirrors its own
    question's language via the registry (so a German asker gets German, a French asker French)."""
    from thinqee import voice

    sent = 0
    for item in queue.awaiting_dispatch():
        if not confirm(item):
            continue
        item_lang = lang or voice.detect_language(item["question_text"], kb)
        subject, body = followup_message(
            item["question_text"], answer_gist_for(item), terminal_url, item_lang, kb
        )
        mailer.send(item["contact_email"], subject, body)
        queue.mark_dispatched(item["id"])  # deletes the address; keeps only a timestamp
        sent += 1
    return sent
