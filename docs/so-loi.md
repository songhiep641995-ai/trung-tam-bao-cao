# Sổ lỗi đã sửa

Đọc sổ này trước khi sửa lỗi hoặc giao tính năng mới. Mục mới ghi lên đầu.
Không ghi tên học sinh, số định danh hay dữ liệu thật; chỉ mô tả kiểu dữ liệu và số dòng.

## 13. Bé Mây trả lời cụt, lộ tên cột và số thứ tự đoạn (28/12/2026)
- Triệu chứng: chạy thử 27 câu với Haiku thật: "Giáo viên nhiều tuổi nhất có 1 người, như sau:" rồi hết; "Có 0 kế hoạch..., gồm:";
  ghi chú nhắc `dl_lop`, `ban_tru`; câu kinh phí nhắc "đoạn [3] đến [8]"; "giáo viên hợp đồng trình độ đại học" ra 0 nhưng giải thích sai.
- Nguyên nhân gốc: `app/kho/hoi_sql.py`: AI viết mẫu câu khi chưa biết kết quả có mấy dòng; chương trình điền nguyên mẫu, không kiểm
  mẫu có khớp số dòng thật. `so_tra.doc` đưa đoạn có đánh số cho AI mà không chặn số đó trong câu trả lời.
- Cách sửa: `_cau_dan` chỉnh mẫu theo số dòng (0, 1, nhiều); `_loi_thuong` bỏ câu nhắc tên cột; `SO_DOAN` chặn số thứ tự đoạn;
  hỏi "chưa có ảnh" thì nói thêm số kế hoạch chờ xác nhận và chưa rõ năm học; thêm quy tắc chung về tên nhóm trong lời nhắc.
- Phép thử chặn tái phát: 3 bài cuối `kiem-thu/test_hoi_so_su_kien.py`.
- Bài học chung: AI giả luôn trả mẫu câu đẹp nên không lộ lỗi; chức năng AI phải thử bằng AI thật rồi mới coi là xong.

## 12. Kiểm tra tên trước khi nộp báo nhầm Quốc hiệu, tên trường là tên học sinh (28/12/2026)
- Triệu chứng: gần như tệp nào cũng hiện "Có thể là tên chưa có trong danh sách: TRƯỜNG TIỂU HỌC ĐỐNG, CHỦ NGHĨA VIỆT NAM", người dùng quen tay bấm "Đã xem".
- Nguyên nhân gốc: `loi.js` bỏ dấu rồi mới so với họ người (TRƯỜNG thành Trương, CHỦ thành Chu, BÁO CÁO thành Cao) và không biết thể thức văn bản.
  Trang Soát có vá riêng bằng một danh sách nhỏ, trang nộp hồ sơ thì không. Thêm một lỗi cùng chỗ: `che-tep.js` bỏ mất dấu xuống dòng trong đoạn,
  nên "Nguyễn Văn An" xuống dòng "Lớp 3A" dính thành một chữ và tên có trong danh sách KHÔNG được che.
- Cách sửa: `the-thuc.js` ghi các phần cố định theo Nghị định 30/2020/NĐ-CP (so cả dấu), chỉ bỏ qua đúng phần đó, chữ đứng cạnh vẫn được dò tên.
  Che tên có trong bảng mã không đi qua danh sách này. Máy chủ dùng chung danh sách (`the_thuc.py`) cho tin bài và trang Soát; lời nhắc AI có thêm phần giải nghĩa thể thức.
- Phép thử chặn tái phát: `kiem-thu/test_che_ten_trinh_duyet.py::test_the_thuc_khong_phai_ten` (có các ca tên học sinh nằm sát phần thể thức).
- Bài học chung: báo nhầm nhiều cũng là lỗi an toàn, vì người dùng sẽ bỏ qua cả cảnh báo đúng. So chữ tiếng Việt phải giữ dấu khi văn bản có dấu.
- PR: #43

## 11. Tự đánh giá: hai nguồn lệch nhau thì web tự chọn một; ý báo "Chưa có" dù ý bên cạnh đang có minh chứng (28/12/2026)
- Triệu chứng: chạy AI thật 3 tiêu chí (42 ý). (a) Kế hoạch và tin bài ghi hai ngày khác nhau cho cùng một chuyến đi, web tạm dùng một ngày và viết vào báo cáo.
  (b) Một ý ghi "Chưa có" trong khi kế hoạch và tin bài của đúng việc đó đang dùng ở ý khác. (c) Một ý của năm nay lấy kế hoạch của năm học trước làm minh chứng.
