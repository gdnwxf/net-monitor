"""PyInstaller 入口：以脚本方式启动包内应用。"""

from net_monitor.app import main

if __name__ == "__main__":
    raise SystemExit(main())
