from dataclasses import dataclass


@dataclass(frozen=True)
class MetalIdealizationDefaults:
    level: str = "standard"
    moment_connection_behavior: str = "rigid_link"
