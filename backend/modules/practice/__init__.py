from backend.core.module import ModuleSpec
from backend.modules.practice import models  # noqa: F401  (register tables)
from backend.modules.practice.router import router

MODULE = ModuleSpec(name="practice", router=router, milestone="M1", implemented=True)
