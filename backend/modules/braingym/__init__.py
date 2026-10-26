from backend.core.module import ModuleSpec
from backend.modules.braingym.router import router

MODULE = ModuleSpec(name="braingym", router=router, milestone="M2", implemented=False)
