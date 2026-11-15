from backend.core.module import ModuleSpec
from backend.modules.profile.router import router
from backend.modules.profile.service import register_events, seed

MODULE = ModuleSpec(
    name="profile",
    router=router,
    milestone="M3",
    register_events=register_events,
    seed=seed,
    seed_key="stats",
    implemented=True,
)
