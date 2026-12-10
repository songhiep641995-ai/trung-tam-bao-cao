// Bong bóng Trợ lý số (GĐ5): hỏi kho ở mọi trang.
// 1) /tro-ly/hoi trả kết quả của chương trình ngay (dưới 1 giây).
// 2) /hoi-kho/ai để AI xác nhận ở phía sau (có thể vài giây, câu đã hỏi thì dùng lại).
// Cuộc trò chuyện giữ trong sessionStorage nên chuyển trang không mất; đóng trình duyệt thì xóa.
(function () {
  const goc = document.getElementById('tro-ly');
  if (!goc) return;
  const TEN = goc.dataset.ten, PHU = goc.dataset.phu, NGUOI = goc.dataset.nguoi;
  const KHOA = 'tro_ly_v1';
  let tt = {};
  try { tt = JSON.parse(sessionStorage.getItem(KHOA)) || {}; } catch (e) { tt = {}; }
  tt.tin = tt.tin || [];
  const luu = () => sessionStorage.setItem(KHOA, JSON.stringify({ mo: tt.mo, tin: tt.tin.slice(-30) }));
  const GOI_Y = ['Báo cáo sơ kết thư viện 2025-2026', '460/KH-ĐĐ', 'Số lượng sách giáo khoa'];

  const tao = (the, lop, chu) => { const e = document.createElement(the); if (lop) e.className = lop; if (chu != null) e.textContent = chu; return e; };
  const lk = (href, chu) => { const a = tao('a', '', chu); a.href = href; return a; };

  function theHoSo(hs) {
    const d = tao('div', 'the-hs');
    const a = lk('/ho-so/' + hs.id, hs.ten); a.className = 'ten'; a.title = hs.ten; d.append(a, tao('span', 'mo', hs.mo));
    const n = tao('div', 'nut2'); const t = lk('/ho-so/' + hs.id + '/tai', 'Tải bản gốc'); t.className = 'chinh';
    n.append(t, lk('/ho-so/' + hs.id, 'Xem')); d.append(n); return d;
  }
  function dsKhac(ds) {
    const ul = tao('ul');
    ds.slice(0, 3).forEach(hs => { const li = tao('li'); const a = lk('/ho-so/' + hs.id, hs.ten); a.title = hs.ten; li.append(a); ul.append(li); });
    return ul;
  }
  function dongAI(ai) {
    if (!ai) return null;
    if (ai.cho) { const p = tao('p', 'nho'); const c = tao('span', 'cham'); c.append(tao('i'), tao('i'), tao('i')); p.append(c, ' Đang kiểm tra lại…'); return p; }
    if (ai.trang_thai === 'loi') return tao('p', 'xn xam', TEN + ' đang bận, kết quả trên do chương trình tự tìm.');
    if (ai.trang_thai !== 'xong') return null;
    const nx = (ai.nhan_xet || '').trim();
    if (ai.ket_luan === 'co' && ai.khac_chuong_trinh) {
      const p = tao('p', 'xn', TEN + ' cho rằng đúng nhất là: ');
      ai.dung.forEach((hs, i) => { if (i) p.append(', '); p.append(lk('/ho-so/' + hs.id, hs.ten)); });
      if (nx) p.append('. ' + nx); return p;
    }
    if (ai.ket_luan === 'co') return tao('p', 'xn', '✓ ' + TEN + ' xác nhận' + (nx ? ': ' + nx : '.'));
    if (ai.ket_luan === 'gan_giong') return tao('p', 'xn cam', TEN + ': ' + (nx || 'chỉ có hồ sơ gần giống.'));
    return tao('p', 'xn cam', TEN + ': ' + (nx || 'không có hồ sơ nào đúng ý câu hỏi.'));
  }
  // GĐ8: bảng số liệu theo năm học, số đọc từ tệp gốc, có nguồn
  function bangSo(sl, cho) {
    const d = tao('div', 'so-lieu');
    if (!sl || !sl.hang || !sl.hang.length) { d.append(tao('p', '', (sl && sl.nhan_xet) || 'Không thấy chỗ nào có đúng số liệu này.')); return d; }
    const t = tao('table', 'bang-so');
    sl.hang.forEach(h => {
      const tr = tao('tr'); tr.append(tao('td', 'nam', h.nam_hoc));
      const so = tao('td', 'so'); so.append(tao('b', '', h.gia_tri)); tr.append(so); t.append(tr);
      const tr2 = tao('tr', 'nguon'); const td = tao('td'); td.colSpan = 2;
      const a = lk('/ho-so/' + h.ho_so_id, 'Nguồn: ' + h.nguon); a.title = h.nhan; td.append(a); tr2.append(td); t.append(tr2);
    });
    d.append(t);
    if (cho) { const p = tao('p', 'nho'); const c = tao('span', 'cham'); c.append(tao('i'), tao('i'), tao('i')); p.append(c, ' Đang kiểm tra lại…'); d.append(p); }
    else if (sl.xac_nhan) d.append(tao('p', 'xn', '✓ ' + TEN + ' xác nhận' + (sl.nhan_xet ? ': ' + sl.nhan_xet : '.')));
    else d.append(tao('p', 'xn xam', sl.trang_thai === 'ai_ban' ? TEN + ' đang bận, số trên do chương trình tự tìm, chưa xác nhận.' : 'Số trên do chương trình tự tìm, chưa xác nhận.'));
    return d;
  }
  function traLoi(m) {
    const b = tao('div', 'tn bot');
    if (m.cho) { const c = tao('span', 'cham'); c.append(tao('i'), tao('i'), tao('i')); b.append(c); return b; }
    if (m.loi) { b.append(tao('p', '', 'Chưa hỏi được, có thể mạng chập chờn. Thầy cô gõ lại câu hỏi nhé.')); return b; }
    const kq = m.kq;
    if (kq.ket_luan === 'so_lieu') {
      const p = tao('p'); p.append(tao('b', '', 'Số liệu tìm được:')); b.append(p);
      b.append(bangSo(m.sl || kq.so, m.sl_cho));
      return b;
    }
    if (kq.ket_luan === 'khong') {
      const p = tao('p'); p.append(tao('b', '', 'Kho chưa có hồ sơ nào khớp “' + m.cau + '”.'), ' Thử bớt chữ, đổi từ khóa, hoặc ', lk('/nop-ho-so', 'nộp hồ sơ'), '.');
      b.append(p); return b;
    }
    const dau = tao('p'); dau.append(tao('b', '', kq.ket_luan === 'co' ? 'Có trong kho.' : 'Chưa có hồ sơ khớp hẳn.'));
    if (kq.ket_luan !== 'co') dau.append(' Gần giống nhất:');
    b.append(dau);
    kq.chinh.forEach(hs => b.append(theHoSo(hs)));
    const ai = dongAI(m.ai); if (ai) b.append(ai);
    if (kq.khac.length) { b.append(tao('p', 'nho', (kq.ket_luan === 'co' ? 'Còn ' + kq.khac.length + ' hồ sơ gần giống:' : 'Gần giống khác:'))); b.append(dsKhac(kq.khac)); }
    return b;
  }

  let than, o;
  function veTin() {
    if (!tt.mo || !than) return;
    than.replaceChildren();
    than.append(tao('div', 'tn bot', 'Chào ' + NGUOI + '. Thầy cô cần tìm hồ sơ nào? Gõ tên, số hiệu hoặc vài chữ, có dấu hay không dấu đều được.'));
    if (!tt.tin.length) {
      const g = tao('div', 'goi-y-bb');
      GOI_Y.forEach(c => { const n = tao('button', '', c); n.type = 'button'; n.onclick = () => hoi(c); g.append(n); });
      than.append(g);
    }
    tt.tin.forEach(m => than.append(m.ai_hoi ? tao('div', 'tn nguoi', m.cau) : traLoi(m)));
    than.scrollTop = than.scrollHeight;
  }
  function ve() {
    goc.replaceChildren();
    if (!tt.mo) {
      const n = tao('button', 'bb-nut'); n.type = 'button'; n.append(tao('span', 'tron', '✦'), TEN);
      n.onclick = () => { tt.mo = true; luu(); ve(); o && o.focus(); };
      goc.append(n); return;
    }
    const bb = tao('div', 'bb'); bb.setAttribute('role', 'dialog'); bb.setAttribute('aria-label', TEN);
    const dau = tao('div', 'bb-dau'); const ten = tao('div'); ten.append(tao('b', '', TEN), tao('small', '', PHU));
    const nd = tao('div', 'nut-dau');
    const rong = tao('button', '', '⤢'); rong.type = 'button'; rong.title = 'Mở toàn trang';
    rong.onclick = () => { const cuoi = [...tt.tin].reverse().find(m => m.ai_hoi); location.href = '/hoi-kho' + (cuoi ? '?q=' + encodeURIComponent(cuoi.cau) : ''); };
    const nho = tao('button', '', '—'); nho.type = 'button'; nho.title = 'Thu nhỏ';
    nho.onclick = () => { tt.mo = false; than = null; luu(); ve(); };
    nd.append(rong, nho); dau.append(tao('div', 'tron', '✦'), ten, nd);
    than = tao('div', 'bb-than'); than.setAttribute('aria-live', 'polite');
    const f = tao('form', 'bb-nhap'); o = tao('input'); o.placeholder = 'Gõ câu hỏi, vd: báo cáo thư viện 2025-2026'; o.maxLength = 300; o.setAttribute('aria-label', 'Câu hỏi');
    const gui = tao('button', '', '➤'); gui.title = 'Gửi';
    f.append(o, gui); f.onsubmit = e => { e.preventDefault(); const c = o.value.trim(); if (c) { o.value = ''; hoi(c); } };
    bb.append(dau, than, f, tao('div', 'bb-cuoi', 'Tên học sinh được che trước khi gửi AI'));
    goc.append(bb); veTin();
  }

  function hoiAI(m) {
    m.ai = { cho: true }; luu(); veTin();
    return fetch('/hoi-kho/ai?q=' + encodeURIComponent(m.cau) + '&n=' + (m.kq.nk_id || 0))
      .then(r => r.ok ? r.json() : { trang_thai: 'loi' }).catch(() => ({ trang_thai: 'loi' }))
      .then(ai => { m.ai = ai; luu(); veTin(); });
  }
  function hoiSo(m) {
    m.sl_cho = true; luu(); veTin();
    return fetch('/tro-ly/so-lieu?q=' + encodeURIComponent(m.cau))
      .then(r => r.ok ? r.json() : null).catch(() => null)
      .then(sl => { delete m.sl_cho; if (sl) m.sl = sl; luu(); veTin(); });
  }
  function chay(m) {
    fetch('/tro-ly/hoi?q=' + encodeURIComponent(m.cau)).then(r => r.ok ? r.json() : Promise.reject())
      .then(kq => { delete m.cho; m.kq = kq; luu(); veTin(); if (kq.ket_luan === 'so_lieu') return hoiSo(m); if (kq.ket_luan !== 'khong') return hoiAI(m); })
      .catch(() => { delete m.cho; m.loi = true; luu(); veTin(); });
  }
  function hoi(cau) {
    tt.tin.push({ ai_hoi: true, cau });
    const m = { cau, cho: true }; tt.tin.push(m); luu(); veTin(); chay(m);
  }
  ve();
  // chuyển trang giữa lúc đang chờ: hỏi tiếp (câu đã hỏi thì máy chủ trả lại ngay, không gọi AI lần nữa)
  tt.tin.forEach(m => {
    if (m.cho) { if (tt.mo) chay(m); else { delete m.cho; m.loi = true; } }
    else if (m.ai && m.ai.cho) { if (tt.mo) hoiAI(m); else m.ai = null; }
    else if (m.sl_cho) { if (tt.mo) hoiSo(m); else delete m.sl_cho; }
  });
  luu();
})();
