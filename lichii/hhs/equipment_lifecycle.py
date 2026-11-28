"""Tested state machine for native Sword/Shield HUD child layout lifetimes.

This is deliberately a *contract*, not a working C++/AArch64 game renderer.
Callers must translate actions into verified native engine operations. In
particular, a native-created layout is not considered safe to display until
its pane ownership, texture completion and teardown rules are established.
"""
from dataclasses import dataclass, field
from typing import Literal

from .equipment_visual import EquipmentKind, presentation

ActionName = Literal[
    "hide", "detach", "create_child", "request_icon", "clear_icon",
    "set_native_glyph", "show", "report_unusable_layout"
]


@dataclass(frozen=True)
class ChildAction:
    name: ActionName
    value: str | None = None


@dataclass
class ChildPanelLifecycle:
    kind: EquipmentKind
    generation: int | None = None
    has_child: bool = False
    actor_requested: str | None = None
    icon_confirmed: bool = False
    is_visible: bool = False
    glyph_bound: bool = False
    # Native UI bridge should give each screen recreation a new generation.
    # This state never retains a raw game pointer or transient String64 data.

    def step(self, *, screen_generation: int | None, hud_open: bool,
             data_available: bool, actor: str | None,
             geometry_fits: bool, child_ready: bool,
             completed_icon_actor: str | None = None) -> tuple[ChildAction, ...]:
        actions: list[ChildAction] = []
        target = presentation(self.kind, actor, hud_open=hud_open,
                              data_available=data_available)
        valid_panel = target.show_slot and geometry_fits and screen_generation is not None

        if screen_generation != self.generation:
            # Hide before detaching; never reuse a pane from a prior scene.
            if self.is_visible:
                actions.append(ChildAction("hide"))
            if self.has_child:
                actions.append(ChildAction("detach"))
            self.generation = screen_generation
            self.has_child = False
            self.actor_requested = None
            self.icon_confirmed = False
            self.is_visible = False
            self.glyph_bound = False

        if not valid_panel:
            if self.is_visible:
                actions.append(ChildAction("hide"))
                self.is_visible = False
            if not geometry_fits and target.show_slot:
                actions.append(ChildAction("report_unusable_layout", "clipping"))
            return tuple(actions)

        if not self.has_child:
            actions.append(ChildAction("create_child"))
            self.has_child = True
            self.actor_requested = None
            self.icon_confirmed = False
            self.glyph_bound = False
            return tuple(actions)

        if not child_ready:
            if self.is_visible:
                actions.append(ChildAction("hide"))
                self.is_visible = False
            return tuple(actions)

        if not self.glyph_bound:
            actions.append(ChildAction("set_native_glyph", target.glyph))
            self.glyph_bound = True

        if not target.show_icon:
            if self.is_visible:
                actions.append(ChildAction("hide"))
                self.is_visible = False
            if self.actor_requested is not None:
                actions.append(ChildAction("clear_icon"))
                self.actor_requested = None
                self.icon_confirmed = False
            # Empty equipment leaves the child slot blank; not stale.
            if target.state == "none" and not self.is_visible:
                actions.append(ChildAction("show"))
                self.is_visible = True
            return tuple(actions)

        # An equipment swap must hide the previous frame before re-binding.
        if self.actor_requested != target.actor:
            if self.is_visible:
                actions.append(ChildAction("hide"))
                self.is_visible = False
            self.actor_requested = target.actor
            self.icon_confirmed = False
            actions.append(ChildAction("request_icon", target.native_icon_name))
            return tuple(actions)

        # Native loader completion must match the *current* requested actor.
        # Older request completions cannot resurrect an obsolete image.
        if completed_icon_actor == self.actor_requested:
            self.icon_confirmed = True
        if self.icon_confirmed and not self.is_visible:
            actions.append(ChildAction("show"))
            self.is_visible = True
        return tuple(actions)