- Nguyên nhân gốc: (a) `lech.dung` luôn có giá trị nên câu viết, trang và tệp Word đều dùng số đó dù chưa ai chọn. (b) `_doc_lai` bỏ hết minh chứng sai rồi dừng, không thử minh chứng của ý khác;
  `_dung_chung` chỉ xét khi tên hồ sơ trùng chữ với ý. (c) Việc loại hồ sơ năm trước chỉ nằm trong lời nhắc cho AI.
- Cách sửa: (a) `hien`, `chu_y`: chưa ai chọn thì chương trình thay chỗ đó bằng "........" và ghi nguồn nào nói gì; danh sách "Chỗ cần điền" ở cuối trang và cuối tệp Word; người điền thì chương trình đặt thẳng vào ô, không gọi AI.
  (b) `_nguon_chung`: ý trống được xét với mọi minh chứng đang dùng, cả lúc tìm lẫn lúc đọc lại. (c) `_ke_hoach_nam_cu`: chương trình tự loại, trừ khi thông tư đòi so với năm trước hoặc duy trì qua các năm. `uoc_tinh` tính lại theo 3 lần đo 28/12.
- Phép thử chặn tái phát: `kiem-thu/test_tu_danh_gia.py::test_nguon_lech_thi_de_trong`, `::test_mat_het_minh_chung_thi_tim_bu`, `::test_ke_hoach_nam_truoc_khong_dung_cho_nam_nay`; chạy trang và tệp Word với 1.000 hồ sơ và 3.600 tin giả. Đã chạy lại với AI thật 28/12 (một tiêu chí 12 ý): ba lỗi trên đã hết.
- Tái phát 28/12/2026: lần chạy thật đó lộ ra ô trống che luôn ngày của một hoạt động khác diễn ra cùng ngày, và một chỗ lệch AI thấy ở hai ý thì hiện hai dòng để điền.
  Nay `_cau_nguon_khac` để yên câu chỉ dẫn minh chứng khác; `_gop_lech` gộp chỗ lệch cùng giá trị, cùng nguồn. Phép thử thêm: `::test_o_trong_khong_che_viec_khac_cung_ngay`.
- Bài học chung: không biết chắc thì để trống và nói rõ vì sao, không chọn hộ người dùng.
- PR: #40, #41

## 10. Tự đánh giá: kế hoạch viết như việc đã làm, mức và câu viết nói hai điều khác nhau (24/12/2026)
- Triệu chứng: chạy AI thật 3 tiêu chí (42 ý). Hai ý chỉ có bản kế hoạch mà câu đọc như việc đã làm ("Sau mỗi kì giám sát, ... cùng rút kinh nghiệm").
  Một ý xếp "Mới có kế hoạch" nhưng câu lại kể hoạt động đã tổ chức, kèm mã minh chứng của ý khác. Số tiền web báo trước chỉ bằng khoảng 40% tiền thật.
- Nguyên nhân gốc: (a) bước viết và bước cắt câu đều do AI, chương trình không xét câu dựa vào loại hồ sơ nào; bước cắt có thể xóa mất chữ "Kế hoạch ... đề ra".
  (b) `soat_van` thấy mã của ý khác thì chỉ tô cam, vẫn giữ câu. (c) `uoc_tinh` tính theo lần đo đầu, trước khi có dò lại, đối chiếu và đọc lại.
- Cách sửa: `_ro_ke_hoach`: câu chỉ dựa vào kế hoạch mà không nhắc tới kế hoạch thì chương trình thêm "Theo kế hoạch", câu có chữ "đã" thì cảnh báo cho người xem;
  `_bo_ma_la`: bỏ mã, bỏ câu của ý khác và hiện câu đã bỏ; `_doc_lai`: AI nhận có minh chứng về việc đã làm thì không hạ xuống "Mới có kế hoạch"; `uoc_tinh`, `uoc_doc_lai` tính lại theo 5 lần đo thật.
