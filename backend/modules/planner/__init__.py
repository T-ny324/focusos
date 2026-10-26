from backend.core.module import ModuleSpec
from backend.modules.planner.router import router
from backend.modules.planner.service import register_events

MODULE = ModuleSpec(
    name="planner",
    router=router,
    milestone="M1",
    register_events=register_events,
    implemented=False,
)
