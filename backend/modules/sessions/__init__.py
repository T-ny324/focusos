from backend.core.module import ModuleSpec
from backend.modules.sessions import models  # noqa: F401  (register tables)
from backend.modules.sessions.router import router

MODULE = ModuleSpec(name="sessions", router=router, milestone="M1", implemented=True)
