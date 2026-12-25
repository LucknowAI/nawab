import asyncio

from pydantic_ai.messages import ModelResponse, PartEndEvent, PartStartEvent, TextPart

from src.handlers.streaming import drop_repeated_text, without_repeated_text


def _part(index, text, previous=None):
    part = TextPart(content=text)
    return [PartStartEvent(index=index, part=part, previous_part_kind=previous),
            PartEndEvent(index=index, part=part)]


def _started(*events):
    async def source():
        for event in events:
            yield event

    async def run():
        return [e.part.content async for e in without_repeated_text(source()) if e.event_kind == "part_start"]

    return asyncio.run(run())


def test_back_to_back_duplicate_is_dropped():
    assert _started(*_part(0, "Aadaab"), *_part(1, "Aadaab", "text")) == ["Aadaab"]


def test_different_second_part_survives():
    assert _started(*_part(0, "Aadaab"), *_part(1, "Janab", "text")) == ["Aadaab", "Janab"]


def test_saved_history_is_deduplicated():
    msg = ModelResponse(parts=[TextPart(content="Aadaab"), TextPart(content="Aadaab")])
    assert [p.content for p in drop_repeated_text([msg])[0].parts] == ["Aadaab"]
