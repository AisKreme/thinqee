# SPDX-License-Identifier: Apache-2.0
"""Consent follow-up mail (HITL gate 3): one plain-text mail, then the address is deleted.

A resolved queue item that carries an opt-in email gets exactly one follow-up — the owner
confirms each send (no auto-send). ``mark_dispatched`` then removes the address for good (§11).
"""

from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Callable, Protocol

from thinqee.config import ConfigError, env_number

_TIMEOUT = 30  # seconds; a server that never answers must not hang the command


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
        self.port = env_number("SMTP_PORT", "587")
        self.user = os.environ.get("SMTP_USER")
        self.password = os.environ.get("SMTP_PASSWORD")
        self.sender = os.environ.get("SMTP_FROM", self.user or "thinqee@localhost")

    def send(self, to: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, to, subject
        msg.set_content(body)
        # Without a context the certificate goes unchecked, and whoever sits in between reads the password.
        verified = ssl.create_default_context()
        try:
            # Port 465 speaks TLS from the first byte. Every other port is upgraded before the login.
            if self.port == 465:
                server = smtplib.SMTP_SSL(self.host, self.port, timeout=_TIMEOUT, context=verified)
            else:
                server = smtplib.SMTP(self.host, self.port, timeout=_TIMEOUT)
            with server as s:
                if self.port != 465:
                    s.starttls(context=verified)
                if self.user:
                    s.login(self.user, self.password or "")
                s.send_message(msg, to_addrs=[to])  # to nobody else, whatever the header may be read as
        except OSError as exc:  # also what every SMTP and TLS error is
            raise ConfigError(f"The mail to {to} was not sent, {self.host}:{self.port} said: {exc}") from exc


def get_mailer() -> Mailer:
    """The owner's mail server. Without one this stops, or a command would report mail nobody got."""
    if not os.environ.get("SMTP_HOST"):
        raise ConfigError("No mail was sent: name your mail server with SMTP_HOST, SMTP_USER and SMTP_PASSWORD.")
    return SMTPMailer()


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
    answer_gist_for: Callable[[dict], str | None],
    confirm: Callable[[dict, str, str], bool] = lambda _item, _subject, _body: True,
    lang: str | None = None,
    kb=None,
) -> int:
    """Send at most one mail per consenting resolved item, then delete the address. Returns sent count.
    An item whose ``answer_gist_for`` is ``None`` has no answer yet and keeps its address for later.
    ``confirm`` gets the item and the finished mail. ``kb`` lets the follow-up copy come from the persona's ``voice.yaml`` (else the neutral default);
    ``lang`` forces one language for the whole batch — left ``None``, each mail mirrors its own
    question's language via the registry (so a German asker gets German, a French asker French)."""
    from thinqee import voice

    sent = 0
    for item in queue.awaiting_dispatch():
        gist = answer_gist_for(item)
        if gist is None:
            continue
        item_lang = lang or voice.detect_language(item["question_text"], kb)
        subject, body = followup_message(item["question_text"], gist, terminal_url, item_lang, kb)
        if not confirm(item, subject, body):
            continue
        mailer.send(item["contact_email"], subject, body)
        queue.mark_dispatched(item["id"])  # deletes the address; keeps only a timestamp
        sent += 1
    return sent
