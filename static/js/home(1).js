(() => {
  const {$, esc, fmt, cardHTML, bindCards, wished} = Store;
  const params = new URLSearchParams(location.search);
  const state = {
    products: [],
    q: params.get('q') || '',
    cat: params.get('cat') || '',
    section: params.get('section') || '',
    sale: params.get('sale') === '1',
    size: '',
    color: '',
    max: Infinity,
    sort: params.get('sort') || 'featured',
    wishlist: params.get('wishlist') === '1'
  };

  async function init() {
    try {
      const r = await fetch('/api/products');
      if (!r.ok) throw 0;
      state.products = await r.json();
    } catch (_) {
      $('#productsGrid').innerHTML = '<div class="empty"><h3>Unable to load collection</h3><p>Please refresh the page.</p></div>';
      return;
    }

    const maxP = Math.ceil(Math.max(...state.products.map(p => p.price), 500) / 100) * 100;
    const range = $('#priceRange');
    if (range) { range.max = maxP; range.value = maxP; state.max = maxP; }

    if ($('#searchInput')) $('#searchInput').value = state.q;
    if ($('#sortSelect')) $('#sortSelect').value = state.sort;

    buildCategories();
    bind();
    render();
  }

  function buildCategories() {
    const cats = [...new Set(state.products.map(p => p.category).filter(Boolean))].sort();
    const opts = '<option value="">All Categories</option>' + cats.map(c => `<option value="${esc(c)}" ${c === state.cat ? 'selected' : ''}>${esc(c)}</option>`).join('');
    if ($('#catSelect')) $('#catSelect').innerHTML = opts;
    if ($('#catSelectInline')) $('#catSelectInline').innerHTML = opts;
  }

  function filtered() {
    const t = state.q.trim().toLowerCase();
    let list = state.products.filter(p => {
      if (state.wishlist && !wished(p.id)) return false;
      if (state.section && (p.section || '').toLowerCase() !== state.section.toLowerCase()) return false;
      if (state.sale && !(p.is_sale || (p.compare_at_price && p.compare_at_price > p.price))) return false;
      if (state.cat && p.category !== state.cat) return false;
      if (p.price > state.max) return false;

      const specsText = [p.name, p.category, p.brand, p.short_specs, JSON.stringify(p.full_specs || {})].join(' ').toLowerCase();
      if (state.size) {
        const sizes = Array.isArray(p.sizes) ? p.sizes.map(s => s.toUpperCase()) : ['S', 'M', 'L', 'XL'];
        if (!sizes.includes(state.size)) return false;
      }
      if (state.color && !specsText.includes(state.color.toLowerCase())) return false;
      if (t && !t.split(/\s+/).every(w => specsText.includes(w))) return false;
      return true;
    });

    if (state.sort === 'price-asc') list.sort((a, b) => a.price - b.price);
    else if (state.sort === 'price-desc') list.sort((a, b) => b.price - a.price);
    else if (state.sort === 'new') list.sort((a, b) => (b.is_new || 0) - (a.is_new || 0));
    else if (state.sort === 'best') list.sort((a, b) => (b.is_bestseller || 0) - (a.is_bestseller || 0));
    return list;
  }

  function render() {
    const list = filtered();
    const grid = $('#productsGrid');
    $('#resultCount').textContent = `${list.length} piece${list.length === 1 ? '' : 's'}`;
    $('#priceLabel').textContent = fmt(state.max);

    const title = state.wishlist ? 'Saved Favorites'
      : state.sale ? 'Archive Sale'
      : state.section ? `${state.section}'s Collection`
      : state.cat || (state.q ? `Search: “${state.q}”` : 'Curated Collection');
    $('#listTitle').textContent = title;

    document.querySelectorAll('[data-filter-sec]').forEach(b => b.classList.toggle('on', !state.sale && b.dataset.filterSec === state.section));
    document.querySelectorAll('[data-filter-sale]').forEach(b => b.classList.toggle('on', state.sale));
    document.querySelectorAll('[data-filter-size]').forEach(b => b.classList.toggle('on', b.dataset.filterSize === state.size));
    document.querySelectorAll('[data-filter-color]').forEach(b => b.classList.toggle('on', b.dataset.filterColor === state.color));
    document.querySelectorAll('#mainNav [data-sec]').forEach(a => {
      const active = state.sale ? a.dataset.sec === 'Sale' : a.dataset.sec.toLowerCase() === state.section.toLowerCase();
      a.classList.toggle('active', active);
    });

    if (!list.length) {
      grid.innerHTML = `<div class="empty" style="grid-column:1/-1;padding:60px 20px">
        <h3>No pieces match your current filters</h3>
        <p style="margin:8px 0 18px;color:#666">Try adjusting size, color, or price range.</p>
        <button class="lux-btn-primary" style="background:#111;color:#fff" id="clearFilters" type="button">Reset All Filters</button>
      </div>`;
      $('#clearFilters').onclick = reset;
      return;
    }

    grid.innerHTML = list.map(cardHTML).join('');
    bindCards(grid, state.products);
  }

  function reset() {
    Object.assign(state, {q: '', cat: '', section: '', sale: false, size: '', color: '', wishlist: false, sort: 'featured', max: +$('#priceRange').max});
    if ($('#searchInput')) $('#searchInput').value = '';
    if ($('#catSelect')) $('#catSelect').value = '';
    if ($('#catSelectInline')) $('#catSelectInline').value = '';
    if ($('#priceRange')) $('#priceRange').value = state.max;
    render();
  }

  function bind() {
    $('#searchForm')?.addEventListener('submit', e => {
      e.preventDefault();
      state.q = $('#searchInput').value;
      state.wishlist = false;
      render();
      $('#shop').scrollIntoView({behavior: 'smooth'});
    });
    $('#searchInput')?.addEventListener('input', e => { state.q = e.target.value; render(); });
    $('#catSelect')?.addEventListener('change', e => { state.cat = e.target.value; if ($('#catSelectInline')) $('#catSelectInline').value = state.cat; render(); });
    $('#catSelectInline')?.addEventListener('change', e => { state.cat = e.target.value; if ($('#catSelect')) $('#catSelect').value = state.cat; render(); });
    $('#sortSelect')?.addEventListener('change', e => { state.sort = e.target.value; render(); });
    $('#priceRange')?.addEventListener('input', e => { state.max = +e.target.value; render(); });

    document.querySelectorAll('[data-filter-sec]').forEach(b => b.addEventListener('click', () => {
      state.sale = false;
      state.wishlist = false;
      state.section = b.dataset.filterSec;
      render();
    }));

    document.querySelectorAll('[data-filter-sale]').forEach(b => b.addEventListener('click', () => {
      state.sale = !state.sale;
      state.section = '';
      state.wishlist = false;
      render();
    }));

    document.querySelectorAll('[data-filter-size]').forEach(b => b.addEventListener('click', () => {
      state.size = state.size === b.dataset.filterSize ? '' : b.dataset.filterSize;
      render();
    }));

    document.querySelectorAll('[data-filter-color]').forEach(b => b.addEventListener('click', () => {
      state.color = state.color === b.dataset.filterColor ? '' : b.dataset.filterColor;
      render();
    }));
  }

  init();
})();
