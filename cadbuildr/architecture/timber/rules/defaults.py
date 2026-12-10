from dataclasses import dataclass


@dataclass(frozen=True)
class WoodIdealizationDefaults:
    level: str = "standard"
    shear_wall_mode: str = "auto"
