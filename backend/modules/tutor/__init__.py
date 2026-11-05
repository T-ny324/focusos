from backend.core.module import ModuleSpec
from backend.modules.tutor.router import router

MODULE = ModuleSpec(name="tutor", router=router, milestone="M2.5", implemented=False)
