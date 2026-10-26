from backend.core.module import ModuleSpec
from backend.modules.sessions.router import router

MODULE = ModuleSpec(name="sessions", router=router, milestone="M1", implemented=False)
