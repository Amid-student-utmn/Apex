// Полная подпись под коротким полем, если длинное имя или дата не помещаются.
for (const select of document.querySelectorAll("select")) {
  const note = document.createElement("small");
  note.className = "hint choice";
  note.setAttribute("aria-hidden", "true");
  select.after(note);
  function showChoice() {
    const text = select.selectedOptions[0]?.text || "";
    select.title = text;
    note.hidden = !select.value || text.length < 25;
    note.classList.toggle("long", text.length > 52);
    note.textContent = text;
  }
  showChoice();
  select.addEventListener("change", showChoice);
}

const currentHeat = document.querySelector(".heat[aria-current]");
if (currentHeat && matchMedia("(max-width: 980px)").matches) {
  currentHeat.scrollIntoView({block: "nearest", inline: "center"});
}

// Сервер сохраняет значения и связывает ошибки с полями через aria-describedby.
const editor = document.querySelector("[data-editor]");
if (editor) {
  const firstError = editor.querySelector("[aria-invalid=true]");
  firstError?.focus();

  const values = () => new URLSearchParams(new FormData(editor)).toString();
  const initial = values();
  let sending = false;
  editor.addEventListener("submit", () => { sending = true; });
  window.addEventListener("pageshow", () => { sending = false; });
  window.addEventListener("beforeunload", (event) => {
    if (!sending && (firstError || initial !== values())) {
      event.preventDefault();
      event.returnValue = "";
    }
  });
}

// Без JavaScript страница подтверждения остаётся обычной формой с кнопкой отмены.
const dialog = document.querySelector("dialog.confirm");
if (dialog?.showModal) {
  dialog.close();
  dialog.showModal();
  const cancel = dialog.querySelector("[data-cancel]");
  cancel.focus();
  dialog.addEventListener("cancel", (event) => {
    event.preventDefault();
    cancel.click();
  });
}

const submit = document.querySelector("button[data-busy]");
if (submit) {
  const caption = submit.innerHTML;
  submit.form.addEventListener("submit", () => {
    submit.disabled = true;
    submit.setAttribute("aria-busy", "true");
    submit.textContent = submit.dataset.busy;
  });
  window.addEventListener("pageshow", () => {
    submit.disabled = false;
    submit.removeAttribute("aria-busy");
    submit.innerHTML = caption;
  });
}
