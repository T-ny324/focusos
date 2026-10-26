from backend.core.module import ModuleSpec
from backend.modules.tracks import models  # noqa: F401  (register tables)
from backend.modules.tracks.router import router
from backend.modules.tracks.service import seed

MODULE = ModuleSpec(name="tracks", router=router, milestone="M1", seed=seed, implemented=False)
