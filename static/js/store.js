/* Velvet storefront core: cart drawer, wishlist, formatting, product cards. */
(() => {
  const cfgEl = document.getElementById('nexus-config');
  const CFG = cfgEl ? JSON.parse(cfgEl.textContent) : {currency: 'EGP', freeShip: 1000, shipFee: 60};

  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c =>
    ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const fmt = n => {
    const v = Number(n) || 0;
    const body = v % 1 === 0 ? v.toLocaleString('en-US') : v.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2});
    return `${CFG.currency} ${body}`;
  };

  let toastTimer;
  function toast(msg) {
    let el = $('#toast');
    if (!el) { el = document.createElement('div'); el.id = 'toast'; el.className = 'toast'; document.body.appendChild(el); }
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
  }

  /* --- Storage ---------------------------------------------------------- */
  function read(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw == null ? fallback : JSON.parse(raw);
    } catch (_) { return fallback; }
  }
  function write(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* private mode */ }
  }

  const CART_KEY = 'velvet.cart.v1';
  const WISH_KEY = 'velvet.wish.v1';
  const getCart = () => read(CART_KEY, []);
  const setCart = items => { write(CART_KEY, items); paintBadges(); renderCart(); };
  const wished = id => read(WISH_KEY, []).includes(Number(id));
  function toggleWish(id) {
    const list = read(WISH_KEY, []);
    const i = list.indexOf(Number(id));
    if (i >= 0) list.splice(i, 1); else list.push(Number(id));
    write(WISH_KEY, list);
    paintBadges();
  }

  function addToCart(p, qty, size) {
    const items = getCart();
    const key = id => String(id);
    const existing = items.find(it => key(it.id) === key(p.id) && (it.size || '') === (size || ''));
    if (existing) existing.quantity = Math.min(10, existing.quantity + (qty || 1));
    else items.push({id: p.id, name: p.name, image_url: p.image_url, price: p.price, quantity: Math.min(10, qty || 1), size: size || ''});
    setCart(items);
    toast(`${p.name} added to your bag`);
  }

  /* --- Badges ----------------------------------------------------------- */
  function paintBadges() {
    const count = getCart().reduce((n, it) => n + it.quantity, 0);
    const wishCount = read(WISH_KEY, []).length;
    const paint = (sel, n) => {
      const b = $(sel);
      if (!b) return;
      b.textContent = n > 99 ? '99+' : n;
      b.dataset.n = n;
    };
    paint('#cartBadge', count);
    paint('#wishBadge', wishCount);
  }

  /* --- Cart drawer ------------------------------------------------------ */
  function renderCart() {
    const body = $('#cartBody');
    if (!body) return;
    const items = getCart();
    if (!items.length) {
      body.innerHTML = `<div class="cart-empty"><i class="fas fa-bag-shopping"></i><h3>Your bag is empty</h3><p>Discover the collection and add something beautiful.</p><a class="lux-btn-primary" href="/" style="background:#111">Shop the collection</a></div>`;
      $('#cartFoot').innerHTML = '';
      return;
    }
    const subtotal = items.reduce((n, it) => n + it.price * it.quantity, 0);
    body.innerHTML = items.map((it, i) => `
      <div class="cart-line">
        <img src="${esc(it.image_url)}" alt="${esc(it.name)}" onerror="this.onerror=null;this.src='/static/uploads/boutique.jpg'">
        <div class="cart-line-info">
          <b>${esc(it.name)}</b>
          ${it.size ? `<span class="cart-line-size">Size: ${esc(it.size)}</span>` : ''}
          <span class="cart-line-price">${fmt(it.price)}</span>
          <div class="qty">
            <button type="button" data-dec="${i}" aria-label="Decrease quantity">−</button>
            <span>${it.quantity}</span>
            <button type="button" data-inc="${i}" aria-label="Increase quantity">+</button>
          </div>
        </div>
        <button class="cart-line-remove" data-rm="${i}" type="button" aria-label="Remove ${esc(it.name)}">&times;</button>
      </div>`).join('');
    const shipFree = subtotal >= CFG.freeShip;
    $('#cartFoot').innerHTML = `
      <div class="cart-sum"><span>Subtotal</span><span>${fmt(subtotal)}</span></div>
      <div class="cart-sum muted"><span>Shipping</span><span>${shipFree ? 'Free' : fmt(CFG.shipFee)}</span></div>
      ${!shipFree ? `<div class="cart-note">Add ${fmt(CFG.freeShip - subtotal)} more for free delivery.</div>` : ''}
      <a class="lux-btn-primary btn-block" href="/checkout" style="background:#111">Checkout</a>`;
  }

  function openCart() {
    renderCart();
    $('#drawer')?.classList.add('open');
    $('#shade')?.classList.add('open');
    const d = $('#drawer');
    if (d) d.setAttribute('aria-hidden', 'false');
  }
  function closeCart() {
    $('#drawer')?.classList.remove('open');
    $('#shade')?.classList.remove('open');
    const d = $('#drawer');
    if (d) d.setAttribute('aria-hidden', 'true');
  }

  document.addEventListener('click', e => {
    const t = e.target.closest('[data-rm],[data-inc],[data-dec]');
    if (t) {
      const items = getCart();
      if (t.dataset.rm != null) items.splice(+t.dataset.rm, 1);
      else if (t.dataset.inc != null) items[+t.dataset.inc].quantity = Math.min(10, items[+t.dataset.inc].quantity + 1);
      else if (items[+t.dataset.dec].quantity > 1) items[+t.dataset.dec].quantity -= 1;
      else return;
      setCart(items);
    }
  });

  document.addEventListener('DOMContentLoaded', () => {
    paintBadges();
    $('#openCart')?.addEventListener('click', openCart);
    $('#closeCart')?.addEventListener('click', closeCart);
    $('#shade')?.addEventListener('click', closeCart);
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeCart(); });
  });

  /* --- Product cards ------------------------------------------------------ */
  function cardHTML(p) {
    const out = !p.in_stock;
    const isSale = p.is_sale || (p.compare_at_price && p.compare_at_price > p.price);
    const tag = out
      ? '<span class="lux-card-badge">Sold Out</span>'
      : isSale
      ? `<span class="lux-card-badge sale">Sale · ${fmt(p.price)}</span>`
      : p.is_new
      ? '<span class="lux-card-badge">New</span>'
      : '';

    const mainImg = p.image_url || '/static/uploads/boutique.jpg';
    const altImg = p.image_url_2 || (Array.isArray(p.images) && p.images[1]) || p.hover_image_url || mainImg;
    const sizes = (p.sizes && p.sizes.length ? p.sizes : ['S', 'M', 'L', 'XL'])
      .map(s => `<span>${esc(s)}</span>`).join('');

    return `<article class="lux-card">
      <div class="lux-card-media">
        ${tag}
        <button class="wish" data-wish="${p.id}" type="button" aria-label="Save to favorites">
          <i class="${wished(p.id) ? 'fas' : 'far'} fa-heart"></i>
        </button>
        <a href="/product/${p.id}" aria-label="${esc(p.name)}">
          <img class="img-main" src="${esc(mainImg)}" alt="${esc(p.name)}" loading="lazy" onerror="this.onerror=null;this.src='/static/uploads/boutique.jpg'">
          <img class="img-alt" src="${esc(altImg)}" alt="${esc(p.name)} alternate view" loading="lazy" onerror="this.onerror=null;this.src='${esc(mainImg)}'">
        </a>
        <button class="lux-quick-add" data-add="${p.id}" type="button" ${out ? 'disabled' : ''}>
          ${out ? 'Sold Out' : '+ Quick Add'}
        </button>
      </div>
      <a href="/product/${p.id}" class="lux-card-info">
        <div class="lux-card-meta">
          <span class="lux-card-title">${esc(p.name)}</span>
          <span class="lux-card-price">${isSale ? `<s>${fmt(p.compare_at_price)}</s> ` : ''}${fmt(p.price)}</span>
        </div>
        <div style="font-size:12px;color:#666">${esc(p.category || '')} ${p.section ? '· ' + esc(p.section) : ''}</div>
        <div class="lux-sizes">${sizes}</div>
      </a>
    </article>`;
  }

  function bindCards(grid, products) {
    if (!grid) return;
    const byId = new Map(products.map(p => [String(p.id), p]));
    grid.addEventListener('click', e => {
      const add = e.target.closest('[data-add]');
      if (add) {
        const p = byId.get(add.dataset.add);
        if (!p) return;
        const sizes = (p.sizes && p.sizes.length ? p.sizes : ['S', 'M', 'L', 'XL']);
        addToCart(p, 1, sizes.length === 1 ? sizes[0] : '');
        openCart();
        return;
      }
      const w = e.target.closest('[data-wish]');
      if (w) {
        const p = byId.get(w.dataset.wish);
        if (!p) return;
        const on = !wished(p.id);
        toggleWish(p.id);
        w.querySelector('i').className = (on ? 'fas' : 'far') + ' fa-heart';
        toast(on ? 'Saved to favorites' : 'Removed from favorites');
      }
    });
  }

  window.Store = {$, esc, fmt, toast, read, getCart, setCart, addToCart, wished, toggleWish,
                  openCart, closeCart, cardHTML, bindCards};
})();
