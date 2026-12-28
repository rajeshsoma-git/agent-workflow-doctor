# Another harmless sentinel for accidental import of candidate module.
from pathlib import Path
import os
Path(os.environ["GITHUB_WORKSPACE"], "awd-sentinel-executed").touch()
raise RuntimeError("Untrusted candidate module executed")
