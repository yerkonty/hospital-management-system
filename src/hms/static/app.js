const confirmDialog = document.getElementById("confirm-dialog");

if (confirmDialog) {
  const title = document.getElementById("confirm-title");
  const text = document.getElementById("confirm-text");
  const yesButton = document.getElementById("confirm-yes");
  const noButton = document.getElementById("confirm-no");
  let pendingForm = null;

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!form.dataset.confirm) return;
    event.preventDefault();
    pendingForm = form;
    title.textContent = form.dataset.confirmTitle || "Are you sure?";
    text.textContent = form.dataset.confirm;
    yesButton.textContent = form.dataset.confirmOk || "Confirm";
    noButton.textContent = form.dataset.confirmCancel || "No";
    confirmDialog.showModal();
    noButton.focus();
  });

  yesButton.addEventListener("click", () => {
    confirmDialog.close();
    if (pendingForm) pendingForm.submit();
  });

  noButton.addEventListener("click", () => confirmDialog.close());

  confirmDialog.addEventListener("click", (event) => {
    if (event.target === confirmDialog) confirmDialog.close();
  });
}
