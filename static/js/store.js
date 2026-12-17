  function cardHTML(p) {
    const out = !p.in_stock;
    const isSale = p.is_sale || (p.compare_at_price && p.compare_at_price > p.price);
    const tag = out
      ? '<span class="lux-card-badge">Sold Out</span>'
      : isSale
      ? '<span class="lux-card-badge sale">Sale</span>'
      : p.is_new
      ? '<span class="lux-card-badge">New</span>'
      : '';

    const mainImg = p.image_url || '/static/uploads/boutique.jpg';
    const altImg = (Array.isArray(p.images) && p.images[1]) ? p.images[1] : (p.hover_image_url || mainImg);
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
          <span class="lux-card-price">${fmt(p.price)}</span>
        </div>
        <div style="font-size:12px;color:#666">${esc(p.category || '')} ${p.section ? '· ' + esc(p.section) : ''}</div>
        <div class="lux-sizes">${sizes}</div>
      </a>
    </article>`;
  }
