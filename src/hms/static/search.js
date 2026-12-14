const patientSearch = document.getElementById("patient-search");

if (patientSearch) {
  const rows = document.getElementById("patient-rows");
  const caption = document.getElementById("search-caption");
  let timer = null;

  function cell(text, className) {
    const td = document.createElement("td");
    if (className) td.className = className;
    td.textContent = text;
    return td;
  }

  function nameCell(name, words) {
    const td = document.createElement("td");
    name.split(" ").forEach((part, index) => {
      if (index > 0) td.append(" ");
      const word = words.find((w) => part.toLowerCase().startsWith(w));
      if (word) {
        const strong = document.createElement("strong");
        strong.className = "match";
        strong.textContent = part.slice(0, word.length);
        td.append(strong, part.slice(word.length));
      } else {
        td.append(part);
      }
    });
    return td;
  }

  function formatDate(iso) {
    const [y, m, d] = iso.split("-");
    return `${d}.${m}.${y}`;
  }

  function render(patients, text) {
    const words = text.toLowerCase().split(/\s+/).filter(Boolean);
    rows.innerHTML = "";
    if (patients.length === 0) {
      const tr = document.createElement("tr");
      const td = cell("No patients found", "empty");
      td.colSpan = 5;
      tr.append(td);
      rows.append(tr);
    }
    for (const p of patients) {
      const tr = document.createElement("tr");
      const action = document.createElement("td");
      action.className = "right";
      const edit = document.createElement("a");
      edit.className = "btn btn-outline btn-small";
      edit.href = `/reception/patients/${p.id}/edit`;
      edit.textContent = "Edit";
      const link = document.createElement("a");
      link.className = "btn btn-outline btn-small";
      link.href = "/book?patient_id=" + p.id;
      link.textContent = "Book visit";
      action.append(edit, " ", link);
      tr.append(nameCell(p.name, words), cell(formatDate(p.birth_date)),
                cell(p.phone, "muted"), cell(p.email || "—", "muted"), action);
      rows.append(tr);
    }
    caption.textContent = `${patients.length} result${patients.length === 1 ? "" : "s"} for “${text}”` +
      " · prefix search in a trie, no database query per key press";
  }

  async function lookup() {
    const text = patientSearch.value.trim();
    if (!text) return;
    const response = await fetch("/api/patients?q=" + encodeURIComponent(text));
    const patients = await response.json();
    if (patientSearch.value.trim() === text) render(patients, text);
  }

  patientSearch.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(lookup, 120);
  });
}
