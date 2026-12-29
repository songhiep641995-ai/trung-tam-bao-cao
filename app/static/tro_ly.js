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
  const GOI_Y = ['Trường có bao nhiêu giáo viên nam?', 'Kế hoạch nào chưa có ảnh minh chứng?', 'Báo cáo sơ kết thư viện 2025-2026', '460/KH-ĐĐ'];

  const tao = (the, lop, chu) => { const e = document.createElement(the); if (lop) e.className = lop; if (chu != null) e.textContent = chu; return e; };
  const tr = m => (m.truoc ? '&truoc=' + encodeURIComponent(m.truoc) : '') + (m.truoc_sql ? '&truoc_sql=' + encodeURIComponent(m.truoc_sql) : '');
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
  const lkNguon = (url, chu) => {      // nguồn: trang trong web, hoặc tin bài trên website trường (mở thẻ mới)
    if (!/^(\/(?!\/)|https?:\/\/)/.test(url)) return tao('span', '', chu);
    const a = lk(url, chu); a.title = chu; if (url[0] !== '/') { a.target = '_blank'; a.rel = 'noopener'; } return a;
  };
  const TEN_COT = { ho_ten: 'Họ tên', ten: 'Tên', so_hieu: 'Số hiệu', gia_tri: 'Giá trị', don_vi: 'Đơn vị', nam_hoc: 'Năm học', ho_so: 'Hồ sơ',
    chu_de: 'Chủ đề', ngay_ky: 'Ngày ký', tinh_trang_anh: 'Ảnh', so_anh: 'Số ảnh', so_tin: 'Số tin', tieu_de: 'Tin bài', ngay_dang: 'Ngày đăng',
    ke_hoach: 'Kế hoạch', trang: 'Trang', cau_goc: 'Câu gốc', tinh_trang: 'Tình trạng', chuyen_muc: 'Mục', ngay_tin_dau: 'Tin đầu', ngay_tin_cuoi: 'Tin cuối' };
  const tenCot = c => TEN_COT[c] || c.replace(/_/g, ' ');
  const HIEN = 60;
  function bangKQ(kq) {
    const link = kq.link || {}, hang = kq.hang.slice(0, HIEN), d = tao('div'), o = v => Object.hasOwn(link, v) ? lkNguon(link[v], v) : document.createTextNode(v);
    if (kq.link && kq.tieu_de.length > 2) {        // Sổ sự kiện: tên dài, nhiều cột → mỗi dòng một mục cho dễ đọc
      const i0 = Math.max(0, kq.tieu_de.findIndex(c => c === 'ten' || c === 'tieu_de'));
      const ds = tao('div', 'ds-so');
      hang.forEach(h => {
        const m = tao('div'), b = tao('b'), p = tao('span', 'nho'); b.append(o(h[i0])); m.append(b);
        h.forEach((v, i) => { if (i === i0 || !v) return; if (p.childNodes.length) p.append(' · '); p.append(tenCot(kq.tieu_de[i]) + ': ', o(v)); });
        m.append(p); ds.append(m);
      });
      d.append(ds);
    } else {
      const t = tao('table', 'bang-so'), th = tao('tr');
      kq.tieu_de.forEach(c => th.append(tao('th', '', tenCot(c)))); t.append(th);
      hang.forEach(h => { const r = tao('tr'); h.forEach(v => { const td = tao('td'); td.append(o(v)); r.append(td); }); t.append(r); });
      d.append(t);
    }
    if ((kq.tong || kq.hang.length) > HIEN) d.append(tao('p', 'nho', 'Đang hiện ' + HIEN + ' dòng đầu trong ' + kq.tong + ' dòng.'));
    return d;
  }
  function dsNguon(ds) {
    const d = tao('div', 'nguon-so');
    ds.forEach(n => { const m = tao('div'); m.append(lkNguon(n.url, n.ten)); if (n.mo) m.append(tao('span', 'nho', n.mo)); if (n.trich) m.append(tao('q', '', n.trich)); d.append(m); });
    return d;
  }
  // Dữ liệu trường: con số do chương trình đếm trong bảng HS/GV/lớp
  function dlTraLoi(m) {
    const dl = m.dl || m.kq.dl, d = tao('div', 'so-lieu');
    if (m.dl_cho) { const p = tao('p', 'nho'); const c = tao('span', 'cham'); c.append(tao('i'), tao('i'), tao('i')); p.append(c, ' Đang hiểu câu hỏi…'); d.append(p); return d; }
    if (dl.trang_thai === 'ai_ban') { d.append(tao('p', '', TEN + ' đang bận, thầy cô hỏi lại sau ít phút, hoặc hỏi gọn hơn (vd "lớp 3A có bao nhiêu em nữ").')); return d; }
    if (dl.trang_thai === 'hoi_lai' || dl.trang_thai === 'khong_co') {
      d.append(tao('p', '', dl.cau_tra_loi));
      if (dl.nguon_ds && dl.nguon_ds.length) d.append(tao('p', 'nho', 'Gần nhất em tìm được:'), dsNguon(dl.nguon_ds));
      return d;
    }
    if (dl.trang_thai === 'loi_sql') { d.append(tao('p', '', 'Em hiểu câu hỏi nhưng chưa tra được (' + (dl.ly_do || 'lỗi') + '). Thầy cô hỏi cách khác giúp em nhé.')); return d; }
    if (dl.trang_thai === 'xong' && dl.cach === 'doc') {      // GĐ12: AI đọc tin bài, hồ sơ; kèm câu gốc
      const p = tao('p'); p.append(tao('b', '', dl.cau_tra_loi)); d.append(p);
      if (dl.ghi_chu) d.append(tao('p', 'xn cam', dl.ghi_chu));
      d.append(tao('p', 'nho', 'Câu gốc:'), dsNguon(dl.nguon_ds));
      return d;
    }
    if (dl.trang_thai === 'xong' && dl.sql) {          // GĐ10: AI hiểu câu hỏi, chương trình chạy và đếm
      const p = tao('p'); p.append(tao('b', '', dl.cau_tra_loi)); d.append(p);
      if (dl.ghi_chu) d.append(tao('p', 'nho', dl.ghi_chu));
      if (dl.bang_kq && dl.bang_kq.hang.length) d.append(bangKQ(dl.bang_kq));
      if (dl.nguon_ds && dl.nguon_ds.length) d.append(dsNguon(dl.nguon_ds));
      d.append(tao('p', 'nho', 'Nguồn: ' + dl.nguon + ' · ' + TEN + ' hiểu câu hỏi, chương trình đếm' + (dl.cach === 'da_luu' ? ' (câu đã hỏi trước đó).' : '.')));
      return d;
    }
    if (dl.trang_thai === 'chua_nap') { d.append(tao('p', '', 'Chưa nạp danh sách ' + dl.bang.toLowerCase() + ' năm học ' + dl.nam_hoc + '.')); return d; }
    if (dl.trang_thai !== 'xong') { d.append(tao('p', '', 'Em chưa hiểu câu này theo dữ liệu đang có' + (dl.ly_do ? ' (' + dl.ly_do + ')' : '') + '. Danh sách hiện chỉ có các cột đã nạp ở trang Dữ liệu trường.')); return d; }
    const p = tao('p'); p.append(tao('b', '', dl.cau_tra_loi)); d.append(p);
    (dl.gvcn || []).forEach(g => d.append(tao('p', '', 'GVCN lớp ' + g.lop + ': ' + g.gvcn)));
    if (dl.nhom && dl.nhom.length) {
      const t = tao('table', 'bang-so'), cot = dl.nhom_theo;
      dl.nhom.forEach(h => {
        const tr = tao('tr');
        tr.append(tao('td', 'nam', cot.map(c => h[c] || '(trống)').join(' · ')));
        const so = tao('td', 'so'); so.append(tao('b', '', h.so == null ? 'dưới 5' : String(h.so))); tr.append(so); t.append(tr);
      });
      d.append(t);
    }
    if (dl.an) d.append(tao('p', 'nho', 'Nhóm dưới 5 em chỉ hiện "dưới 5" để không lộ em cụ thể; BGH xem được số đúng.'));
    d.append(tao('p', 'nho', 'Nguồn: ' + dl.nguon + (dl.cach === 'ai' ? ' · ' + TEN + ' hiểu câu hỏi, chương trình đếm.' : '.')));
    if (dl.xem_ma) {
      const a = lk('#', 'Xem danh sách ' + dl.tong + ' em'), o = tao('div', 'nho');
      a.onclick = e => {
        e.preventDefault(); a.remove();
        fetch('/du-lieu-truong/ma?q=' + encodeURIComponent(m.cau) + tr(m)).then(r => r.json()).then(j => {
          const bm = window.CheTen && window.CheTen.BangMa;
          const ten = ma => { if (!bm || !bm.dangMo || !bm.dangMo()) return ''; const h = bm.tra(ma)[0]; return h ? ' ' + h.ten : ''; };
          o.textContent = j.ma.map(x => x.ma + ten(x.ma) + ' (' + x.lop + ')').join(', ');
        });
      };
      d.append(a, o);
    }
    return d;
  }
  function traLoi(m) {
    const b = tao('div', 'tn bot');
    if (m.cho) { const c = tao('span', 'cham'); c.append(tao('i'), tao('i'), tao('i')); b.append(c); return b; }
    if (m.loi) { b.append(tao('p', '', 'Chưa hỏi được, có thể mạng chập chờn. Thầy cô gõ lại câu hỏi nhé.')); return b; }
    const kq = m.kq;
    if (kq.ket_luan === 'du_lieu') { b.append(dlTraLoi(m)); return b; }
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
    than.append(tao('div', 'tn bot', 'Chào ' + NGUOI + '. Thầy cô hỏi về hồ sơ, kế hoạch, hoạt động của trường, học sinh, giáo viên hay lớp học đều được, có dấu hay không dấu cũng được.'));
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
      const n = tao('button', 'bb-nut'); n.type = 'button'; n.append(tao('span', 'tron', '✦'), tao('span', 'bb-nut-chu', TEN));
      n.onclick = () => { tt.mo = true; luu(); ve(); o && o.focus(); };
      goc.append(n); return;
    }
    const bb = tao('div', 'bb'); bb.setAttribute('role', 'dialog'); bb.setAttribute('aria-label', TEN);
    const dau = tao('div', 'bb-dau'); const ten = tao('div'); ten.append(tao('b', '', TEN), tao('small', '', PHU));
    const nd = tao('div', 'nut-dau');
    const rong = tao('button', '', '⤢'); rong.type = 'button'; rong.title = 'Mở toàn trang';
    rong.onclick = () => { const cuoi = [...tt.tin].reverse().find(m => m.ai_hoi); location.href = '/ho-so' + (cuoi ? '?q=' + encodeURIComponent(cuoi.cau) : ''); };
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
  function hoiDL(m) {
    m.dl_cho = true; luu(); veTin();
    return fetch('/tro-ly/du-lieu?q=' + encodeURIComponent(m.cau) + tr(m))
      .then(r => r.ok ? r.json() : { trang_thai: 'ai_ban' }).catch(() => ({ trang_thai: 'ai_ban' }))
      .then(dl => {
        delete m.dl_cho;
        if (dl.trang_thai === 've_kho') { m.kho = 1; m.cho = true; delete m.kq; luu(); veTin(); return chay(m); }   // câu về hồ sơ: hỏi kho
        m.dl = dl; luu(); veTin();
      });
  }
  function chay(m) {
    fetch('/tro-ly/hoi?q=' + encodeURIComponent(m.cau) + tr(m) + (m.kho ? '&kho=1' : '')).then(r => r.ok ? r.json() : Promise.reject())
      .then(kq => { delete m.cho; m.kq = kq; luu(); veTin(); if (kq.ket_luan === 'du_lieu') { if (kq.dl.trang_thai === 'can_ai') return hoiDL(m); return; } if (kq.ket_luan === 'so_lieu') return hoiSo(m); if (kq.ket_luan !== 'khong') return hoiAI(m); })
      .catch(() => { delete m.cho; m.loi = true; luu(); veTin(); });
  }
  function hoi(cau) {
    const cu = tt.tin.filter(x => !x.ai_hoi).pop();      // câu trả lời ngay trước, để hiểu "đó", "họ", "còn lớp 5/3?"
    const dl = cu ? (cu.dl || (cu.kq && cu.kq.dl) || {}) : {};
    tt.tin.push({ ai_hoi: true, cau });
    const m = { cau, cho: true, truoc: cu ? cu.cau + (dl.trang_thai === 'hoi_lai' ? ' [' + TEN + ' hỏi lại: ' + dl.cau_tra_loi + ']' : '') : '',
                truoc_sql: dl.sql || '' }; tt.tin.push(m); luu(); veTin(); chay(m);
  }
  ve();
  // chuyển trang giữa lúc đang chờ: hỏi tiếp (câu đã hỏi thì máy chủ trả lại ngay, không gọi AI lần nữa)
  tt.tin.forEach(m => {
    if (m.cho) { if (tt.mo) chay(m); else { delete m.cho; m.loi = true; } }
    else if (m.ai && m.ai.cho) { if (tt.mo) hoiAI(m); else m.ai = null; }
    else if (m.sl_cho) { if (tt.mo) hoiSo(m); else delete m.sl_cho; }
    else if (m.dl_cho) { if (tt.mo) hoiDL(m); else { delete m.dl_cho; m.dl = { trang_thai: 'ai_ban' }; } }
  });
  luu();
})();
