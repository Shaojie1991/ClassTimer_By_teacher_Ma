"""Editor for classroom stage flows, e.g. think 3 min → discuss 5 min → share 2 min."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .config import MAX_STAGES

STAGE_TEMPLATES = (
    ("思考 · 讨论 · 分享", (("独立思考", 180), ("小组讨论", 300), ("展示分享", 120))),
    ("读题 · 作答 · 订正", (("读题审题", 120), ("独立作答", 480), ("讲评订正", 300))),
    ("实验课", (("实验准备", 180), ("动手实验", 720), ("整理汇报", 300))),
    ("背诵 · 默写 · 互查", (("自由背诵", 300), ("默写", 300), ("同桌互查", 120))),
    ("番茄专注", (("专注", 1500), ("休息", 300))),
)


def format_stage_time(seconds: int) -> str:
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    return f"{minutes:02d}:{seconds:02d}"


class _StageRow(QWidget):
    def __init__(self, name: str, seconds: int, on_delete) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.index_label = QLabel()
        self.index_label.setObjectName("rowSubtitle")
        self.index_label.setFixedWidth(22)
        self.index_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.name_input = QLineEdit(name)
        self.name_input.setObjectName("stageName")
        self.name_input.setMaxLength(12)
        self.name_input.setPlaceholderText("环节名称")
        minutes, secs = divmod(max(0, int(seconds)), 60)
        self.minutes = QSpinBox()
        self.minutes.setRange(0, 999)
        self.minutes.setSuffix(" 分")
        self.minutes.setValue(minutes)
        self.seconds = QSpinBox()
        self.seconds.setRange(0, 59)
        self.seconds.setSuffix(" 秒")
        self.seconds.setSingleStep(5)
        self.seconds.setValue(secs)
        for spin in (self.minutes, self.seconds):
            # Rounded spin boxes render broken arrow buttons; wheel and typing remain.
            spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            spin.setToolTip("滚动鼠标滚轮或直接输入")
        self.delete_button = QToolButton()
        self.delete_button.setObjectName("rowDelete")
        self.delete_button.setText("×")
        self.delete_button.setToolTip("删除这个环节")
        self.delete_button.setFixedSize(34, 34)
        self.delete_button.clicked.connect(lambda: on_delete(self))
        layout.addWidget(self.index_label)
        layout.addWidget(self.name_input, 1)
        layout.addWidget(self.minutes)
        layout.addWidget(self.seconds)
        layout.addWidget(self.delete_button)

    def stage(self, index: int) -> dict:
        name = self.name_input.text().strip() or f"环节 {index + 1}"
        return {"name": name[:12], "seconds": self.minutes.value() * 60 + self.seconds.value()}


class StageEditorDialog(QDialog):
    def __init__(self, stages: list[dict], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("stageDialog")
        self.setWindowTitle("编辑分段流程")
        self.setModal(True)
        self.setMinimumWidth(560)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self._rows: list[_StageRow] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)
        title = QLabel("分段流程")
        title.setObjectName("settingsTitle")
        subtitle = QLabel("按顺序自动衔接，每个环节结束时响一声提示铃。最多 8 个环节。")
        subtitle.setObjectName("settingsSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        template_row = QHBoxLayout()
        template_label = QLabel("套用模板")
        template_label.setObjectName("rowTitle")
        self.template_combo = QComboBox()
        self.template_combo.addItem("选择一个常用流程…", None)
        for label, template in STAGE_TEMPLATES:
            self.template_combo.addItem(label, template)
        self.template_combo.activated.connect(self._apply_template)
        template_row.addWidget(template_label)
        template_row.addWidget(self.template_combo, 1)
        layout.addLayout(template_row)

        self.rows_frame = QFrame()
        self.rows_frame.setObjectName("settingsGroup")
        self.rows_layout = QVBoxLayout(self.rows_frame)
        self.rows_layout.setContentsMargins(14, 14, 14, 14)
        self.rows_layout.setSpacing(8)
        layout.addWidget(self.rows_frame)

        tools = QHBoxLayout()
        self.add_button = QPushButton("＋ 添加环节")
        self.add_button.setObjectName("linkButton")
        self.add_button.clicked.connect(lambda: self._add_row("", 180))
        self.total_label = QLabel()
        self.total_label.setObjectName("rowSubtitle")
        tools.addWidget(self.add_button)
        tools.addStretch(1)
        tools.addWidget(self.total_label)
        layout.addLayout(tools)

        self.error_label = QLabel("")
        self.error_label.setObjectName("hintLabel")
        self.error_label.hide()
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setFixedSize(96, 42)
        cancel.clicked.connect(self.reject)
        save = QPushButton("保存")
        save.setObjectName("settingsCloseButton")
        save.setFixedSize(120, 42)
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

        for stage in stages:
            self._add_row(stage["name"], stage["seconds"])
        self._refresh()

    def _add_row(self, name: str, seconds: int) -> None:
        if len(self._rows) >= MAX_STAGES:
            return
        row = _StageRow(name, seconds, self._delete_row)
        row.minutes.valueChanged.connect(self._refresh)
        row.seconds.valueChanged.connect(self._refresh)
        self._rows.append(row)
        self.rows_layout.addWidget(row)
        self._refresh()
        if not name:
            row.name_input.setFocus()

    def _delete_row(self, row: _StageRow) -> None:
        if len(self._rows) <= 1:
            return
        self._rows.remove(row)
        row.hide()
        row.deleteLater()
        self._refresh()

    def _apply_template(self, index: int) -> None:
        template = self.template_combo.itemData(index)
        if not template:
            return
        for row in list(self._rows):
            row.hide()
            row.deleteLater()
        self._rows.clear()
        for name, seconds in template:
            self._add_row(name, seconds)
        self.template_combo.setCurrentIndex(0)

    def _refresh(self) -> None:
        for index, row in enumerate(self._rows):
            row.index_label.setText(str(index + 1))
            row.delete_button.setEnabled(len(self._rows) > 1)
        total = sum(row.minutes.value() * 60 + row.seconds.value() for row in self._rows)
        self.total_label.setText(f"共 {len(self._rows)} 个环节 · 合计 {format_stage_time(total)}")
        self.add_button.setEnabled(len(self._rows) < MAX_STAGES)
        self.adjustSize()

    def stages(self) -> list[dict]:
        return [row.stage(index) for index, row in enumerate(self._rows)]

    def _save(self) -> None:
        if any(stage["seconds"] <= 0 for stage in self.stages()):
            self.error_label.setText("每个环节的时长都需要大于 0")
            self.error_label.show()
            return
        self.accept()
