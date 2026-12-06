const medSearch = document.getElementById("med-search");

if (medSearch) {
  const results = document.getElementById("med-results");
  const rows = document.getElementById("med-rows");
  const emptyNote = document.getElementById("med-empty");
  const table = document.getElementById("med-table");
  const DOSAGE = {
    tablet: "1 tablet 2x a day",
    capsule: "1 capsule 2x a day",
    syrup: "5 ml 3x a day",
    drops: "5 drops once a day",
    inhaler: "2 puffs when needed",
    injection: "1 injection once a day",
    gel: "apply 2x a day",
    cream: "apply a thin layer 2x a day",
  };
  let found = [];
  let timer = null;

  function refreshEmpty() {
    const hasRows = rows.children.length > 0;
    emptyNote.hidden = hasRows;
    table.hidden = !hasRows;
  }

  function hideResults() {
    results.hidden = true;
  }

  function addMedicine(medicine) {
    const existing = rows.querySelector(`input[name="medicine_id"][value="${medicine.id}"]`);
    if (existing) {
      existing.closest("tr").classList.add("flash-row");
      setTimeout(() => existing.closest("tr").classList.remove("flash-row"), 800);
    } else {
      const tr = document.createElement("tr");

      const nameCell = document.createElement("td");
      const hidden = document.createElement("input");
      hidden.type = "hidden";
      hidden.name = "medicine_id";
      hidden.value = medicine.id;
      const form = document.createElement("span");
      form.className = "muted small";
      form.textContent = " " + medicine.form;
      nameCell.append(hidden, medicine.name, form);

      const dosageCell = document.createElement("td");
      const dosage = document.createElement("input");
      dosage.className = "input";
      dosage.name = "dosage";
      dosage.required = true;
      dosage.maxLength = 60;
      dosage.value = DOSAGE[medicine.form] || "";
      dosageCell.append(dosage);

      const daysCell = document.createElement("td");
      const days = document.createElement("input");
      days.className = "input";
      days.name = "days";
      days.type = "number";
      days.min = 1;
      days.max = 365;
      days.required = true;
      days.value = 7;
      daysCell.append(days);

      const removeCell = document.createElement("td");
      removeCell.className = "right";
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "link-btn";
      remove.textContent = "Remove";
      remove.addEventListener("click", () => {
        tr.remove();
        refreshEmpty();
      });
      removeCell.append(remove);

      tr.append(nameCell, dosageCell, daysCell, removeCell);
      rows.append(tr);
    }
    medSearch.value = "";
    hideResults();
    refreshEmpty();
  }

  function showResults(prefix) {
    results.innerHTML = "";
    if (found.length === 0) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = "No medicine starts with “" + prefix + "”";
      results.append(li);
    }
    for (const medicine of found) {
      const li = document.createElement("li");
      const match = document.createElement("strong");
      match.textContent = medicine.name.slice(0, prefix.length);
      const info = document.createElement("span");
      info.className = "muted small";
      info.textContent = ` · ${medicine.form} · ${medicine.stock} in stock`;
      li.append(match, medicine.name.slice(prefix.length), info);
      li.addEventListener("mousedown", (event) => {
        event.preventDefault();
        addMedicine(medicine);
      });
      results.append(li);
    }
    results.hidden = false;
  }

  async function lookup() {
    const prefix = medSearch.value.trim();
    if (!prefix) {
      found = [];
      hideResults();
      return;
    }
    const response = await fetch("/api/medicines?q=" + encodeURIComponent(prefix));
    found = await response.json();
    if (medSearch.value.trim() === prefix) showResults(prefix);
  }

  medSearch.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(lookup, 100);
  });

  medSearch.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      if (found.length > 0 && !results.hidden) addMedicine(found[0]);
    }
    if (event.key === "Escape") hideResults();
  });

  medSearch.addEventListener("blur", hideResults);
  refreshEmpty();
}