- Phép thử chặn tái phát: `kiem-thu/test_tu_danh_gia.py::test_ke_hoach_khong_bi_viet_nhu_da_lam`, `::test_co_viec_da_lam_thi_khong_ha_thanh_ke_hoach`. Đã chạy lại với AI thật 28/12: câu dựa vào kế hoạch đều ghi rõ là kế hoạch; số tiền báo trước vẫn thấp hơn thật khoảng 20–30% (xem mục 11).
- Bài học chung: điều gì chương trình biết chắc (loại hồ sơ, mã thuộc ý nào) thì chương trình tự quyết, không để AI nhớ hộ.
- PR: #39

## 9. Tự đánh giá: tin bài đúng việc chỉ hiện ở ý khác, và có câu bị cụt (24/12/2026)
- Triệu chứng: chạy AI thật một tiêu chí 28 ý. Ý "Phòng cháy chữa cháy" ghi thiếu tập huấn, trong khi tin bài tập huấn phòng cháy đang là minh chứng của ý khác. Một câu khác dừng ở "theo yêu cầu của".
- Nguyên nhân gốc: (a) mỗi ý chỉ được xét với nguồn tìm bằng từ khóa của riêng nó, tin bài chỉ lấy 3 bài đứng đầu và không ưu tiên tên bài; ý đã có "Một phần" thì không được dò lại.
  (b) Đoạn văn đưa cho AI bị cắt cứng ở 1.200 chữ cái nên có thể dừng giữa câu, và không bước nào nhận ra câu cụt. Phần (b) là suy từ mã nguồn, chưa xem lại được đoạn gốc trên web thật.
- Cách sửa: `web_truong.tim_tin` ưu tiên bài có tên nói đúng việc; `_dung_chung` xét thêm minh chứng của ý khác khi tên khớp, chỉ thay khi kết quả tốt hơn;
  `chu.cat_gon` cắt ở cuối câu; `_sua_cut` bỏ vế dở dang (chỉ bớt chữ), không sửa được thì cảnh báo "có câu bị cụt".
- Phép thử chặn tái phát: `kiem-thu/test_tu_danh_gia.py::test_minh_chung_y_khac_co_ten_dung_viec`, `::test_cau_khong_bi_cut`, `::test_tin_co_ten_dung_viec_duoc_uu_tien`. Đã chạy lại với AI thật 24/12: ý phòng cháy có tin bài tập huấn, không còn câu cụt (ý từng bị cụt lần này không có minh chứng nên phần (b) chưa được thử thẳng).
- Tái phát 24/12/2026: báo cáo ghi thiếu hoạt động thể chất, thẩm mỹ và kênh thông tin với phụ huynh, trong khi website trường có tin hội thao, văn nghệ, họp phụ huynh.
  Lần sửa trên chỉ giúp khi tin đã nằm ở ý khác hoặc tên tin trùng từ khóa; ý "Một phần" vẫn không được dò lại và AI không biết website có những tin gì.
  Nay `_do_lai` xét mọi ý chưa "Có", cho AI xem tên mọi tin bài của năm học (tối đa 400) kèm phần còn thiếu, rồi AI gọi đúng tin. Phép thử thêm: `::test_y_mot_phan_van_duoc_do_lai_theo_ten_tin`; chạy trang với 1.000 hồ sơ và 3.600 tin giả. Đã chạy lại với AI thật 28/12: các ý đó đã dùng tin hội thao, văn nghệ, họp phụ huynh.
- Bài học chung: chữ đưa cho AI không được cắt giữa câu; minh chứng tìm được ở một chỗ phải dùng được cho cả báo cáo.
- PR: #37, #39

## 8. Tự đánh giá: hồ sơ có trong kho mà ý vẫn báo "Chưa tìm thấy minh chứng nào" (24/12/2026)
- Triệu chứng: chạy AI thật một tiêu chí 28 ý. Có ý chỉ có kế hoạch thì ghi "Một phần", ý khác cùng loại lại ghi "Chưa có" và không hiện tên kế hoạch nào, dù chính kế hoạch đó đang dùng ở ý bên cạnh.
- Nguyên nhân gốc: `tu_danh_gia._kiem_xet` xóa sạch nguồn AI đã trích mỗi khi AI ghi "chua"; lời nhắc không có mức riêng cho "mới có kế hoạch" nên AI lúc ghi thế này, lúc ghi thế kia.
  Ngoài ra chỉ tìm một lượt theo từ khóa AI đoán, không cho AI biết kho đang có hồ sơ gì.
