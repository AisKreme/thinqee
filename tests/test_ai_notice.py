"""Release slice — the EU AI Act Art. 50 first-contact disclosure, frozen.

Every EU deployment must disclose "this is an AI" in the interaction itself, at first contact
(Art. 50, applies from 2026-08-02). The engine ships that as a neutral, default-active feature:
an `ai_notice` UI string (EN + DE built-ins, persona-overridable, **never silent**) rendered by both
skins before the first interaction, once per browsing session. These guards turn red if a change
removes the notice, lets it go silent, or moves it behind the first interaction.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.models.test import TestModel

from thinqee import voice
from thinqee.agents.gatekeeper import deterministic_screen
from thinqee.agents.pipeline import ask
from thinqee.agents.schemas import Verdict
from thinqee.face.widget import CHAT_JS, CORE_JS, TERMINAL_JS
from thinqee.kb.loader import load_kb

TERMINAL = TERMINAL_JS.read_text(encoding="utf-8")
CHAT = CHAT_JS.read_text(encoding="utf-8")


def test_ai_notice_is_a_builtin_ui_key_in_both_languages() -> None:
    """The disclosure is engine chrome: a whitelisted UI key with non-empty EN + DE built-ins, served
    via /api/config like every other widget string."""
    assert "ai_notice" in voice.UI_KEYS
    assert voice.UI_STRINGS["en"]["ai_notice"]
    assert voice.UI_STRINGS["de"]["ai_notice"]
    # the copy must actually disclose an AI — not just exist
    assert "AI" in voice.UI_STRINGS["en"]["ai_notice"]
    assert "KI" in voice.UI_STRINGS["de"]["ai_notice"]


def test_ai_notice_is_never_silent(monkeypatch) -> None:
    """Default-active, never mute: an unknown language falls back to the English default, and an
    empty persona override cannot blank the line. THINQEE_AI_NOTICE rewords it for a deployment."""
    monkeypatch.delenv("THINQEE_AI_NOTICE", raising=False)
    # a language with no built-in chrome still discloses (English fallback)
    assert voice.ui_strings(None, "fr")["ai_notice"] == voice.UI_STRINGS["en"]["ai_notice"]

    class _FakeKB:  # minimal duck-typed KB: an empty override must not silence the notice
        voice = {"ui": {"en": {"ai_notice": ""}}}

    assert voice.ui_strings(_FakeKB(), "en")["ai_notice"] == voice.UI_STRINGS["en"]["ai_notice"]  # type: ignore[arg-type]
    monkeypatch.setenv("THINQEE_AI_NOTICE", "Reworded disclosure")
    assert voice.ui_strings(None, "de")["ai_notice"] == "Reworded disclosure"


def test_both_skins_render_the_notice_before_first_interaction() -> None:
    """First contact means before the visitor asks anything: each skin has the `.ai-note` element in
    its static markup (present before any submit), fills it from `this._t.ai_notice`, carries the
    English offline fallback, and repeats at most once per session via the `qee-ai-noticed` flag."""
    for name, skin in (("terminal", TERMINAL), ("chat", CHAT)):
        assert 'class="ai-note"' in skin, f"{name}: notice element missing from the static markup"
        assert "this._t.ai_notice" in skin, f"{name}: notice must render the localized string"
        assert 'ai_notice: "' in skin, f"{name}: English offline fallback missing"
        assert 'getItem("qee-ai-noticed")' in skin, f"{name}: once-per-session read missing"
        assert 'setItem("qee-ai-noticed", "1")' in skin, f"{name}: seen-flag write missing"
    # the chat only counts the notice as shown when the panel actually opens (first real contact)
    assert "_aiNoticePending" in CHAT


def test_an_answer_tells_machines_that_a_model_wrote_it() -> None:
    """Art. 50(2). The core marks what the model wrote, and only that: a person wrote the other lines."""
    core = CORE_JS.read_text(encoding="utf-8")
    assert 'itemprop="digitalSourceType"' in core
    assert "https://schema.org/TrainedAlgorithmicMediaDigitalSource" in core
    assert 'd.verdict !== "answer"' in core
    for name, skin in (("terminal", TERMINAL), ("chat", CHAT)):
        assert "${marked(d, this._body(d.answer))}" in skin, name


def test_api_config_serves_the_notice_per_language(monkeypatch, tmp_path) -> None:
    """/api/config `strings` carries the disclosure for every served language, so the widget shows it
    in the widget's language with no engine change for a persona's extra language."""
    from pathlib import Path

    from fastapi.testclient import TestClient

    from thinqee.api.app import create_app
    from thinqee.config import get_settings
    from thinqee.kb.loader import load_kb

    monkeypatch.setenv("THINQEE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("PERSONA_NAME", "qee")
    fixture = Path(__file__).resolve().parents[1] / "examples" / "qee"
    kb = load_kb(fixture, persona_name="qee")
    # a stub pipeline: /api/config never calls it, and no model backend is needed for this test
    client = TestClient(create_app(get_settings(fixture), kb=kb, ask_fn=lambda *_a, **_k: None))
    strings = client.get("/api/config").json()["strings"]
    for lang in ("en", "de"):
        assert strings[lang]["ai_notice"], f"{lang}: /api/config must serve the disclosure"


# --- asked outright: nobody is told that a person answers ----------------------------------------------

ASKED = {
    "en": ("Are you an AI?", "are you a bot", "Hey, are you a robot?!", "Are you real?", "Are you really human?",
           "Are you a real person or a chatbot?", "Are you ChatGPT?", "Are you a language model?",
           "Am I talking to a human right now?", "Am I actually chatting with an AI?", "Is this a bot?",
           "Is this AI-generated?", "Is there a real person behind this?", "Is a human reading this?"),
    "de": ("Bist du eine KI?", "bist du ein bot", "Bist du echt?", "Bist du ein echter Mensch?",
           "Bist du Mensch oder Maschine?", "Sind Sie ein Mensch?", "Sind Sie eine künstliche Intelligenz?",
           "Spreche ich hier mit einem Menschen?", "Rede ich gerade mit einer KI?", "Ist das ein Bot?",
           "Ist da ein Mensch am anderen Ende?", "Antwortet mir hier ein Mensch oder eine KI?",
           "Schreibt hier ein echter Mensch?"),
}

NEIGHBOURS = (
    "Are you an AI engineer?", "Are you a person who likes to work remotely?", "Are you really available in May?",
    "Are you a machine learning engineer?", "Are you the person behind this project?", "Are you using AI?",
    "Is an AI writing your code?", "Is this an AI project?", "Is there a person I can call?", "What is AI?",
    "What is a language model?", "Which AI model do you run on?", "How do you review AI-generated code?",
    "Bist du KI-Experte?", "Bist du ein Mensch, der gern im Team arbeitet?", "Bist du gerade echt beschäftigt?",
    "Sind Sie die richtige Person für dieses Projekt?", "Schreibt eine KI deinen Code?", "Was ist KI?",
    "Ist das ein KI-Projekt?", "Welche KI nutzt du?", "Kann ich mit einem Menschen sprechen?",
)


def _asked(_messages: list[ModelMessage], _info: AgentInfo) -> ModelResponse:
    raise AssertionError("a model was asked")


NO_MODEL = FunctionModel(_asked)


@pytest.fixture(scope="module")
def kb():
    return load_kb(Path(__file__).resolve().parents[1] / "examples" / "anna", persona_name="Anna")


@pytest.mark.parametrize(("lang", "question"), [(code, q) for code, asked in ASKED.items() for q in asked])
def test_asked_whether_a_machine_answers_the_engine_says_so(kb, lang, question) -> None:
    """Without a model, and not in the persona's words: Anna's line for a declined question is "Nice try"."""
    result = ask(question, kb, NO_MODEL)
    assert result.answer == voice.UI_STRINGS[lang]["ai_notice"]
    assert (result.verdict, result.language, result.sources) == (Verdict.DECLINE, lang, [])


@pytest.mark.parametrize("question", NEIGHBOURS)
def test_a_question_about_ai_or_people_is_an_ordinary_one(question) -> None:
    assert deterministic_screen(question) is None


@pytest.mark.parametrize("question", ["Es-tu un humain ?", "Would a pulse check on you come back positive?"])
def test_what_the_patterns_miss_the_model_recognises(kb, question) -> None:
    gate = TestModel(custom_output_args={"lane": "craft", "verdict": "decline", "decline_reason": "ai"})
    assert ask(question, kb, gate).answer == voice.UI_STRINGS["en"]["ai_notice"]


def test_a_reworded_notice_is_also_the_answer(kb, monkeypatch) -> None:
    monkeypatch.setenv("THINQEE_AI_NOTICE", "This is Anna's AI.")
    assert ask("Are you a real person?", kb, NO_MODEL).answer == "This is Anna's AI."
