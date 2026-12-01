"""Launch the detached local HLS producer in a system Python interpreter."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from resources.lib.streaming import run, write_state

if __name__ == "__main__":
    job = Path(sys.argv[1])
    try:
        run(job)
    except Exception as error:
        write_state(job, {"phase": "error", "closed": True, "error": str(error)})
