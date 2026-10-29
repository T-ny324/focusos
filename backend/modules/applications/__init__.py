from backend.core.module import ModuleSpec
from backend.modules.applications import models  # noqa: F401  (register tables)
from backend.modules.applications.router import router

MODULE = ModuleSpec(name="applications", router=router, milestone="M2", implemented=True)
