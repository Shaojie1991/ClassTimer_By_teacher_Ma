from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    background: str
    card: str
    surface: str
    surface_alt: str
    text_primary: str
    text_secondary: str
    accent: str
    accent_hover: str
    accent_soft: str
    ring_track: str
    border: str
    shadow: str
    disabled: str
    warn: str = "#C56A00"
    danger: str = "#D92D20"


LIGHT_THEME = Theme(
    name="light",
    background="#EAF0F9",
    card="rgba(255, 255, 255, 230)",
    surface="rgba(255, 255, 255, 215)",
    surface_alt="#F1F5FB",
    text_primary="#1B2A44",
    text_secondary="#66758D",
    accent="#2875ED",
    accent_hover="#1761D8",
    accent_soft="#E5EEFF",
    ring_track="rgba(109, 150, 196, 52)",
    border="#DDE5F0",
    shadow="#7293B8",
    disabled="#A8B4C6",
)

DARK_THEME = Theme(
    name="dark",
    background="#101722",
    card="rgba(29, 40, 58, 245)",
    surface="#202D42",
    surface_alt="#26354C",
    text_primary="#F8FAFC",
    text_secondary="#A5B6CF",
    accent="#448FFB",
    accent_hover="#307BEC",
    accent_soft="#293F62",
    ring_track="rgba(160, 201, 255, 42)",
    border="#35445C",
    shadow="#101722",
    disabled="#6B7688",
    warn="#FFB340",
    danger="#FF6B61",
)

THEMES = {
    LIGHT_THEME.name: LIGHT_THEME,
    DARK_THEME.name: DARK_THEME,
}


def theme_by_name(name: str) -> Theme:
    return THEMES.get(name, LIGHT_THEME)


