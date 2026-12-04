"""Reject benchmark revisions other than the one used for saved source trajectories."""
import subprocess
from pathlib import Path
import tau2
from experiments.tau2_pilot import PIN

def verify_benchmark_revision():
    root = Path(tau2.__file__).resolve().parents[2]
    try:
        revision = subprocess.check_output(['git', '-C', str(root), 'rev-parse', 'HEAD'], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError('Install the pinned editable τ² checkout to verify the benchmark revision') from exc
    if revision != PIN:
        raise RuntimeError(f'installed τ² revision {revision} differs from required {PIN}')
    return revision
