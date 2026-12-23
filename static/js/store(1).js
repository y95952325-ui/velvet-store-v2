/* Storefront core: cart, wishlist, drawer, toast, product cards. Loaded on every page. */
const Store = (() => {
  const $ = (s, r = document) => r.querySelector(s);
  const CFG = (() => { try { return JSON.parse(document.getElementById('nexus-config').textContent); } catch (_) { return {}; } })();
  const CUR = CFG.currency || '';
  const CART_KEY = 'nexus.cart.v2', WISH_KEY = 'nexus.wish.v2';

  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const fmt = n => CUR + Number(n || 0).toLocaleString(undefined, {minimumFractionDigits: 0, maximumFractionDigits: 2});

  function read(key, fallback) {
    try { const v = JSON.parse(localStorage.getItem(key)); return v ?? fallback; } catch (_) { return fallback; }
  }
  function write(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) {} }

  let toastTimer;
  function toast(msg) {
    const t = $('#toast'); if (!t) return;
    t.textContent = msg; t.classList.add('show');
    clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), 2400);
  }

  /* ---------- wishlist ---------- */
  const getWish = () => { const w = read(WISH_KEY, []); return Array.isArray(w) ? w : []; };
  const wished = id => getWish().includes(+id);
  function toggleWish(id) {
    id = +id; const w = getWish(), i = w.indexOf(id);
    if (i >= 0) w.splice(i, 1); else w.push(id);
    write(WISH_KEY, w); paintBadges(); return i < 0;
  }

  /* ---------- cart ---------- */
  function getCart() {
    const c = read(CART_KEY, []);
    return Array.isArray(c) ? c.filter(i => i && +i.id > 0 && +i.quantity > 0) : [];
  }
  function setCart(items) { write(CART_KEY, items); paintBadges(); renderCart(); }

  function addToCart(p, qty = 1, size = '') {
    const cart = getCart(), max = Math.max(1, Math.min(10, +p.stock || 10));
    const sizes = Array.isArray(p.sizes) ? p.sizes : [];
    const chosen = size || (sizes[0] || '');
    const line = cart.find(i => +i.id === +p.id);
    if (line) {
      if (line.quantity + qty > max) { toast(`Maximum available: ${max}`); line.quantity = max; }
      else { line.quantity += qty; toast('Added to your bag'); }
      if (size) line.size = size;
    } else {
      cart.push({id: +p.id, name: p.name, price: +p.price, image_url: p.image_url, quantity: Math.min(qty, max), max, size: chosen, sizes});
      toast('Added to your bag');
    }
    setCart(cart);
  }

  function paintBadges() {
    const n = getCart().reduce((s, i) => s + i.quantity, 0), w = getWish().length;
    const cb = $('#cartBadge'), wb = $('#wishBadge');
    if (cb) { cb.dataset.n = n; cb.textContent = n || ''; }
    if (wb) { wb.dataset.n = w; wb.textContent = w || ''; }
  }

  function renderCart() {
    const body = $('#cartBody'), foot = $('#cartFoot'); if (!body || !foot) return;
    const cart = getCart();
    if (!cart.length) {
      body.innerHTML = '<div class="empty" style="padding:50px 10px"><i class="fas fa-bag-shopping" style="font-size:34px;margin-bottom:12px"></i><p>Your bag is empty.</p></div>';
      foot.innerHTML = ''; return;
    }
    const sub = cart.reduce((s, i) => s + i.price * i.quantity, 0);
    const free = +CFG.freeShip || 0, fee = +CFG.shipFee || 0;
    body.innerHTML = cart.map(i => `<div class="line" data-id="${i.id}">
      <img src="${esc(i.image_url)}" alt="" onerror="this.onerror=null;this.src='/static/uploads/boutique.jpg'">
      <div><b>${esc(i.name)}</b>
        <div class="meta">${fmt(i.price)}${i.sizes && i.sizes.length > 1
          ? ` · <select data-size="${i.id}" aria-label="Size">${i.sizes.map(s => `<option ${s === i.size ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>`
          : (i.size ? ' · ' + esc(i.size) : '')}</div>
        <div class="mini"><button type="button" data-dec="${i.id}" aria-label="Decrease">−</button><span>${i.quantity}</span><button type="button" data-inc="${i.id}" aria-label="Increase">+</button></div>
        <button type="button" class="link" data-rm="${i.id}">Remove</button></div></div>`).join('');
    const left = Math.max(0, free - sub);
    foot.innerHTML = (free ? `<div class="ship-note">${left > 0 ? `Add ${fmt(left)} more for free delivery` : 'You have free delivery 🎉'}</div>
      <div class="progress"><i style="width:${Math.min(100, sub / free * 100)}%"></i></div>` : '') +
      `<div class="sum-row"><span>Subtotal</span><span>${fmt(sub)}</span></div>
      <a class="btn btn-block" href="/checkout" style="display:block;text-align:center;background:#111;color:#fff;padding:14px">Checkout</a>`;
  }

  function openCart() {
    renderCart();
    $('#drawer')?.classList.add('open'); $('#shade')?.classList.add('open');
    $('#drawer')?.setAttribute('aria-hidden', 'false');
  }
  function closeCart() {
    $('#drawer')?.classList.remove('open'); $('#shade')?.classList.remove('open');
    $('#drawer')?.setAttribute('aria-hidden', 'true');
  }

  /* ---------- product cards ---------- */
  function cardHTML(p) {
    const out = !p.in_stock;
    const isSale = p.is_sale || (p.compare_at_price && p.compare_at_price > p.price);
    const tag = out ? '<span class="lux-card-badge">Sold Out</span>'
      : isSale ? '<span class="lux-card-badge sale">Sale</span>'
      : p.is_new ? '<span class="lux-card-badge">New</span>' : '';
    const mainImg = p.image_url || '/static/uploads/boutique.jpg';
    const altImg = p.image_url_2 || (Array.isArray(p.images) && p.images[1]) || p.hover_image_url || mainImg;
    const sizes = (p.sizes && p.sizes.length ? p.sizes : ['S', 'M', 'L', 'XL']).map(s => `<span>${esc(s)}</span>`).join('');
    const was = isSale && p.compare_at_price ? ` <s style="color:#999;font-weight:400">${fmt(p.compare_at_price)}</s>` : '';
    return `<article class="lux-card">
      <div class="lux-card-media">
        ${tag}
        <button class="wish" data-wish="${p.id}" type="button" aria-label="Save to favorites"><i class="${wished(p.id) ? 'fas' : 'far'} fa-heart"></i></button>
        <a href="/product/${p.id}" aria-label="${esc(p.name)}">
          <img class="img-main" src="${esc(mainImg)}" alt="${esc(p.name)}" loading="lazy" onerror="this.onerror=null;this.src='/static/uploads/boutique.jpg'">
          <img class="img-alt" src="${esc(altImg)}" alt="${esc(p.name)} alternate view" loading="lazy" onerror="this.onerror=null;this.src='${esc(mainImg)}'">
        </a>
        <button class="lux-quick-add" data-add="${p.id}" type="button" ${out ? 'disabled' : ''}>${out ? 'Sold Out' : '+ Quick Add'}</button>
      </div>
      <a href="/product/${p.id}" class="lux-card-info">
        <div class="lux-card-meta"><span class="lux-card-title">${esc(p.name)}</span><span class="lux-card-price">${fmt(p.price)}${was}</span></div>
        <div style="font-size:12px;color:#666">${esc(p.category || '')} ${p.section ? '· ' + esc(p.section) : ''}</div>
        <div class="lux-sizes">${sizes}</div>
      </a>
    </article>`;
  }

  function bindCards(container, products) {
    const byId = new Map(products.map(p => [+p.id, p]));
    container.onclick = e => {
      const add = e.target.closest('[data-add]'), wish = e.target.closest('[data-wish]');
      if (add && !add.disabled) {
        const p = byId.get(+add.dataset.add); if (!p) return;
        addToCart(p, 1); openCart();
      } else if (wish) {
        const on = toggleWish(wish.dataset.wish);
        const i = wish.querySelector('i'); if (i) i.className = (on ? 'fas' : 'far') + ' fa-heart';
        toast(on ? 'Saved to favorites' : 'Removed from favorites');
      }
    };
  }

  /* ---------- global wiring ---------- */
  document.addEventListener('DOMContentLoaded', () => {
    paintBadges(); renderCart();
    $('#openCart')?.addEventListener('click', openCart);
    $('#closeCart')?.addEventListener('click', closeCart);
    $('#shade')?.addEventListener('click', closeCart);
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeCart(); });

    $('#cartBody')?.addEventListener('click', e => {
      const cart = getCart(), id = n => cart.find(i => i.id === +n);
      const inc = e.target.closest('[data-inc]'), dec = e.target.closest('[data-dec]'), rm = e.target.closest('[data-rm]');
      if (inc) { const l = id(inc.dataset.inc); if (l) { if (l.quantity >= (l.max || 10)) return toast(`Maximum available: ${l.max || 10}`); l.quantity++; setCart(cart); } }
      else if (dec) { const l = id(dec.dataset.dec); if (l) { l.quantity--; setCart(cart.filter(i => i.quantity > 0)); } }
      else if (rm) setCart(cart.filter(i => i.id !== +rm.dataset.rm));
    });
    $('#cartBody')?.addEventListener('change', e => {
      const sel = e.target.closest('[data-size]'); if (!sel) return;
      const cart = getCart(), l = cart.find(i => i.id === +sel.dataset.size);
      if (l) { l.size = sel.value; setCart(cart); }
    });

    // Header category list on pages that do not load the home script.
    const cs = $('#catSelect');
    if (cs && !$('#productsGrid') && cs.options.length <= 1) {
      fetch('/api/products').then(r => r.json()).then(list => {
        [...new Set(list.map(p => p.category).filter(Boolean))].sort()
          .forEach(c => cs.add(new Option(c, c)));
      }).catch(() => {});
    }
  });
  window.addEventListener('storage', () => { paintBadges(); renderCart(); });

  return {$, esc, fmt, read, write, toast, getCart, setCart, addToCart, wished, toggleWish, openCart, closeCart, cardHTML, bindCards};
})();