def build_stylesheet(theme: Theme) -> str:
    return f"""
* {{
    font-family: "Microsoft YaHei UI", "Segoe UI", Arial, sans-serif;
}}

QMainWindow {{
    background: transparent;
}}

QWidget#root {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {theme.background}, stop:0.42 {theme.accent_soft}, stop:1 {theme.background});
    border-radius: 32px;
}}

QWidget#root[launcherMode="true"] {{
    background: transparent;
}}

QFrame#contentCard {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 {theme.surface}, stop:0.46 {theme.card}, stop:1 {theme.surface_alt});
    border: 1px solid {theme.border};
    border-radius: 32px;
}}

QWidget#root[fullscreen="true"], QFrame#contentCard[fullscreen="true"] {{
    background: {theme.background}; border: 0; border-radius: 0;
}}

QFrame#launcherFrame {{
    background: transparent;
    border: 0;
}}

QLabel#launcherAvatar {{
    background: transparent;
    border-radius: 84px;
}}

QFrame#avatarFrame {{
    background: transparent;
    border: 0;
}}

QLabel#titleLabel {{
    color: {theme.text_primary};
    font-size: 28px;
    font-weight: 700;
}}

QLabel#subtitleLabel, QLabel#footerLabel, QLabel#sectionLabel, QLabel#volumeLabel, QLabel#volumeValue {{
    color: {theme.text_secondary};
}}

QLabel#subtitleLabel {{
    font-size: 12px;
    font-weight: 500;
}}

QLabel#sectionLabel {{
    font-size: 15px;
    font-weight: 600;
}}

QLabel#footerLabel {{
    font-size: 15px;
}}

QLabel#footerLabel[focusMode="true"] {{
    font-weight: 650;
}}

QLabel#volumeLabel, QLabel#volumeValue {{
    font-size: 15px;
    font-weight: 650;
}}

QPushButton {{
    background: {theme.surface};
    border: 1px solid {theme.border};
    border-radius: 16px;
    color: {theme.text_secondary};
    font-size: 16px;
    font-weight: 600;
    padding: 6px 12px;
}}

QPushButton:hover {{
    background: {theme.surface_alt};
    color: {theme.text_primary};
}}

QPushButton:pressed {{
    background: {theme.accent_soft};
}}

QPushButton:checked {{
    background: {theme.accent_soft};
    border: 1px solid {theme.accent};
    color: {theme.accent};
}}

QPushButton:disabled {{
    color: {theme.disabled};
    background: {theme.surface_alt};
}}

QPushButton#primaryButton, QPushButton#focusPrimaryButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {theme.accent}, stop:1 #526AEB);
    border: 0;
    color: white;
    font-size: 20px;
    font-weight: 650;
    padding: 10px 24px;
}}

QPushButton#primaryButton:hover, QPushButton#focusPrimaryButton:hover {{
    background: {theme.accent_hover};
}}

QPushButton#secondaryButton, QPushButton#focusButton {{
    min-height: 42px;
}}

QToolButton#themeButton, QToolButton#settingsButton {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 22px;
    color: {theme.text_secondary};
    font-size: 21px;
    font-weight: 700;
}}

QToolButton#themeButton:hover, QToolButton#settingsButton:hover {{
    background: {theme.accent_soft};
    color: {theme.accent};
}}

QToolButton#globalRestoreButton {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 16px;
    color: {theme.text_secondary};
    font-size: 15px;
    font-weight: 700;
}}

QToolButton#globalRestoreButton:hover {{
    background: {theme.accent_soft};
    color: {theme.accent};
}}

QToolButton#windowControl, QToolButton#windowSizeButton, QToolButton#windowCloseButton {{
    background: transparent; color: {theme.text_secondary};
    border: 1px solid {theme.border}; border-radius: 10px;
    font-size: 20px;
}}
QToolButton#windowSizeButton {{ font-size: 14px; font-weight: 600; }}
QToolButton#windowControl:hover, QToolButton#windowSizeButton:hover {{
    background: {theme.accent_soft}; color: {theme.accent};
}}
QToolButton#windowCloseButton:hover {{ background: #E34D59; color: white; border-color: #E34D59; }}

QDialog#settingsDialog {{
    background: {theme.background};
    color: {theme.text_primary};
}}

QLabel#settingsTitle {{
    color: {theme.text_primary};
    font-size: 24px;
    font-weight: 800;
}}

QLabel#settingsSubtitle {{
    color: {theme.text_secondary};
    font-size: 14px;
    font-weight: 550;
}}

QPushButton#settingsCloseButton {{
    background: {theme.accent};
    border: 0;
    color: white;
    font-size: 16px;
    font-weight: 700;
}}

QPushButton#settingsCloseButton:hover {{
    background: {theme.accent_hover};
}}

QWidget#timeInput {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 16px;
}}

QWidget#timeInput[hovered="true"] {{
    border: 2px solid {theme.accent};
}}

QLabel#timeInputLabel {{
    color: {theme.text_secondary};
    font-size: 15px;
    font-weight: 650;
}}

QLabel#timeInputValue {{
    color: {theme.text_primary};
    font-size: 22px;
    font-weight: 750;
}}

QLineEdit#timeInputEditor {{
    background: transparent;
    border: 0;
    color: {theme.text_primary};
    selection-background-color: {theme.accent};
    selection-color: white;
    font-size: 22px;
    font-weight: 750;
    padding: 0;
}}

QToolButton#stepButton {{
    background: transparent;
    border: 0;
    color: {theme.text_secondary};
    font-size: 18px;
    font-weight: 800;
}}

QToolButton#stepButton:hover {{
    color: {theme.accent};
}}

QFrame#volumeFrame {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 16px;
}}

QFrame#startupFrame {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 16px;
}}

QFrame#soundFrame {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 16px;
}}

QLabel#startupLabel, QLabel#soundLabel {{
    color: {theme.text_primary};
    font-size: 16px;
    font-weight: 700;
}}

QLabel#startupSubtitle, QLabel#soundSubtitle {{
    color: {theme.text_secondary};
    font-size: 13px;
    font-weight: 500;
}}

QComboBox {{
    background: {theme.surface};
    border: 1px solid {theme.border};
    border-radius: 14px;
    color: {theme.text_primary};
    font-size: 15px;
    font-weight: 650;
    min-width: 136px;
    min-height: 36px;
    padding: 4px 28px 4px 12px;
}}

QComboBox:hover {{
    border: 1px solid {theme.accent};
}}

QComboBox::drop-down {{
    border: 0;
    width: 28px;
}}

QComboBox QAbstractItemView {{
    background: {theme.surface};
    border: 1px solid {theme.border};
    color: {theme.text_primary};
    selection-background-color: {theme.accent_soft};
    selection-color: {theme.accent};
    outline: 0;
}}

QCheckBox#startupSwitch, QCheckBox#switch {{
    spacing: 0;
}}

QCheckBox#startupSwitch::indicator, QCheckBox#switch::indicator {{
    width: 50px;
    height: 28px;
    border-radius: 14px;
    background: {theme.ring_track};
    border: 1px solid {theme.border};
}}

QCheckBox#startupSwitch::indicator:checked, QCheckBox#switch::indicator:checked {{
    background: {theme.accent};
    border: 1px solid {theme.accent};
}}

QCheckBox#startupSwitch::indicator:hover, QCheckBox#switch::indicator:hover {{
    border: 1px solid {theme.accent};
}}

QSlider#volumeSlider::groove:horizontal {{
    background: {theme.ring_track};
    border: 0;
    border-radius: 4px;
    height: 8px;
}}

QSlider#volumeSlider::sub-page:horizontal {{
    background: {theme.accent};
    border: 0;
    border-radius: 4px;
    height: 8px;
}}

QSlider#volumeSlider::handle:horizontal {{
    background: {theme.card};
    border: 2px solid {theme.accent};
    border-radius: 9px;
    height: 18px;
    width: 18px;
    margin: -6px 0;
}}

QSlider#volumeSlider::handle:horizontal:hover {{
    background: {theme.accent_soft};
}}

QFrame#focusControls {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 18px;
}}

QLabel#hintLabel {{
    color: {theme.accent};
    font-size: 14px;
    font-weight: 650;
}}

QLineEdit#taskInput {{
    background: {theme.surface_alt}; color: {theme.text_primary};
    border: 1px solid {theme.border}; border-radius: 12px;
    padding: 0 14px; font-size: 14px;
    selection-background-color: {theme.accent};
}}
QLineEdit#taskInput:focus {{ border: 1px solid {theme.accent}; }}
QLabel#recentLabel {{ color: {theme.text_secondary}; font-size: 12px; }}
QPushButton#recentButton {{
    border: 0; background: {theme.surface_alt}; border-radius: 10px;
    padding: 6px 10px; font-size: 12px; font-weight: 500;
}}
QPushButton#recentButton:hover {{ color: {theme.accent}; background: {theme.accent_soft}; }}
QLabel#sessionLabel {{ color: {theme.text_secondary}; font-size: 19px; font-weight: 600; padding: 4px 10px 8px 10px; }}
QLabel#sessionLabel[level="warn"] {{ color: {theme.warn}; }}
QLabel#sessionLabel[level="urgent"], QLabel#sessionLabel[level="done"] {{ color: {theme.danger}; }}
QFrame#focusControls QPushButton {{ min-height: 32px; font-size: 14px; padding: 6px 4px; border-radius: 12px; }}
QCheckBox {{ color: {theme.text_primary}; font-size: 14px; spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; }}
QMenu {{ background: {theme.surface}; color: {theme.text_primary}; border: 1px solid {theme.border}; padding: 6px; }}
QMenu::item {{ padding: 8px 24px; border-radius: 6px; }}
QMenu::item:selected {{ background: {theme.accent_soft}; }}
QPushButton:focus, QToolButton:focus {{ border: 1px solid {theme.accent}; }}

QFrame#segment {{
    background: {theme.surface_alt};
    border: 1px solid {theme.border};
    border-radius: 14px;
}}
QPushButton#segmentButton {{
    background: transparent; border: 0; border-radius: 10px;
    color: {theme.text_secondary}; font-size: 15px; font-weight: 650; padding: 4px 10px;
}}
QPushButton#segmentButton:hover {{ color: {theme.text_primary}; }}
QPushButton#segmentButton:checked {{
    background: {theme.card}; color: {theme.accent};
    border: 1px solid {theme.border};
}}
QLabel#modeHint {{
    color: {theme.text_secondary}; font-size: 14px;
    background: {theme.surface_alt}; border: 1px dashed {theme.border};
    border-radius: 14px; padding: 12px 16px;
}}
QFrame#stagePanel {{
    background: {theme.surface_alt}; border: 1px solid {theme.border}; border-radius: 16px;
}}
QLabel#stageChip {{
    background: {theme.card}; color: {theme.text_primary};
    border: 1px solid {theme.border}; border-radius: 12px;
    padding: 6px 12px; font-size: 14px; font-weight: 600;
}}
QLabel#stageArrow {{ color: {theme.text_secondary}; font-size: 14px; }}
QPushButton#linkButton {{
    background: {theme.accent_soft}; color: {theme.accent}; border: 0;
    border-radius: 12px; font-size: 14px; padding: 6px 14px;
}}
QPushButton#linkButton:hover {{ background: {theme.accent}; color: white; }}
QLabel#focusSide {{ color: {theme.text_secondary}; font-size: 14px; font-weight: 600; padding: 0 4px; }}

QScrollArea#settingsScroll, QWidget#settingsBody {{ background: transparent; border: 0; }}
QLabel#groupTitle {{
    color: {theme.text_secondary}; font-size: 13px; font-weight: 700;
    padding: 8px 4px 0 4px;
}}
QFrame#settingsGroup {{
    background: {theme.surface_alt}; border: 1px solid {theme.border}; border-radius: 16px;
}}
QFrame#settingsDivider {{ background: {theme.border}; border: 0; max-height: 1px; min-height: 1px; }}
QLabel#rowTitle {{ color: {theme.text_primary}; font-size: 15px; font-weight: 650; }}
QLabel#rowSubtitle {{ color: {theme.text_secondary}; font-size: 12px; }}
QLineEdit#presetInput, QLineEdit#stageName {{
    background: {theme.surface}; color: {theme.text_primary};
    border: 1px solid {theme.border}; border-radius: 12px;
    padding: 6px 12px; font-size: 15px; min-height: 24px;
    selection-background-color: {theme.accent};
}}
QLineEdit#presetInput:focus, QLineEdit#stageName:focus {{ border: 1px solid {theme.accent}; }}
QDialog#stageDialog {{ background: {theme.background}; color: {theme.text_primary}; }}
QSpinBox {{
    background: {theme.surface}; color: {theme.text_primary};
    border: 1px solid {theme.border}; border-radius: 12px;
    padding: 6px 8px; font-size: 15px; min-height: 24px; min-width: 64px;
}}
QSpinBox:focus {{ border: 1px solid {theme.accent}; }}
QToolButton#rowDelete {{
    background: transparent; border: 0; color: {theme.text_secondary};
    font-size: 18px; border-radius: 10px;
}}
QToolButton#rowDelete:hover {{ background: {theme.danger}; color: white; }}
QLabel#shortcutKey {{
    background: {theme.card}; color: {theme.text_primary};
    border: 1px solid {theme.border}; border-bottom: 2px solid {theme.border};
    border-radius: 7px; padding: 2px 8px; font-size: 12px; font-weight: 700;
}}
QLabel#shortcutText {{ color: {theme.text_secondary}; font-size: 13px; }}
QLabel#versionLabel {{ color: {theme.text_secondary}; font-size: 12px; }}
"""
