function filterTable(input, tableId) {
  const query = input.value.toLowerCase();
  document.querySelectorAll(`#${tableId} tbody tr`).forEach(row => {
    row.style.display = row.innerText.toLowerCase().includes(query) ? "" : "none";
  });
}
function resetForm(formId) {
  const form = document.getElementById(formId);
  if (form) form.reset();
  if (form && form.elements.id) form.elements.id.value = "";
}
