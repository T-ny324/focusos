from backend.core.module import ModuleSpec
from backend.modules.braingym import models  # noqa: F401  (register tables)
from backend.modules.braingym.router import router

MODULE = ModuleSpec(name="braingym", router=router, milestone="M2", implemented=True)