- Cách sửa: thêm mức "Mới có kế hoạch" do chương trình quyết theo loại văn bản (không tùy lượt AI), luôn giữ tên hồ sơ; thêm lượt dò lại (`_do_lai`): AI xem tên hồ sơ trong kho rồi đổi từ khóa, chỉ thay khi kết quả tốt hơn.
- Phép thử chặn tái phát: `kiem-thu/test_tu_danh_gia.py::test_chi_co_ke_hoach_thi_noi_ro`, `::test_do_lai_y_chua_co`; chạy trang với 1.000 hồ sơ giả. Chưa chạy lại với AI thật.
- Bài học chung: chương trình bỏ dữ liệu AI trả về thì phải để lại dấu vết cho người xem; quy tắc phân loại rõ ràng thì để chương trình quyết.
- Tái phát 24/12/2026: ý "Quy trình xử lý sự cố" chỉ có kế hoạch mà vẫn "Một phần". Lần sửa trên còn nghe AI: AI bảo ý "chỉ cần văn bản" thì chương trình thôi không hạ; bước đọc lại và nút bỏ minh chứng cũng không xét lại mức.
  Nay `_chot_muc` xét theo loại hồ sơ và lời thông tư ở cả ba chỗ. AI chỉ được nói thêm khi thông tư nhắc tới kế hoạch; mức người đã chọn tay thì giữ. Phép thử thêm: `::test_con_lai_toan_ke_hoach_thi_ha_muc`. Phần này chưa chạy với AI thật.
  Giới hạn: một bản kế hoạch có đoạn kể việc đã làm vẫn bị xếp "Mới có kế hoạch", người dùng sửa mức bằng tay.
- PR: #36, #38

## 7. Soát trước khi nộp: "AI chưa đọc được 1/1 phần", và không thấy ngoặc vuông chưa điền (24/12/2026)
- Triệu chứng: lần đầu chạy AI thật với 2 văn bản và 7 minh chứng (đều là bản quét). AI chạy 1 lần rồi hỏng, trang vẫn hiện dòng xanh "Không còn chỗ nào web cho là phải sửa".
  Báo cáo còn nguyên "[kênh: ...]" của mẫu nhưng chương trình không báo.
- Nguyên nhân gốc: (a) `soat.ai_soat` vẫn để trần 8.000 token ra, giống lỗi mục 5; lần sửa mục 5 chỉ sửa ở `tu_danh_gia`. (b) Tesseract đọc dấu `]` thành `|` nên `RE_NGOAC` không khớp.
  (c) `soat_ket_qua.html` hiện dòng xanh mà không xét AI đã đọc xong chưa.
- Cách sửa: dùng chung trần `tu_danh_gia.TOI_DA` và nhận ra khi bị cắt; `RE_NGOAC` chấp nhận dấu đóng đọc nhầm khi trong ngoặc có dấu ba chấm; còn lỗi thì không hiện dòng xanh.
- Phép thử chặn tái phát: `kiem-thu/test_soat.py::test_ai_tra_loi_bi_cat`, `::test_ngoac_vuong_trong_ban_quet`. Mẫu ngoặc đã thử lại trên trang quét thật; phần AI chưa chạy lại với AI thật.
- Bài học chung: sửa một lỗi thì tìm ngay các chỗ khác gọi AI cùng kiểu; không hiện lời yên tâm khi việc kiểm tra chưa chạy xong.
- PR: #35

## 6. AI viết lại thì thêm câu không có trong minh chứng (23/12/2026)
- Triệu chứng: chạy thật bước đọc lại, một ý được viết lại có thêm câu "Kế hoạch năm học ... đặt mục tiêu ..." dù hồ sơ được trích không nói vậy. Web vẫn báo mọi con số khớp.
- Nguyên nhân gốc: `tu_danh_gia.soat_van` chỉ soát con số và mã, không soát nội dung; lời nhắc viết lại không đưa câu cũ nên AI viết mới từ đầu.
- Cách sửa: `_doi_chieu`: AI khác lượt phải chỉ ra lời trích làm căn cứ cho từng câu, chương trình kiểm lời trích có thật; câu không có căn cứ thì bỏ,
  câu nói rộng thì chỉ được cắt chữ (`_chi_cat` kiểm). Câu đã bỏ hiện ra cho người xem. Viết lại phải sửa trên câu cũ.
