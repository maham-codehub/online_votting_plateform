document.addEventListener('DOMContentLoaded', () => {
  const search = document.getElementById('pollSearch');
  const filter = document.getElementById('statusFilter');
  const items = [...document.querySelectorAll('.poll-item')];
  const empty = document.getElementById('noPolls');
  function applyFilters() {
    if (!search || !filter) return;
    const term = search.value.toLowerCase().trim();
    let shown = 0;
    items.forEach(item => {
      const match = item.dataset.title.includes(term) &&
        (filter.value === 'all' || item.dataset.status === filter.value);
      item.classList.toggle('d-none', !match);
      if (match) shown++;
    });
    empty?.classList.toggle('d-none', shown !== 0);
  }
  search?.addEventListener('input', applyFilters);
  filter?.addEventListener('change', applyFilters);

  const list = document.getElementById('optionList');
  document.getElementById('addOption')?.addEventListener('click', () => {
    const count = list.querySelectorAll('input').length + 1;
    const row = document.createElement('div');
    row.className = 'input-group mb-2 option-input';
    row.innerHTML = `<input class="form-control" name="options" required placeholder="Option ${count}"><button class="btn btn-outline-secondary remove-option" type="button"><i class="bi bi-x-lg"></i></button>`;
    list.appendChild(row);
    row.querySelector('input').focus();
  });
  list?.addEventListener('click', e => {
    const button = e.target.closest('.remove-option');
    if (button && list.querySelectorAll('.option-input').length > 2) button.closest('.option-input').remove();
  });
});