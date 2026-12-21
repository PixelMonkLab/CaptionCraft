"""CaptionCraft launcher.

    python main.py                 -> open the app
    python main.py video.mp4       -> open the app with a video loaded
    python main.py --cli ...       -> command-line mode (see: python main.py --cli --help)
"""
import os
import sys


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from captioncraft.cli import main as cli_main
        sys.exit(cli_main(sys.argv[2:]))

    os.environ.setdefault("QT_MEDIA_BACKEND", "ffmpeg")
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from captioncraft import APP_NAME
    from captioncraft.gui.main_window import MainWindow
    from captioncraft.gui.theme import apply_dark_theme

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    if os.path.exists(icon):
        app.setWindowIcon(QIcon(icon))
    apply_dark_theme(app)
    w = MainWindow()
    w.show()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if args and os.path.exists(args[0]):
        w._on_drop([args[0]])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