- Phép thử chặn tái phát: `kiem-thu/test_tu_danh_gia.py::test_cau_bia_bi_bo` (dữ liệu giả; chưa chạy lại với AI thật).
- Bài học chung: soát số và mã chưa đủ; mọi câu AI viết phải truy được về một đoạn nguyên văn.
- PR: #34

## 5. AI đọc lại cả báo cáo thì báo "AI không trả về JSON" (23/12/2026)
- Triệu chứng: bấm "AI đọc lại cả báo cáo" trên web thật (11 ý đã viết), chờ khoảng 40 giây rồi báo lỗi trên. AI giả khi thử không gặp.
- Nguyên nhân gốc: `tu_danh_gia._goi` cho tối đa 8.000 token ra, tính cả phần AI suy nghĩ; nhật ký ghi đúng 8.000 token nên câu trả lời bị cắt.
- Cách sửa: nâng trần lên 24.000 và thời gian chờ theo trần đó; `ai._goi_claude` báo riêng khi bị cắt; lần đọc lại hỏng thì lần sau vẫn xét đủ mọi ý.
- Phép thử chặn tái phát: `kiem-thu/test_tu_danh_gia.py::test_ai_bi_cat_giua_chung`.
- Bài học chung: AI giả không bao giờ trả lời dài như AI thật; trần token phải để dư nhiều lần và phải nhận ra khi câu trả lời bị cắt.
- PR: #33

## 4. Báo cáo tự đánh giá: ý này dùng số 04, ý khác vẫn viết 05 (23/12/2026)
- Triệu chứng: chạy AI thật với tiêu chí 2.2 (20 ý, 24 hồ sơ): ý 1.3 báo đúng hai nguồn lệch số và chọn 04, nhưng ý 2.4 trích cùng hồ sơ đó vẫn viết 05.
- Nguyên nhân gốc: `app/kho/tu_danh_gia.py` xét chỗ lệch riêng trong từng ý, mỗi ý viết riêng nên ý khác không biết số đã chọn.
- Cách sửa: `lan_lech` áp chỗ lệch cho mọi ý trích cùng số, cùng hồ sơ, cùng cụm chữ quanh số (số giống nhau nhưng nghĩa khác thì không đụng);
  người chọn số một lần, mọi ý đổi theo. Thêm bước AI đọc lại cả báo cáo sau khi viết.
- Phép thử chặn tái phát: `kiem-thu/test_tu_danh_gia.py::test_lech_so_ap_dung_cho_moi_y` (dữ liệu giả 48 giáo viên; chưa chạy lại với AI thật).
- Bài học chung: việc chia nhỏ cho AI làm từng phần thì phải có một bước nhìn lại toàn bộ.
- PR: #32

## 3. Đọc bản quét kẹt hàng phút khi hai người cùng nạp (23/12/2026)
- Triệu chứng: lộ ra khi chạy thử GĐ16: hai bản quét đọc cùng lúc thì mỗi trang mất hơn 60 giây (một mình chỉ 1,8 giây), web chậm theo.
- Nguyên nhân gốc: Tesseract tự mở nhiều luồng (OpenMP); hai tiến trình cùng chạy thì tranh nhau lõi máy và gần như đứng yên.
- Cách sửa: `app/kho/ocr.py` đặt `OMP_THREAD_LIMIT=1`. Đo trên máy 4 lõi: hai bản cùng lúc còn 1,8 giây mỗi trang, một bản không chậm đi.
- Phép thử chặn tái phát: `kiem-thu/test_soat.py::test_hai_ban_quet_cung_luc` (code cũ treo, code mới đạt).
- Bài học chung: chương trình ngoài chạy từ web phải thử cả khi hai người dùng cùng lúc.
- PR: #31

## 2. Bản quét: số hiệu viết tay đọc sai, ngày ký lấy nhầm, số La Mã thành chữ (18/12/2026)
- Triệu chứng: nạp 24 kế hoạch/báo cáo PDF đã ký (bản quét) lên Tủ hồ sơ trên mây: hồ sơ 469 hiện "462/KH-ĐĐ", 432 hiện "432/KH-UBND";
  hồ sơ 470 ngày ký 16/10/2023 (thật 16/11/2026); 194, 477 cũng lấy ngày của văn bản "Căn cứ"; ở Sổ sự kiện "giải II/III" hiện "giải H/IH";
  tiêu đề vài hồ sơ không dấu (lấy từ tên tệp) vì "KẺ HOẠCH", "BÁOCÁO." không nhận ra.
