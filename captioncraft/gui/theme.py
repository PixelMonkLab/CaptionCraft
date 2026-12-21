from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

ACCENT = "#7C5CFF"


def apply_dark_theme(app: QApplication) -> None:
    app.setStyle(QStyleFactory.create("Fusion"))
    p = QPalette()
    bg, base, alt, text = QColor("#1b1c22"), QColor("#14151a"), QColor("#23252d"), QColor("#e6e6ea")
    p.setColor(QPalette.Window, bg)
    p.setColor(QPalette.WindowText, text)
    p.setColor(QPalette.Base, base)
    p.setColor(QPalette.AlternateBase, alt)
    p.setColor(QPalette.ToolTipBase, alt)
    p.setColor(QPalette.ToolTipText, text)
    p.setColor(QPalette.Text, text)
    p.setColor(QPalette.Button, alt)
    p.setColor(QPalette.ButtonText, text)
    p.setColor(QPalette.BrightText, QColor("#ff5c5c"))
    p.setColor(QPalette.Highlight, QColor(ACCENT))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    p.setColor(QPalette.PlaceholderText, QColor("#7d7f8a"))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor("#666"))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#666"))
    app.setPalette(p)
    app.setStyleSheet(f"""
        QToolTip {{ color: #e6e6ea; background: #23252d; border: 1px solid #3a3c46; }}
        QGroupBox {{ border: 1px solid #2e3039; border-radius: 6px; margin-top: 12px; padding-top: 6px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #b9b3ff; }}
        QPushButton {{ padding: 5px 12px; border-radius: 5px; border: 1px solid #3a3c46; background: #262831; }}
        QPushButton:hover {{ background: #30323d; }}
        QPushButton:disabled {{ color: #666; }}
        QPushButton#primary {{ background: {ACCENT}; border: none; color: white; font-weight: 600; padding: 8px 14px; }}
        QPushButton#primary:hover {{ background: #6a4cf0; }}
        QPushButton#primary:disabled {{ background: #3d3566; color: #aaa; }}
        QTabWidget::pane {{ border: 1px solid #2e3039; border-radius: 6px; }}
        QTabBar::tab {{ padding: 7px 16px; background: #1f2027; border: 1px solid #2e3039; border-bottom: none;
                        border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 2px; }}
        QTabBar::tab:selected {{ background: #2a2c36; color: white; }}
        QTableWidget {{ gridline-color: #2a2c35; }}
        QHeaderView::section {{ background: #22242c; padding: 4px; border: none; border-right: 1px solid #2e3039; }}
        QProgressBar {{ border: 1px solid #3a3c46; border-radius: 5px; text-align: center; height: 18px; }}
        QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
        QToolButton {{ border-radius: 4px; padding: 4px; }}
        QToolButton:checked {{ background: {ACCENT}; color: white; }}
        QScrollArea {{ border: none; }}
    """)
