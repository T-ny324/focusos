from backend.core.module import ModuleSpec
from backend.modules.agents import models  # noqa: F401  (register tables)
from backend.modules.agents.router import router
from backend.modules.agents.service import register_events

MODULE = ModuleSpec(
    name="agents", router=router, milestone="M1", register_events=register_events, implemented=True
)