- Nguyên nhân gốc: `app/kho/dat_ten.py` tìm dòng "Số:" trên cả trang OCR ở 300 dpi, số viết tay đọc sai thì lấy số "Căn cứ ... số 385/KH-UBND"
  hoặc "(Kèm theo Kế hoạch số ...)"; `_ngay` lấy ngày đầu tiên thấy trong 4.000 ký tự (thường là ngày của văn bản Căn cứ) khi OCR đọc "l6"
  thay "16"; `ocr.py` không sửa chữ OCR nào; tên loại văn bản chỉ so đúng nguyên chữ có dấu.
- Cách sửa: OCR riêng góc trên trái trang 1 ở 400 dpi (`ocr.doc_goc_trai`), số hiệu chỉ lấy ở đó hoặc phần đầu văn bản; OCR và tên tệp
  vênh nhau, hay số không đọc ra, thì lấy số tên tệp và nhờ Haiku nhìn ảnh góc đọc lại (`ai.doc_so_hieu_trong_anh`, ~0,0002 USD/lần).
  Ngày ký lấy ở dòng "<nơi>, ngày ..." phần đầu, bỏ mọi ngày đứng sau "Căn cứ/Thực hiện/số X/". `ocr.sua_chu_ocr`: số La Mã đọc nhầm
  (H→II, IH/Ill→III, V1→VI) chỉ sau giải/hạng/phần/mục/học kỳ... hoặc đầu mục viết HOA; chữ số trong "ngày..tháng..năm" (l→1, O→0);
  "Ð"→"Đ". Lời nhắc đọc hiểu dặn Haiku viết đúng số La Mã. Tên loại văn bản so sau khi bỏ dấu, bỏ khoảng trắng và rác đầu dòng.
- Phép thử chặn tái phát: `kiem-thu/test_so_hieu_la_ma.py` (12 bài, dữ liệu dựng theo bản quét thật). Đã chạy thật OCR trên 10 PDF thật
  của trường (/mnt/project-files/ho-so-chay-thu/): 10/10 đúng số hiệu, 9/9 đúng ngày ký (PL2 không có ngày).
- Bài học chung: với bản quét, chỉ đọc một trường thông tin ở đúng vị trí của nó trên trang (số hiệu ở góc trái, ngày ở dòng nơi-ngày),
  không tìm trên cả trang; số nào OCR và nguồn khác (tên tệp) vênh nhau thì đánh dấu để kiểm, không đoán.
- PR: #28

## 1. Nạp Excel HS báo "Maximum call stack size exceeded" (13/12/2026)
- Triệu chứng: ở trang Dữ liệu trường, nạp tệp học sinh thật 858 dòng (11 cột, tiêu đề ở hàng 6) thì trình duyệt báo lỗi trên, không nạp được.
- Nguyên nhân gốc: hàm `b64` trong `app/static/che-ten/bang-ma.js` gọi `String.fromCharCode(...mảng)` trên cả bảng mã đã mã hóa.
  Khi bảng mã vượt khoảng 120 KB (~900 em), số đối số vượt giới hạn ngăn xếp của Chromium.
- Cách sửa: đổi chuỗi theo từng khúc 32 KB (`String.fromCharCode.apply(null, a.subarray(i, i + 0x8000))`).
- Phép thử chặn tái phát: `kiem-thu/test_che_ten_trinh_duyet.py::test_bang_ma_1500_em` (tạo, lưu, khóa, mở lại bảng mã 1.500 em giả ~240 KB trong Chromium thật; đã thử: code cũ báo đúng lỗi này, code mới đạt). Lưu ý: 900 em không có số định danh (~160 KB) chưa đủ làm lỗi hiện ra.
- Bài học chung: không trải (`...`) mảng lớn vào lời gọi hàm và không đệ quy theo số dòng; mọi tính năng nạp tệp phải thử với dữ liệu giả cỡ thật, đủ cột, và lớn hơn thật (≥ 1.500 dòng) trước khi giao.
- PR: #23
