"""Glossary editor window."""
from PyQt5.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                             QInputDialog, QLabel, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                             QVBoxLayout)


class GlossaryDialog(QDialog):
    """Edits the term list of each game. On Save, self.glossaries and self.selected are updated."""

    def __init__(self, glossaries: dict, selected: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Per-game glossary")
        self.resize(560, 520)
        self.glossaries = {name: dict(t) for name, t in (glossaries or {}).items()}
        self.selected = selected if selected in self.glossaries else ""
        self._loading = False
        self._current = None

        layout = QVBoxLayout(self)
        info = QLabel("Write how character, place, item and skill names should be translated. "
                      "To keep a term untranslated, write the same word or leave the translation empty.")
        info.setWordWrap(True)
        layout.addWidget(info)

        row = QHBoxLayout()
        row.addWidget(QLabel("Game:"))
        self.cmb_game = QComboBox()
        self.cmb_game.currentTextChanged.connect(self._game_changed)
        row.addWidget(self.cmb_game, 1)
        btn_new = QPushButton("+ New game")
        btn_new.clicked.connect(self._new_game)
        btn_delete = QPushButton("Delete game")
        btn_delete.clicked.connect(self._delete_game)
        row.addWidget(btn_new)
        row.addWidget(btn_delete)
        layout.addLayout(row)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Term in the game", "Translation"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        layout.addWidget(self.table, 1)

        row2 = QHBoxLayout()
        btn_add = QPushButton("+ Add term")
        btn_add.clicked.connect(self._add_row)
        btn_remove = QPushButton("Delete selected term")
        btn_remove.clicked.connect(self._remove_rows)
        row2.addWidget(btn_add)
        row2.addWidget(btn_remove)
        row2.addStretch(1)
        layout.addLayout(row2)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._fill_games(self.selected or next(iter(self.glossaries), ""))

    # --- games ---
    def _fill_games(self, to_select):
        self._loading = True
        self.cmb_game.clear()
        self.cmb_game.addItems(sorted(self.glossaries))
        self._loading = False
        self._current = None
        if to_select:
            self.cmb_game.setCurrentText(to_select)
        self._game_changed(self.cmb_game.currentText())

    def _game_changed(self, name):
        if self._loading:
            return
        if self._current is not None and self._current in self.glossaries:
            self.glossaries[self._current] = self._read_table()
        self._current = name or None
        self.table.setRowCount(0)
        for term, translation in sorted(self.glossaries.get(name, {}).items(), key=lambda kv: kv[0].lower()):
            self._add_row(term, translation)
        self.table.setEnabled(bool(name))

    def _new_game(self):
        name, ok = QInputDialog.getText(self, "New game", "Game name:")
        name = name.strip()
        if not ok or not name:
            return
        if self._current in self.glossaries:
            self.glossaries[self._current] = self._read_table()
        self.glossaries.setdefault(name, {})
        self._fill_games(name)

    def _delete_game(self):
        name = self.cmb_game.currentText()
        if not name:
            return
        if QMessageBox.question(self, "Delete game", f"Delete the '{name}' glossary?") != QMessageBox.Yes:
            return
        self.glossaries.pop(name, None)
        self._current = None
        self._fill_games(next(iter(sorted(self.glossaries)), ""))

    # --- terms ---
    def _add_row(self, term="", translation=""):
        if not self.cmb_game.currentText():
            QMessageBox.information(self, "No game", "Add a game first with '+ New game'.")
            return
        i = self.table.rowCount()
        self.table.insertRow(i)
        self.table.setItem(i, 0, QTableWidgetItem(term if isinstance(term, str) else ""))
        self.table.setItem(i, 1, QTableWidgetItem(translation))
        if not term:
            self.table.editItem(self.table.item(i, 0))

    def _remove_rows(self):
        for i in sorted({ix.row() for ix in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(i)

    def _read_table(self):
        terms = {}
        for i in range(self.table.rowCount()):
            t = self.table.item(i, 0)
            tr = self.table.item(i, 1)
            term = t.text().strip() if t else ""
            if term:
                terms[term] = tr.text().strip() if tr else ""
        return terms

    def _save(self):
        if self._current in self.glossaries:
            self.glossaries[self._current] = self._read_table()
        self.selected = self.cmb_game.currentText()
        self.accept()
