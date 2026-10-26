from backend.core.module import ModuleSpec
from backend.modules.habits import models  # noqa: F401  (register tables)
from backend.modules.habits.router import router
from backend.modules.habits.service import seed

MODULE = ModuleSpec(name="habits", router=router, milestone="M1", seed=seed, implemented=False)
