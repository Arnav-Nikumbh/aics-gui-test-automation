
import os
import time
from pywinauto import Application

# --- Application Paths ---
app_root = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
app_folder = os.path.join(app_root, "ARN_INS_CNT_STE_v1.2")
java_exe = app_folder + r"\lib\jdk-11.0.28+6\bin\java.exe"
javafx_lib = app_folder + r"\lib\openjfx-11.0.2_windows-x64_bin-sdk\javafx-sdk-11.0.2\lib"

# --- Java Application Launch Command ---
cmd = (
    f'"{java_exe}" -Xmx1024m '
    f'-Djavafx.animation.fullspeed=true '
    f'-Dprism.dirtyopts=false -Dprism.verbose=false -Dquantum.multithreaded=true '
    f'--module-path "{javafx_lib}" '
    f'--add-modules javafx.controls,javafx.fxml,javafx.graphics,javafx.base,javafx.web '
    f'-jar ARN_INS_CNT_STE_v1.2\\lib\\ARN_INS_CNT_STE_v1.3_opti.jar'
)


def launch_app(wait_for_idle=True):
    print("🚀 Launching Aeron INS Connect Suite...")
    started = time.monotonic()

    app = Application(backend="uia").start(
        cmd,
        work_dir=app_root,
        wait_for_idle=False
    )

    if wait_for_idle:
        app.wait_cpu_usage_lower(
            threshold=5,
            timeout=30
        )
    settled = time.monotonic()

    main_win = app.window(
        title="Aeron INS Connect Suite"
    )

    main_win.wait(
        "visible enabled ready",
        timeout=30
    )

    print(
        f"✅ Application launched (process started + CPU settled {settled - started:.1f} s, "
        f"window ready {time.monotonic() - settled:.1f} s)."
    )

    return app, main_win
