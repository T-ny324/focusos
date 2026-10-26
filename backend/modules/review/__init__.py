from backend.core.module import ModuleSpec
from backend.modules.review.router import router

MODULE = ModuleSpec(name="review", router=router, milestone="M1", implemented=False)
