"""wyrd-vm8t Loop 3: pure helpers of the LLM pronunciation miner."""

from __future__ import annotations

import importlib
import json
import sqlite3

import pytest
from click.testing import CliRunner

from wyrd.generators.kenning.cli.lexicon.mine_pronunciation_llm import (
    _load_done,
    lexicon_mine_pronunciation_llm,
)
from wyrd.generators.kenning.extractors.llm import DEFAULT_OLLAMA_URL, OllamaClient
from wyrd.generators.kenning.lexicon.pronunciation_mining import (
    LLM_LANGUAGES,
    METHOD,
    build_messages,
    parse_response,
    record,
    select_targets,
)


def test_parse_response():
    def parse(content):
        return parse_response(content, "irish")

    assert parse('{"ipa":"/knɔk/","confidence":"high"}') == ("/knɔk/", "high")
    assert parse('{"ipa":"/x/"}') == ("/x/", "low")  # missing → low
    assert parse('{"ipa":"/x/","confidence":"wild"}') == ("/x/", "low")  # bad → low
    assert parse('{"ipa":"knɔk","confidence":"high"}') == ("/knɔk/", "high")  # slashes added
    assert parse('{"ipa":"unknown"}') is None  # no slash, and could be prose
    assert parse('{"ipa":"king"}') is None  # rewriting g as ɡ must not make it IPA
    assert parse('{"ipa":"/iç/"}') == ("/iç/", "low")
    assert parse('{"confidence":"high"}') is None  # no ipa
    assert parse("[]") is None
    assert parse("not json") is None
    assert parse("""{"ipa":"/'bar:g/","confidence":"high"}""") == ("/ˈbarːɡ/", "high")


@pytest.mark.parametrize(
    "ipa",
    [
        "/ˈbas.si.us breath/",  # stray word
        "/b lac /",
        "/baˈrɔːtɔлеj/",  # Cyrillic
        "/troP/",
        "/pλym/",
        "kɔ̃stabl/",  # one slash
        "/ˈtʃasˈtɛl/",  # two primary stresses
        "//",
        "/bóː/",  # spelling accent
        "/stjǫrn/",
    ],
)
def test_parse_response_rejects_garbled_ipa(ipa):
    assert parse_response(json.dumps({"ipa": ipa, "confidence": "high"}), "irish") is None


@pytest.mark.parametrize(
    ("language", "modern", "period"),
    [
        ("old-french", "/ʃɛf/", "/tʃɛf/"),
        ("old-french", "/ɡʁɑ̃ʒ/", "/ˈɡrandʒə/"),
        ("old-french", "/pwa/", "/pɔi/"),
        ("norman-french", "/mɔ̃/", "/mɔ̃nt/"),
        ("norman-french", "/ʒarˈdin/", "/dʒarˈdin/"),
        ("middle-english", "/θoʊl/", "/ˈθɔːlə/"),
        ("middle-english", "/ˈsʌni/", "/ˈsuni/"),
        ("middle-english", "/neɪm/", "/ˈnaːmə/"),
        ("old-irish", "/ʁiː/", "/riː/"),
        ("middle-irish", "/ʁiː/", "/riː/"),
        ("latin", "/ʁiː/", "/riː/"),
        ("old-english", "/stoʊn/", "/stɑːn/"),
        ("old-norse", "/ʁiː/", "/riː/"),
    ],
)
def test_parse_response_rejects_modern_sounds_in_historical_languages(language, modern, period):
    assert parse_response(json.dumps({"ipa": modern}), language) is None
    assert parse_response(json.dumps({"ipa": period}), language) is not None


def test_parse_response_keeps_those_sounds_for_modern_languages():
    assert parse_response('{"ipa":"/baʁn/"}', "breton") == ("/baʁn/", "low")
    assert parse_response('{"ipa":"/kwart/"}', "old-french") == ("/kwart/", "low")


def test_parse_response_accepts_affricates_written_with_a_tie_bar():
    assert parse_response('{"ipa":"/ˈblant͡ʃə/"}', "old-french") == ("/ˈblantʃə/", "low")


def test_parse_response_drops_guessed_latin_length_and_stress():
    assert parse_response('{"ipa":"/hisˈpānuːs/"}', "latin") == ("/hispanus/", "low")


def test_build_messages_primes_language_and_period():
    msgs = build_messages("old-french", "ville")
    assert msgs[0]["role"] == "system" and "Old French" in msgs[0]["content"]
    assert "c. 1150" in msgs[0]["content"]
    assert "ville" in msgs[1]["content"]


def test_every_mined_language_has_a_period_guide():
    for language in LLM_LANGUAGES:
        assert "Conventions:" in build_messages(language, "x")[0]["content"], language


def test_build_messages_describes_branch_tags():
    assert "Irish, Scottish Gaelic or Welsh" in build_messages("celtic", "bard")[0]["content"]


def test_record():
    hit = record("irish", "cnoc", ("/knɔk/", "high"), "qwen2.5:7b")
    assert hit["ref"] == "irish:cnoc" and hit["ipa"] == "/knɔk/" and hit["method"] == METHOD
    miss = record("irish", "x", None, "qwen2.5:7b")
    assert miss["skipped"] == "no-ipa" and "ipa" not in miss


