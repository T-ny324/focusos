from backend.core.module import ModuleSpec
from backend.modules.tutor import models  # noqa: F401  (register tables)
from backend.modules.tutor.router import router
from backend.modules.tutor.service import seed

MODULE = ModuleSpec(
    name="tutor",
    router=router,
    milestone="M2.5",
    seed=seed,
    seed_key="tutor",
    implemented=True,
)
