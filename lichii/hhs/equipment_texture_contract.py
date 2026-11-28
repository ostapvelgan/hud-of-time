"""No executable patch: safe native texture selection protocol.

Classic Item Slots' native-call evidence establishes how to initialize an icon
wrapper and submit the icon/shadow requests. It does NOT establish a safe
renderer, allocator ownership, or a custom equipment-menu child constructor.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Literal

ActorType=Literal['sword','shield']
SWORDS=frozenset(('Weapon_Sword_Kokiri','Weapon_Sword_Master','Weapon_Sword_Giant',
                  'Weapon_Sword_Biggoron','Weapon_Sword_BrokenGiant'))
SHIELDS=frozenset(('Weapon_Shield_Deku','Weapon_Shield_Hylian','Weapon_Shield_Mirror'))
GUIDES={'sword':'\ue043','shield':'\ue046'}

@dataclass(frozen=True)
class IconRequest:
    kind:ActorType
    actor:str | None
    generation:int
    icon:str | None
    shadow:str | None
    glyph:str
    visible_after_async_ready:bool=False


def choose(kind:ActorType, actor:str | None, generation:int)->IconRequest:
    actors={'sword':SWORDS,'shield':SHIELDS}
    if kind not in actors: raise ValueError('bad equipment kind')
    if generation<0:raise ValueError('invalid generation')
    if actor and actor not in actors[kind]:raise ValueError('unrecognized equipped actor')
    return IconRequest(kind,actor,generation,
        f'UI/Tex/Icon/{actor}' if actor else None,
        f'UI/Tex/IconSh/{actor}_Sh' if actor else None,GUIDES[kind])


@dataclass
class TextureGate:
    generation:int=-1
    requested_actor:str | None=None
    icon_ready:bool=False
    shadow_ready:bool=False

    def request(self, request:IconRequest):
        self.generation=request.generation
        self.requested_actor=request.actor
        self.icon_ready=False
        self.shadow_ready=False

    def completion(self, generation:int, actor:str, *, icon:bool):
        if generation!=self.generation or actor!=self.requested_actor:return False
        if icon:self.icon_ready=True
        else:self.shadow_ready=True
        return True

    def may_show(self):
        return self.requested_actor is not None and self.icon_ready and self.shadow_ready
