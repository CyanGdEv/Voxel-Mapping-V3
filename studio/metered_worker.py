"""Launch the supported public worker with process-local HTTP accounting."""
import runpy
import sys
from studio.budget import install_worker_guard

def main():
    if len(sys.argv)<3 or sys.argv[2] not in ("studio.preset_build","studio.custom_area","studio.premium_build"):
        raise SystemExit("Invalid metered worker.")
    job,module=sys.argv[1:3]
    install_worker_guard(job,premium=module=="studio.premium_build")
    sys.argv=[module,*sys.argv[3:]]
    runpy.run_module(module,run_name="__main__",alter_sys=True)

if __name__=="__main__":main()
