"""Native, explicit spending approval dialog for the experimental live pilot."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QFormLayout,QLabel,QDoubleSpinBox,QCheckBox,QDialogButtonBox,QMessageBox
from .regional_approval import approve
from .regional_budget import month

def approval_dialog(root,plan,settings,parent=None):
    dialog=QDialog(parent);dialog.setWindowTitle("Experimental regional generation — spending approval")
    layout=QVBoxLayout(dialog)
    description=QLabel(f"{plan['area_m2']/1e6:.3f} km² · {plan['region_count']} regions · {plan['chunks']:,} chunks.\n"
        "This is a live-data pilot, not a certified production workflow. Confirm your current OS account usage and conservative maximum price per permitted paid request. "
        "Actual requests and provider charges are unknown. Existing request caps still apply; an incomplete or inconsistent region stops export.")
    description.setWordWrap(True);layout.addWidget(description)
    form=QFormLayout();layout.addLayout(form);fields={}
    for key,label,initial in (("baseline_pence","Current month OS usage (£)",0),("ceiling_pence","Confirmed maximum cost per paid attempt (£)",0),("job_cap_pence","Maximum approved generation cost (£)",0),("buffer_pence","Protected monthly reserve (£)",50)):
        box=QDoubleSpinBox(dialog);box.setRange(0,1000);box.setDecimals(2);box.setValue(initial);box.setSingleStep(.01)
        fields[key]=box;form.addRow(label,box)
    consent=QCheckBox("I checked the current OS dashboard and tariff, am authorised for private use and closed other OS clients/app instances.")
    layout.addWidget(consent)
    note=QLabel("The £1,000 allowance and local price ceiling are assumptions you confirm, not account synchronisation. Other clients and billing products are outside this guard. A sampled surface overview is available during verified regional assembly; it is not full-resolution geometry.")
    note.setWordWrap(True);layout.addWidget(note)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Review and approve");layout.addWidget(buttons)
    result={}
    def accept():
        try:
            values={k:round(box.value()*100) for k,box in fields.items()}
            accepted=approve(root,plan,settings,**values,account_month=month(),authorised=consent.isChecked())
            if QMessageBox.question(dialog,"Confirm live acquisition",
                f"Approve up to £{accepted['job_cap_pence']/100:.2f} in locally reserved paid requests?\n"
                f"At most {accepted['paid_attempts_upper_bound']:,} paid attempts under the entered ceiling and current local request caps. "
                "This is not a provider quote or guarantee of sufficient data.")!=QMessageBox.StandardButton.Yes:return
            result.update(accepted);dialog.accept()
        except ValueError as exc:QMessageBox.warning(dialog,"Approval needed",str(exc))
    buttons.accepted.connect(accept);buttons.rejected.connect(dialog.reject)
    return result if dialog.exec()==QDialog.DialogCode.Accepted else None
