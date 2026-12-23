"""Start the native NiceGUI desktop application with uv run main.py."""

from multiprocessing import freeze_support

from ethorg.desktop import main

if __name__ == "__main__":
    freeze_support()
    main()
