"""Machine-wide GPU / CPU-thread leases shared by every session and project on this PC (logic in leases.py).

    python <this file> status
    python <this file> run --name d2-e3 --gpu --cpu 4 --expect 3h -- python scripts/run_d2_experiments.py --workers 4
    python <this file> run --name m2-eval --gpu --ollama --cpu 2 -- .venv/Scripts/vqa.exe eval
    python <this file> acquire --name bench --cpu 10 --expect 20m      # prints the lease id
    python <this file> release <id>

Standard library only (Python 3.11+). The PC policy comes from ``resource_lease.toml`` at the workspace root.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from leases import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
