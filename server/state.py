from typing import Literal
from pydantic import BaseModel, Field

FllView = Literal["fll-sheet", "fll-timer"]


class MusicAudio(BaseModel):
    """Music has two preset levels (0-100, low <= high). `ducked` says which one
    is in effect right now: low while ducked, high otherwise."""
    low: int = 20
    high: int = 80
    ducked: bool = False


class MicAudio(BaseModel):
    """The mic stays at one constant level, with a mute switch."""
    level: int = 70
    muted: bool = False


class AudioState(BaseModel):
    music: MusicAudio = Field(default_factory=MusicAudio)
    mic: MicAudio = Field(default_factory=MicAudio)


class AppState(BaseModel):
    mode: Literal["splash", "fll-comp", "ftc-comp", "frc-comp"] = "splash"
    fll_view: FllView = "fll-sheet"
    audio: AudioState = Field(default_factory=AudioState)

