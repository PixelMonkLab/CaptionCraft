"""CaptionCraft launcher.

    python main.py                 -> open the app
    python main.py video.mp4       -> open the app with a video loaded
    python main.py --cli ...       -> command-line mode (see: python main.py --cli --help)
"""
import os
import sys


def main():
    # A windowed app (Windows .exe / macOS .app) has no console: never crash on print()
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from captioncraft.cli import main as cli_main
        sys.exit(cli_main(sys.argv[2:]))

    os.environ.setdefault("QT_MEDIA_BACKEND", "ffmpeg")
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from captioncraft import APP_NAME
    from captioncraft.gui.main_window import MainWindow
    from captioncraft.gui.theme import apply_dark_theme

    class App(QApplication):
        """Handles macOS 'Open With' / dropping a file on the Dock icon."""
        pending = []
        window = None

        def event(self, e):
            from PySide6.QtCore import QEvent
            if e.type() == QEvent.FileOpen:
                path = e.file()
                if self.window is not None:
                    self.window._on_drop([path])
                else:
                    self.pending.append(path)
                return True
            return super().event(e)

    app = App(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    apply_dark_theme(app)
    w = MainWindow()
    app.window = w
    w.show()
    for p in app.pending:
        w._on_drop([p])
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args and os.path.exists(args[0]):
        w._on_drop([args[0]])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
