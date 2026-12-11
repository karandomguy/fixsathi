"""Card A2: the pure rules from contracts/gates.md."""
import pytest

from backend.agent.gates import classify_reply, readback, safety_steps


@pytest.mark.parametrize("text", ["haan", "Haan ji", "theek hai, kar do", "ok", "yes please", "हाँ", "जी हाँ",
                                  "ठीक है", "chalega", "Haan.", "sure", "Yes, send it", "go ahead",
                                  "yeah do it", "haan bhejo", "bhej do", "confirm"])
def test_yes(text):
    assert classify_reply(text) == "yes"


@pytest.mark.parametrize("text", ["nahi", "na", "ruko", "cancel it", "no", "नहीं", "मत करो",
                                  "haan... nahi ruko", "theek hai par abhi mat", "stop",
                                  "no, don't send it", "yes... no wait, cancel"])
def test_no_and_no_wins(text):
    assert classify_reply(text) == "no"


@pytest.mark.parametrize("text", ["hai", "ha", "nokia", "kya bola", "", "   ", "ek minute", "haath dho ke aata hoon"])
def test_unclear(text):
    assert classify_reply(text) == "unclear"


def test_short_tokens_count_only_alone():
    assert classify_reply("na") == "no"
    assert classify_reply("capacitor na ho to") == "unclear"   # "na" inside a sentence is not a no
    assert classify_reply("ok") == "yes"
    assert classify_reply("ok karo") == "yes"                  # "karo" is a whole yes word
    assert classify_reply("ok wait karo") == "no"              # "wait" holds it: never write on a maybe


def test_readback_languages():
    p = {"job_id": "4821", "part_code": "CAP-2.5", "quantity": 1, "source_location": "Van: Ravi"}
    assert readback("create_parts_request", p) == "Van: Ravi se 1 CAP-2.5 job 4821 pe chadhaun? Haan ya nahi?"
    assert "Yes or no" in readback("create_parts_request", p, "en-IN")
    with pytest.raises(ValueError):
        readback("search_knowledge", {})


def test_safety_rule():
    first = safety_steps("electrical", "R32", safety_sent=False)
    assert first[0] == "Switch off and isolate power" and "R32 is flammable" in first[-1]
    assert safety_steps("electrical", "R32", safety_sent=True) == []          # once per session
    assert safety_steps("check", "R32", safety_sent=False) == []
    assert safety_steps("refrigerant", "R32", safety_sent=True)[0].startswith("R32")   # every refrigerant step
    assert "Recover the refrigerant" in safety_steps("refrigerant", "R410A", safety_sent=True)[1]
    assert len(safety_steps("electrical", "R410A", safety_sent=False)) == 2


def test_effective_kind_never_weaker_than_words():
    from backend.agent.gates import effective_kind
    assert effective_kind("check", "Check outdoor fan capacitor value.") == "electrical"
    assert effective_kind("check", "Gas pressure dekho") == "refrigerant"
    assert effective_kind("electrical", "R32 leak test karo") == "refrigerant"
    assert effective_kind("check", "Fan blade haath se ghumao") == "check"
    assert effective_kind("check", "कैपेसिटर देखो") == "electrical"


def test_part_resolver():
    from backend.agent.parts import resolve_part_code as r
    cat = {"CAP-2.5": "Fan capacitor 2.5 uF", "CAP-35": "Compressor capacitor 35 uF", "CONT-30": "Contactor 30 A",
           "FM-10": "Outdoor fan motor 1 ton", "FM-15": "Outdoor fan motor 1.5 ton"}
    assert r("CAP-2.5UF", cat) == "CAP-2.5" and r("cap-2.5", cat) == "CAP-2.5"
    assert r("2.5 microfarad capacitor", cat) == "CAP-2.5" and r("35uF capacitor", cat) == "CAP-35"
    assert r("fan motor 1.5 ton", cat) == "FM-15" and r("contactor", cat) == "CONT-30"
    assert r("capacitor", cat) is None and r("fan motor", cat) is None     # ambiguous: never guess
    assert r("CAP-25", cat) is None and r("XYZ-9", cat) is None             # 25 is not 2.5
