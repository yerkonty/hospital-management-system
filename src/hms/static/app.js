// A POST form is sent only once: a double click or Enter + click would
// otherwise send it twice (for example, book the same visit twice).
function lockForm(form, submitter) {
  if (form.dataset.sending) return false;
  form.dataset.sending = "1";
  // a disabled button is left out of the form data, so keep the pressed
  // button's value (Receive or Use) in a hidden field
  form.querySelector("input[data-submitter]")?.remove();
  if (submitter && submitter.name) {
    const keep = document.createElement("input");
    keep.type = "hidden";
    keep.name = submitter.name;
    keep.value = submitter.value;
    keep.dataset.submitter = "";
    form.append(keep);
  }
  form.querySelectorAll("button[type=submit], button:not([type])").forEach((button) => {
    button.disabled = true;
  });
  return true;
}

const confirmDialog = document.getElementById("confirm-dialog");
const title = document.getElementById("confirm-title");
const text = document.getElementById("confirm-text");
const yesButton = document.getElementById("confirm-yes");
const noButton = document.getElementById("confirm-no");
let pendingForm = null;
let pendingSubmitter = null;

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form.method.toLowerCase() !== "post") return;

  if (form.dataset.confirm) {
    event.preventDefault();
    pendingForm = form;
    pendingSubmitter = event.submitter;
    title.textContent = form.dataset.confirmTitle || "Are you sure?";
    text.textContent = form.dataset.confirm;
    yesButton.textContent = form.dataset.confirmOk || "Confirm";
    noButton.textContent = form.dataset.confirmCancel || "No";
    confirmDialog.showModal();
    noButton.focus();
    return;
  }

  if (!lockForm(form, event.submitter)) event.preventDefault();
});

yesButton.addEventListener("click", () => {
  confirmDialog.close();
  if (pendingForm && lockForm(pendingForm, pendingSubmitter)) pendingForm.submit();
});

noButton.addEventListener("click", () => confirmDialog.close());

confirmDialog.addEventListener("click", (event) => {
  if (event.target === confirmDialog) confirmDialog.close();
});

// the back/forward cache can restore a page with its buttons still disabled
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[data-sending]").forEach((form) => {
    delete form.dataset.sending;
    form.querySelectorAll("button").forEach((button) => { button.disabled = false; });
  });
});

document.querySelectorAll("input[data-filter]").forEach((input) => {
  const table = document.querySelector(input.dataset.filter);
  if (!table) return;
  input.addEventListener("keydown", (event) => { if (event.key === "Enter") event.preventDefault(); });
  input.addEventListener("input", () => {
    const needle = input.value.trim().toLowerCase();
    for (const row of table.tBodies[0].rows) {
      if (row.querySelector("td.empty")) continue;
      row.hidden = needle !== "" && !row.textContent.toLowerCase().includes(needle);
    }
  });
});

// the room list follows the chosen department: rooms of other departments are hidden
document.querySelectorAll("select[data-department-from]").forEach((rooms) => {
  const department = document.querySelector(rooms.dataset.departmentFrom);
  const sync = () => {
    for (const option of rooms.options) {
      if (!option.dataset.department) continue;
      option.hidden = option.dataset.department !== department.value;
      if (option.hidden && option.selected) rooms.value = "";
    }
  };
  department.addEventListener("change", sync);
  sync();
});