def test_load_done_retries_errored_rows(tmp_path):
    p = tmp_path / "_pronunciation.jsonl"
    p.write_text(
        "\n".join(
            [
                '{"language":"irish","form":"baile","ipa":"/bˠalʲə/","confidence":"high"}',
                '{"language":"irish","form":"x","skipped":"no-ipa"}',  # real outcome → done
                '{"language":"irish","form":"cnoc","error":"timeout"}',  # transient → retry
            ]
        ),
        encoding="utf-8",
    )
    # The errored row is NOT counted done, so a resumed run retries it.
    assert _load_done(p) == {("irish", "baile"), ("irish", "x")}
    assert _load_done(tmp_path / "missing.jsonl") == set()


def test_select_targets(tmp_path):
    db = tmp_path / "t.db"
    conn = sqlite3.connect(db)
    conn.executescript(
        "CREATE TABLE etymon (id INTEGER PRIMARY KEY, language TEXT, canonical_form TEXT, "
        "pronunciation_ipa TEXT, merged_into_id INTEGER);"
        "CREATE TABLE reflex_etymon (reflex_id INTEGER, etymon_id INTEGER);"
    )
    conn.executemany(
        "INSERT INTO etymon VALUES (?,?,?,?,?)",
        [
            (1, "irish", "baile", None, None),  # target
            (2, "irish", "cnoc", "/knɔk/", None),  # has IPA → excluded
            (3, "irish", "a b", None, None),  # space → excluded
            (4, "irish", "*recon", None, None),  # star → excluded
            (5, "old-french", "ville", None, None),  # target (other lang)
            (6, "irish", "orphan", None, None),  # no reflex link → excluded
            (7, "irish", "tombst", None, 1),  # merged OCR-loser (tombstone) → excluded
        ],
    )
    conn.executemany(
        "INSERT INTO reflex_etymon VALUES (?,?)",
        [
            (10, 1),
            (11, 2),
            (12, 3),
            (13, 4),
            (14, 5),
            (15, 7),
        ],  # row 7 HAS a reflex but is a tombstone
    )
    conn.commit()
    conn.close()
    assert select_targets(str(db), ("irish", "old-french")) == [
        ("irish", "baile"),
        ("old-french", "ville"),
    ]
    assert select_targets(str(db), ("old-french",)) == [("old-french", "ville")]


def test_ollama_url_defaults_to_the_shared_constant():
    """This CLI once hardcoded a LAN host, so a run without WYRD_OLLAMA_URL hit it silently."""
    url = next(p for p in lexicon_mine_pronunciation_llm.params if p.name == "ollama_url")
    # `is`: with WYRD_OLLAMA_URL set, == also passes for a separately hardcoded fallback.
    assert url.default is DEFAULT_OLLAMA_URL


def test_cli_records_ipa_and_errors_through_the_shared_client(tmp_path, monkeypatch):
    db = tmp_path / "lex.db"
    db.touch()
    monkeypatch.setattr(
        importlib.import_module(lexicon_mine_pronunciation_llm.callback.__module__),
        "select_targets",
        lambda path, langs: [("irish", "cnoc"), ("irish", "x")],
    )
    seen = []
    forms = ["cnoc", "x"]

    def _chat(self, system, user, schema):
        seen.append((self.base_url, self.model, self.temperature, self.keep_alive, self.timeout_s))
        assert [system, user] == [m["content"] for m in build_messages("irish", forms.pop(0))]
        if len(seen) == 2:
            raise RuntimeError("down")
        return {"ipa": "/knɔk/", "confidence": "high"}

    monkeypatch.setattr(OllamaClient, "chat_json", _chat)
    out = tmp_path / "out.jsonl"
    result = CliRunner().invoke(
        lexicon_mine_pronunciation_llm,
        ["--db", str(db), "--out", str(out), "--ollama-url", "http://llm.test/v1", "--model", "m"],
    )
    assert result.exit_code == 0, result.output
    ok, failed = (json.loads(line) for line in out.read_text().splitlines())
    assert ok["ipa"] == "/knɔk/" and "error" not in ok
    assert failed["error"] == "down"
    assert seen == [("http://llm.test/v1", "m", 0.1, "5m", 60.0)] * 2
    assert "ipa=1 errors=1" in result.output


def test_cli_checks_each_reply_against_its_own_language(tmp_path, monkeypatch):
    db = tmp_path / "lex.db"
    db.touch()
    monkeypatch.setattr(
        importlib.import_module(lexicon_mine_pronunciation_llm.callback.__module__),
        "select_targets",
        lambda path, langs: [("breton", "barn"), ("old-french", "barn")],
    )
    monkeypatch.setattr(OllamaClient, "chat_json", lambda *_: {"ipa": "/baʁn/"})
    out = tmp_path / "out.jsonl"
    result = CliRunner().invoke(
        lexicon_mine_pronunciation_llm, ["--db", str(db), "--out", str(out)]
    )
    assert result.exit_code == 0, result.output
    breton, french = (json.loads(line) for line in out.read_text().splitlines())
    assert breton["ipa"] == "/baʁn/" and french["skipped"] == "no-ipa"
