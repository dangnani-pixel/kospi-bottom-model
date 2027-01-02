// 최근 1년(252거래일) 고점에서 내려온 깊이를 바닥 단면으로 그린다. 위쪽 점선이 고점(0%).
window.drawDepth = function (host, dates, closes, days) {
  if (!host) return;
  const N = closes.length, show = Math.min(days || 500, N), from = N - show;
  if (show < 2) { host.replaceChildren(); return; }
  const dd = [];
  for (let i = from; i < N; i++) {
    let m = 0; for (let k = Math.max(0, i - 251); k <= i; k++) if (closes[k] > m) m = closes[k];
    dd.push((closes[i] / m - 1) * 100);
  }
  host._depth = () => {
    const W = host.clientWidth, H = host.clientHeight; if (!W || !H) return;
    const T = 24, deep = Math.max(20, Math.ceil(-Math.min(...dd) / 10) * 10), B = H - 62, R = 20;
    const x = (i) => i / (show - 1) * (W - R), y = (v) => T + (-v / deep) * (B - T);
    const pts = dd.map((v, i) => x(i).toFixed(1) + ' ' + y(v).toFixed(1)).join('L');
    const step = deep > 30 ? 20 : 10, g = [];
    for (let v = 0; v <= deep; v += step) g.push(`<line x1="0" x2="${W}" y1="${y(-v)}" y2="${y(-v)}" stroke="var(--ti)" stroke-opacity="${v ? .22 : .8}" stroke-dasharray="${v ? '' : '2 5'}"/>` +
      (v ? `<text x="20" y="${y(-v) + 15}" opacity=".85">−${v}%</text>` : ''));
    const last = dd[show - 1], lx = x(show - 1), ly = y(last);
    const d = dates[from], lab = d ? d.toISOString().slice(0, 7).replace('-', '.') : '';
    host.innerHTML = `<svg width="${W}" height="${H}" role="img" aria-label="최근 1년 고점 대비 ${last.toFixed(1)}%">
      <path d="M0 ${H}L${pts}L${W} ${ly.toFixed(1)}L${W} ${H}Z" fill="#000" fill-opacity=".24"/>
      <path d="M${pts}L${W} ${ly.toFixed(1)}" fill="none" stroke="var(--ti)" stroke-width="2" stroke-linejoin="round"/>${g.join('')}
      <text class="cap" x="20" y="${T - 8}">최근 1년 고점</text>
      <circle cx="${lx}" cy="${ly}" r="5.5" fill="var(--ti)"/>
      <text class="now" x="${W - R}" y="${H - 16}" text-anchor="end">${last > -0.05 ? '0.0' : '−' + Math.abs(last).toFixed(1)}%</text>
      <text x="20" y="${H - 17}" opacity=".85">${lab}</text></svg>`;
  };
  host._depth();
  if (!host._ro && window.ResizeObserver) { host._ro = new ResizeObserver(() => host._depth()); host._ro.observe(host); }
};
// 기준선이 있는 가로 막대. value·cut·max는 같은 단위.
window.drawMeter = function (host, value, cut, max, cutLabel, ok) {
  if (!host) return;
  const p = (v) => Math.max(0, Math.min(100, v / max * 100));
  host.className = 'meter' + (ok ? ' ok' : '');
  host.innerHTML = `<i style="width:${p(value)}%"></i><b style="left:${p(cut)}%"></b><span style="left:${Math.max(24, Math.min(76, p(cut)))}%"></span>`;
  host.lastChild.textContent = cutLabel;
};
