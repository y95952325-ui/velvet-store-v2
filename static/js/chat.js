/* Store assistant widget (talks to POST /api/chat). */
(() => {
  const fab = document.getElementById('chatToggle'), box = document.getElementById('chatBox');
  if (!fab || !box) return;
  const msgs = document.getElementById('chatMsgs'), form = document.getElementById('chatForm'), input = document.getElementById('chatInput');
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const cur = (() => { try { return JSON.parse(document.getElementById('nexus-config').textContent).currency || ''; } catch (_) { return ''; } })();
  let greeted = false, busy = false;

  function add(text, who, products) {
    const d = document.createElement('div');
    d.className = 'chat-m ' + who; d.dir = 'auto';
    d.innerHTML = esc(text) + (products || []).map(p =>
      `<a class="chat-prod" href="${esc(p.url)}"><span>${esc(p.name)}</span><span>${cur}${Number(p.price).toLocaleString()}</span></a>`).join('');
    msgs.appendChild(d); msgs.scrollTop = msgs.scrollHeight; return d;
  }
  function setOpen(on) {
    box.hidden = !on; fab.setAttribute('aria-expanded', on);
    if (on) {
      if (!greeted) { greeted = true; add('أهلًا بك! اكتب ميزانيتك أو نوع القطعة (قميص، فستان، جاكيت…) أو رقم طلبك لمعرفة حالة الشحن.', 'bot'); }
      input.focus();
    }
  }
  fab.addEventListener('click', () => setOpen(box.hidden));
  document.getElementById('chatClose').addEventListener('click', () => setOpen(false));

  form.addEventListener('submit', async e => {
    e.preventDefault();
    const text = input.value.trim(); if (!text || busy) return;
    input.value = ''; add(text, 'me'); busy = true;
    const wait = add('…', 'bot');
    try {
      const r = await fetch('/api/chat', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({message: text})});
      const d = await r.json();
      wait.remove();
      add(r.ok ? d.text : (d.error || 'حصل خطأ، حاول تاني.'), 'bot', r.ok ? d.products : []);
    } catch (_) { wait.remove(); add('تعذر الاتصال بالمتجر. تأكد من الإنترنت وحاول مرة أخرى.', 'bot'); }
    busy = false;
  });
})();
