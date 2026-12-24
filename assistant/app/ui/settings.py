from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLineEdit,
                               QListWidget, QMessageBox, QPlainTextEdit, QPushButton)
from ..actions import contacts


def manage(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Planet · Contacts")
    layout = QFormLayout(dialog)
    listing = QListWidget()
    layout.addRow(listing)
    fields = [QLineEdit() for _ in range(4)]
    fields[0].setPlaceholderText("Use Me for your own WhatsApp")
    fields[3].setPlaceholderText("+91… with country code")
    for caption, field in zip(("Nickname", "Full name", "Email", "WhatsApp"), fields):
        layout.addRow(caption, field)
    save = QPushButton("Save contact")
    layout.addRow(save)
    rows = []

    def refresh():
        rows[:] = [(*r, contacts.phone_for(r[0]) or "") for r in contacts.all_contacts()]
        listing.clear()
        listing.addItems([" · ".join(row) for row in rows])
        for field in fields:
            field.clear()

    def select(index):
        if index >= 0:
            for field, value in zip(fields, rows[index]):
                field.setText(value)

    def submit():
        try:
            values = [field.text().strip() for field in fields]
            if any(row[0] == values[0].casefold() and list(row[2:]) != values[2:] for row in rows):
                if QMessageBox.question(dialog, "Planet", "Update this contact's details?") != QMessageBox.Yes:
                    return
            contacts.save(*values)
            refresh()
        except ValueError as error:
            QMessageBox.warning(dialog, "Planet", str(error))
        except Exception:
            QMessageBox.warning(dialog, "Planet", "Couldn't save contact.")

    listing.currentRowChanged.connect(select)
    save.clicked.connect(submit)
    refresh()
    dialog.resize(470, 320)
    dialog.exec()


def edit(parent, draft):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Edit local draft")
    layout = QFormLayout(dialog)
    subject = QLineEdit(draft["subject"])
    body = QPlainTextEdit()
    body.setPlainText(draft["body"])
    layout.addRow("Subject", subject)
    layout.addRow("Message", body)
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addRow(buttons)
    dialog.resize(480, 360)
    if dialog.exec():
        values = subject.text().strip(), body.toPlainText().strip()
        if all(0 < len(v) <= 4000 for v in values):
            draft["subject"], draft["body"] = values
            return True
        QMessageBox.warning(parent, "Planet", "Use 1–4000 characters in each field. Draft unchanged.")
    return False
