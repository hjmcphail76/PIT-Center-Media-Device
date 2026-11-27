from typing import Literal
from pydantic import BaseModel

class AppState(BaseModel):
    mode: Literal["splash", "fll-comp", "ftc-comp", "frc-comp"] = "splash"

