from typing import Literal
from pydantic import BaseModel

FllView = Literal["fll-sheet", "fll-timer"]


class AppState(BaseModel):
    mode: Literal["splash", "fll-comp", "ftc-comp", "frc-comp"] = "splash"
    fll_view: FllView = "fll-sheet"

