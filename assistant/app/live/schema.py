"""A small, closed action language. Coordinates are physical Windows desktop pixels."""
from typing import Annotated, Literal, Union
from pydantic import BaseModel, ConfigDict, Field, model_validator

Pixel = Annotated[int, Field(ge=-65535, le=65535)]
Label = Annotated[str, Field(min_length=1, max_length=120)]
Duration = Annotated[float, Field(ge=0, le=3)]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class Target(Record):
    x: Pixel | None = None
    y: Pixel | None = None
    target_label: Label | None = None

    @model_validator(mode="after")
    def complete(self):
        if (self.x is None) != (self.y is None) or self.x is None and not self.target_label:
            raise ValueError("Provide a label or both coordinates")
        return self


class Click(Target):
    tool: Literal["click"] = "click"
    button: Literal["left", "right"] = "left"
    clicks: Literal[1, 2] = 1


class Move(Target):
    tool: Literal["move_mouse", "highlight"] = "move_mouse"


class Keys(Record):
    tool: Literal["hotkey"] = "hotkey"
    keys: list[Label] = Field(min_length=1, max_length=4)


class Type(Record):
    tool: Literal["type_text"] = "type_text"
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    interval: Annotated[float, Field(ge=0, le=.2)] = 0


class Drag(Record):
    tool: Literal["drag"] = "drag"
    start_x: Pixel
    start_y: Pixel
    end_x: Pixel
    end_y: Pixel
    duration: Duration = .4
    # Points passed on the way, with the button held: a drawn stroke (start → via… → end).
    via: list[tuple[Pixel, Pixel]] = Field(default_factory=list, max_length=60)


class Scroll(Record):
    tool: Literal["scroll"] = "scroll"
    dx: Annotated[int, Field(ge=-12, le=12)] = 0
    dy: Annotated[int, Field(ge=-12, le=12)] = 0


class Mark(Record):
    id: Label
    type: Literal["bbox", "arrow", "label", "checklist_item", "counter"]
    x: Pixel
    y: Pixel
    w: Pixel = 0
    h: Pixel = 0
    color: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")] = "#74e4ff"
    text: str = Field(default="", max_length=160)
    label: str = Field(default="", max_length=160)
    checked: bool = False


class Draw(Record):
    tool: Literal["overlay_draw"] = "overlay_draw"
    elements: list[Mark] = Field(min_length=1, max_length=32)


class Clear(Record):
    tool: Literal["overlay_clear"] = "overlay_clear"
    ids: list[Label] = Field(min_length=1, max_length=32)


class Confirm(Record):
    tool: Literal["request_confirmation"] = "request_confirmation"
    risk_reason: Label
    target_x: Pixel
    target_y: Pixel


Action = Annotated[Union[Click, Move, Type, Keys, Scroll, Drag, Draw, Clear, Confirm],
                   Field(discriminator="tool")]


class Plan(Record):
    # Public status only. The UI does not request, expose or store private reasoning.
    summary: str = Field(default="", max_length=180)
    autonomy_mode: Literal["GRANULAR", "GOAL_DIRECTED"] = "GRANULAR"
    speed_tier: Literal["DEFAULT", "FASTEST"] = "DEFAULT"
    actions: list[Action] = Field(max_length=32)

