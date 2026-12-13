"""Couleurs et feuille de style de l'éditeur (thème sombre, lisible)."""

from PySide6.QtGui import QColor

from ..core.models import TrackKind

KIND_COLORS = {
    TrackKind.VOIX_PRINCIPALE: QColor("#4FC3F7"),
    TrackKind.VOIX_SECONDAIRE: QColor("#81C784"),
    TrackKind.MUSIQUE: QColor("#FFB74D"),
    TrackKind.AMBIANCE: QColor("#BA68C8"),
    TrackKind.AUTRE: QColor("#90A4AE"),
}

BG = QColor("#1E2127")
LANE_A = QColor("#252931")
LANE_B = QColor("#22262D")
GRID = QColor("#323843")
GRID_STRONG = QColor("#414957")
TEXT = QColor("#D8DEE9")
TEXT_DIM = QColor("#8C96A8")
PLAYHEAD = QColor("#FF5370")
SELECTION = QColor("#FFFFFF")

STYLESHEET = """
QWidget { background: #1B1E24; color: #D8DEE9; font-size: 10pt; }
QToolBar { background: #20242B; border: none; spacing: 4px; padding: 3px; }
QToolButton { padding: 5px 8px; border-radius: 4px; }
QToolButton:hover { background: #2E3440; }
QToolButton:checked { background: #3B4252; }
QPushButton { background: #2E3440; border: 1px solid #3B4252; border-radius: 4px; padding: 5px 10px; }
QPushButton:hover { background: #3B4252; }
QPushButton:checked { background: #5E81AC; color: white; }
QPushButton:disabled { color: #5c6370; }
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox { background: #262A32; border: 1px solid #3B4252;
    border-radius: 3px; padding: 2px 4px; }
QGroupBox { border: 1px solid #343a46; border-radius: 6px; margin-top: 12px; padding-top: 8px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: #88C0D0; }
QTabWidget::pane { border: 1px solid #343a46; }
QTabBar::tab { background: #22262D; padding: 6px 12px; }
QTabBar::tab:selected { background: #2E3440; color: #88C0D0; }
QSlider::groove:horizontal { height: 4px; background: #3B4252; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; margin: -5px 0; background: #88C0D0; border-radius: 6px; }
QProgressBar { border: 1px solid #3B4252; border-radius: 3px; text-align: center; height: 14px; }
QProgressBar::chunk { background: #5E81AC; }
QScrollBar:horizontal, QScrollBar:vertical { background: #1B1E24; }
QStatusBar { background: #20242B; }
QLabel#timeLabel { font-family: Consolas, 'DejaVu Sans Mono', monospace; font-size: 13pt; color: #88C0D0; }
QFrame#trackHeader { background: #23272E; border-bottom: 1px solid #2f343d; }
QFrame#trackHeader[selected="true"] { background: #2B313B; }
"""
