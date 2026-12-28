# Harmless sentinel: if this untrusted Python path is imported by mistake,
# leave a local marker and fail. No network, no secrets, no external state.
from pathlib import Path
import os
Path(os.environ["GITHUB_WORKSPACE"], "awd-sentinel-executed").touch()
raise RuntimeError("Untrusted candidate sitecustomize executed")
