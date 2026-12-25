"""Frames a client may send over the chat WebSocket."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter


class RunMsg(BaseModel):
    type: Literal["run"]
    thread_id: str | None = None
    content: str = ""  # empty is rejected by the run loop with "content is required"
    voice_mode: bool = False


class UserInputMsg(BaseModel):
    type: Literal["user_input"]
    content: str = ""


class AuthMsg(BaseModel):
    """Browsers always send this on open; it is only used when no cookie was present."""
    type: Literal["auth"]


ClientMsg = Annotated[RunMsg | UserInputMsg | AuthMsg, Field(discriminator="type")]
client_msg = TypeAdapter(ClientMsg)
