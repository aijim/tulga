"""Shared child runner. Optional adapter lockdown precedes source admission/execution."""

import builtins
import json
from pathlib import Path
import resource
import runpy
import sys


def main(*, lockdown=None):
    request = json.load(sys.stdin)
    resource.setrlimit(
        resource.RLIMIT_AS, (request["memory_bytes"], request["memory_bytes"])
    )
    resource.setrlimit(
        resource.RLIMIT_CPU, (request["cpu_seconds"], request["cpu_seconds"])
    )
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    # One authoritative policy; -I -S does not depend on PYTHONPATH/site packages.
    policy = runpy.run_path(
        str(
            Path(__file__).resolve().parents[2]
            / "core"
            / "executor"
            / "execution_partition.py"
        )
    )
    isolation = None
    if lockdown is not None:
        try:
            isolation = lockdown()
        except Exception:
            sys.stdout.write(
                json.dumps(
                    {
                        "code": "native_isolation_unavailable",
                        "error": "required kernel isolation could not be installed",
                    }
                )
            )
            return
    try:
        prepared = policy["prepare_python"](request["source"])
        namespace = dict(request["inputs"])
        namespace["__builtins__"] = {
            name: getattr(builtins, name) for name in policy["BUILTINS"]
        }
        namespace["_tulga_list"] = policy["copy_list"]
        exec(compile(prepared, "<tulga-native-region>", "exec"), namespace, namespace)
        outputs = {name: namespace[name] for name in request["outputs"]}
        policy["json_value"](outputs)
        result = json.dumps(
            {
                "outputs": outputs,
                "usage": {
                    "cpu_seconds": (
                        resource.getrusage(resource.RUSAGE_SELF).ru_utime
                        + resource.getrusage(resource.RUSAGE_SELF).ru_stime
                    ),
                    "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                },
            },
            allow_nan=False,
        )
        if len(result.encode()) > request["max_output_bytes"]:
            result = json.dumps(
                {
                    "code": "native_output_limit",
                    "error": "native output transfer exceeds byte limit",
                }
            )
    except MemoryError:
        result = json.dumps(
            {"code": "native_memory_limit", "error": "native memory limit exceeded"}
        )
    except Exception as exc:
        result = json.dumps(
            {
                "code": "native_python_error",
                "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            }
        )
    if isolation is not None:
        response = json.loads(result)
        response["isolation"] = isolation
        result = json.dumps(response, allow_nan=False)
    sys.stdout.write(result)


if __name__ == "__main__":
    main()
