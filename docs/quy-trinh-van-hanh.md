# 1. Quy định chung

## 1.1 Mục đích

Bộ quy trình này thống nhất trình tự phối hợp giữa các bộ phận Kinh doanh, Kỹ thuật, Kho, Mua hàng, Kế toán và Ban Giám đốc trên **Hệ thống quản trị vận hành LewuTech Ops**. Mục tiêu:
- Mọi nghiệp vụ có chứng từ trên hệ thống và người chịu trách nhiệm rõ ràng.
- Tồn kho, vị trí thiết bị và số liệu kế toán luôn khớp với thực tế.

## 1.2 Phạm vi áp dụng

Áp dụng cho toàn bộ cán bộ, nhân viên Công ty TNHH LewuTech tham gia các hoạt động: mua hàng, nhập – xuất – điều chuyển kho, triển khai lắp đặt, bảo hành, hỗ trợ sự cố, kiểm kê, hạch toán và quản trị hệ thống.

## 1.3 Định nghĩa và chữ viết tắt

| Từ viết tắt | Diễn giải |
|---|---|
| BGĐ | Ban Giám đốc |
| KD / QLKD | Nhân viên kinh doanh / Quản lý kinh doanh |
| KTV / TNKT | Kỹ thuật viên / Trưởng nhóm kỹ thuật |
| TKT / TKCN | Thủ kho tổng / Thủ kho chi nhánh |
| KT | Kế toán |
| PR / PO | Yêu cầu mua hàng / Đơn đặt hàng |
| WO KD / WO KT | Work Order kinh doanh / Work Order kỹ thuật |
| NCC / KH | Nhà cung cấp / Khách hàng |
| KK / ADJ | Phiếu kiểm kê / Phiếu điều chỉnh tồn (ADJ-IN thừa, ADJ-OUT thiếu) |
| SLA | Cam kết thời gian phản hồi, xử lý |
| TB | Thuê bao — một kênh / đường truyền / dịch vụ đang cung cấp cho khách hàng |
| YC | Yêu cầu xuất kho lập trên WO kỹ thuật |
| POP | Điểm tập trung mạng nơi thuê bao đấu nối |

## 1.4 Nguyên tắc chung

1. **Không có chứng từ trên hệ thống thì không xuất, nhập hay di chuyển hàng.** Trường hợp khẩn cấp phải lập bù chứng từ trong ngày làm việc.
2. Mỗi thiết bị có serial phải được **quét / chọn đúng serial thực tế** ở mọi lần nhập, xuất, điều chuyển, lắp đặt, thu hồi. Hệ thống không tự gán serial thay người dùng.
3. **Mỗi dịch vụ cung cấp cho khách hàng là một thuê bao có mã.** Kinh doanh khai báo mã thuê bao khi tạo WO kinh doanh; Kỹ thuật chỉ nghiệm thu khi dịch vụ đã có mã.
4. Người nhận hàng **kiểm đếm trước khi bấm Chấp nhận**. Hàng sai hoặc thiếu thì **Từ chối** và ghi lý do.
5. Chứng từ đã duyệt hoặc đã xác nhận không tự ý sửa. Sai số lượng do nhập liệu: chỉ TKT/BGĐ sửa bằng chức năng ✏ (bắt buộc lý do). Chênh lệch thực tế: xử lý qua **kiểm kê (QT-06)**.
6. Các mốc thời gian trong bộ quy trình là mặc định đề xuất. Mốc nào đã cấu hình trên hệ thống (SLA ticket, SLA báo giá) thì theo cấu hình hiện hành.

## 1.5 Danh mục quy trình

| Mã | Tên quy trình | Bộ phận chủ trì |
|---|---|---|
| QT-01 | Mua hàng và nhập kho | Mua hàng – Kho |
| QT-02 | Xuất kho và điều chuyển vật tư, thiết bị | Kho |
| QT-03 | Bán hàng và triển khai lắp đặt | Kinh doanh – Kỹ thuật |
| QT-04 | Thu hồi, bảo hành (RMA) và thay thế thiết bị | Kỹ thuật – Kho |
| QT-05 | Tiếp nhận và xử lý sự cố (Ticket) | Kỹ thuật – NOC |
| QT-06 | Kiểm kê và điều chỉnh tồn kho | Kho – Kế toán |
| QT-07 | Hạch toán, đối chiếu MISA và khóa sổ tháng | Kế toán |
| QT-08 | Quản lý danh mục vật tư, thiết bị | Kho – Kế toán |
| QT-09 | Quản lý tài khoản và phân quyền | Quản trị hệ thống |
| QT-10 | Cập nhật phần mềm và sao lưu dữ liệu | Quản trị hệ thống |
| QT-11 | Tiếp nhận yêu cầu từ portal khách hàng | Kinh doanh – CSKH – Kỹ thuật |
| QT-12 | Quản lý thuê bao, cước và công nợ khách hàng | Kinh doanh – Kế toán – NOC |
| QT-13 | Kế hoạch chỉ tiêu và báo cáo kinh doanh | Quản lý KD – BGĐ |

# 2. QT-01 – Mua hàng và nhập kho

**Mục đích:** bảo đảm mọi khoản mua có đề nghị, có phê duyệt, nhập kho đúng số lượng và serial, hóa đơn và thanh toán khớp đơn hàng.

**Phạm vi:** mua vật tư, thiết bị, công cụ dụng cụ nhập kho.

![Lưu đồ QT-01 – Mua hàng và nhập kho](images/qt01.png)

| Bước | Nội dung công việc | Thực hiện | Kết quả / Chứng từ trên hệ thống |
|---|---|---|---|
| 1 | Lập **Yêu cầu mua (PR)**: vật tư, số lượng, lý do, thời gian cần | Bộ phận có nhu cầu / TKT | PR – trạng thái Đã gửi duyệt |
| 2 | Xem xét, **duyệt** hoặc **từ chối** PR (ghi lý do) | BGĐ | PR Đã duyệt / Từ chối |
| 3 | Chuyển PR thành **PO**: chọn NCC, đơn giá, VAT, kho nhận, ngày giao; **Xác nhận** PO và gửi NCC | Mua hàng / TKT | PO Đã xác nhận |
| 4 | Nhận hàng: đối chiếu phiếu giao với PO, kiểm tra chủng loại, tình trạng; ghi nhận **Nhận hàng** | TKT | Phiếu nhận hàng (GR); PO Nhận một phần / Đã nhận đủ |
| 5 | **Nhập kho theo PO**: quét từng serial, nhập số lô, xác nhận nhập | TKT | Phiếu nhập kho (IN) – cộng tồn |
| 6 | Lập **Hóa đơn NCC** theo PO (số, ngày hóa đơn); xác minh khớp số lượng, đơn giá | KT | Hóa đơn NCC Đã xác minh |
| 7 | Duyệt hóa đơn | BGĐ / KT trưởng | Hóa đơn Đã duyệt |
| 8 | **Thanh toán** theo điều khoản, ghi nhận trên hệ thống | KT | Phiếu thanh toán; Công nợ NCC giảm |
| 9 | Hàng lỗi/sai: lập **Trả hàng NCC** (kèm serial), xác nhận xuất trả | TKT – Mua hàng | Phiếu trả hàng; phiếu xuất (OUT) |

**Kiểm soát:**
- Không nhập kho khi chưa có PO đã xác nhận, trừ hàng tặng hoặc tồn đầu kỳ (nhập thủ công, ghi rõ lý do).
- Số lượng trên hóa đơn không được vượt phần PO chưa lập hóa đơn (hệ thống kiểm tra tự động).

**Hồ sơ lưu:** PR, PO, phiếu giao hàng NCC (đính kèm), phiếu nhập kho, hóa đơn, chứng từ thanh toán.

# 3. QT-02 – Xuất kho và điều chuyển vật tư, thiết bị

**Mục đích:** kiểm soát hàng rời kho, xác định được thiết bị đang ở kho nào và do ai giữ.

**Phạm vi:** cấp vật tư, thiết bị từ Kho Tổng cho kho chi nhánh và kho KTV; xuất dùng nội bộ, tiêu hao, thanh lý.

![Lưu đồ QT-02 – Xuất kho và điều chuyển](images/qt02.png)

| Bước | Nội dung công việc | Thực hiện | Kết quả / Chứng từ |
|---|---|---|---|
| 1 | Đề nghị cấp vật tư: theo WO được giao thì lập **Yêu cầu xuất kho** ngay trên WO kỹ thuật (chủng loại + số lượng; không cần thì bấm *Bỏ qua*); theo định mức tồn kho KTV thì ghi trong chứng từ gốc | TNKT / KTV / TKCN | Yêu cầu xuất kho (YC-…) – kho nhận thông báo |
| 1a | Thủ kho mở **Kho vật tư › Yêu cầu xuất kho**, bấm **Xuất kho** (phiếu xuất điền sẵn kho xuất, kho KTV, WO, danh sách cần xuất) hoặc **Từ chối** kèm lý do; xuất một phần thì xuất tiếp hoặc **Đóng** yêu cầu | Thủ kho | Yêu cầu Xuất một phần / Đã xuất đủ / Từ chối |
| 2 | Lập **phiếu xuất**: kho xuất, kho nhận (kho cha ↔ kho con trực tiếp), chứng từ gốc; quét serial, nhập số lượng / số mét cáp | TKT / TKCN | Phiếu OUT – **Đang chuyển** |
| 3 | Bàn giao hàng kèm phiếu (in từ hệ thống nếu cần ký) | Thủ kho | Phiếu in có chữ ký |
| 4 | Kiểm đếm, **Chấp nhận** trên web/app; sai hoặc thiếu thì **Từ chối** kèm lý do | Kho nhận / KTV | Phiếu Đã xác nhận (cộng tồn kho nhận) hoặc hoàn về kho xuất |
| 5 | Xuất dùng/tiêu hao/thanh lý (không có kho nhận): ghi rõ mục đích trong ghi chú, chứng từ gốc | Thủ kho (BGĐ duyệt với thanh lý) | Phiếu OUT Đã xác nhận |

**Kiểm soát:**
- Phiếu **Đang chuyển** quá 2 ngày làm việc: thủ kho xuất liên hệ bên nhận để xác nhận hoặc từ chối.
- Thủ kho theo dõi mục **Đã xuất khỏi Kho Tổng (chưa lắp)** trên Dashboard kho hằng tuần.
- Yêu cầu xuất kho của WO còn *Chờ xuất / Xuất một phần* thì **WO chưa nghiệm thu được**. KTV đã dùng hàng có sẵn trong kho mình thì người lập **Hủy** yêu cầu (hoặc thủ kho **Đóng**) để kho không xuất thừa.
- Thủ kho xử lý yêu cầu xuất kho trong **1 ngày làm việc**; không xuất được thì **Từ chối** kèm lý do.

**Hồ sơ lưu:** phiếu xuất/điều chuyển (bản in có ký nhận nếu bàn giao trực tiếp).

# 4. QT-03 – Bán hàng và triển khai lắp đặt

**Mục đích:** chuẩn hóa luồng từ báo giá đến lắp đặt, nghiệm thu, đấu nối thuê bao; bảo đảm mỗi dịch vụ có mã thuê bao, thiết bị lắp đúng serial thực tế và vật tư được ghi nhận đúng khách hàng, hợp đồng.

![Lưu đồ QT-03 – Bán hàng và triển khai](images/qt03.png)

| Bước | Nội dung công việc | Thực hiện | Kết quả / Chứng từ |
|---|---|---|---|
| 1 | Tạo/cập nhật khách hàng, **địa điểm lắp đặt** (có Tỉnh/TP), người liên hệ, **Hồ sơ pháp nhân**. Hệ thống chặn trùng MST, cảnh báo tên gần giống — khách đã có thì liên hệ Sales đang phụ trách | KD | Hồ sơ KH |
| 2 | Lập **báo giá**: mỗi dòng chọn **địa điểm** (kênh 2 đầu: A – B), **hình thức tính cước** (hàng tháng / trả trước N tháng / một lần); gửi duyệt | KD | Báo giá Chờ duyệt |
| 3 | Duyệt báo giá (SLA 24 giờ kể từ khi lập) | QLKD / BGĐ | Báo giá Đã duyệt |
| 4 | Gửi báo giá cho KH (SLA 48 giờ), ghi nhận KH chấp nhận / từ chối | KD | Báo giá Đã gửi → KH chấp nhận |
| 5 | Lập **hợp đồng từ báo giá đã duyệt** (Bên A tự điền từ Hồ sơ pháp nhân; bản tiếng Anh tự dịch — kiểm tra ô nền vàng). Viễn thông: **Hợp đồng mẫu + Phụ lục 01** (bảng giá, thiết bị), xuất Word; dịch vụ khác: tải lên hợp đồng tự soạn. Nhập đủ **ngày bắt đầu / hết hạn**. Trình duyệt, ký với KH (≤ 14 ngày từ khi KH chấp nhận), tải bản ký, **Xác nhận đã ký** → **Hiệu lực**. Giá trị hợp đồng tự tính theo chu kỳ từng dòng: thu 1 lần + cước tháng × số tháng + gói chu kỳ (năm) × số chu kỳ | KD – QLKD | Hợp đồng Hiệu lực + file |
| 6 | Lập **WO kinh doanh** triển khai: hợp đồng Hiệu lực, địa điểm, loại dịch vụ, account; khung **Thuê bao & đấu nối dịch vụ**: **mã thuê bao** (trống = hệ thống cấp), **dòng dịch vụ trong hợp đồng**, **Có / Không có thiết bị**. Không có bước duyệt | KD | WO KD *Chờ bắt đầu*; **thuê bao Chờ đấu nối**; WO KT tự sinh (đúng loại dịch vụ) |
| 7 | Bấm **Bắt đầu** WO KD khi triển khai | KD | WO KD Đang thực hiện |
| 8 | **Gán KTV** (chỉ Điều phối / TNKT / BGĐ / Quản trị). KTV / TNKT lập **Yêu cầu xuất kho** trên WO KT (hoặc *Bỏ qua* nếu đã có hàng trong kho KTV); kho xuất theo QT-02, KTV **Chấp nhận** phiếu | Điều phối / TNKT / KTV / Thủ kho | WO KT đã gán; YC Đã xuất đủ; hàng trong kho KTV |
| 9 | Thi công: **Bắt đầu**, chụp ảnh hiện trường, lập **biên bản bàn giao** có ký KH, tải lên WO | KTV | WO Đang thực hiện; đính kèm đủ |
| 10 | **Nghiệm thu**: thuê bao khóa sẵn mã KD đã khai; nhập **thông số kỹ thuật** (công nghệ, POP, thiết bị kết cuối, port, VLAN, IP, PPPoE); **chọn đúng serial thực tế** của từng thiết bị trong kho KTV; khai vật tư, cáp. Hệ thống chặn khi: chưa có mã thuê bao, YC xuất kho chưa xong, thiếu ảnh / biên bản, sai lựa chọn Có / Không có thiết bị | KTV | WO KT **Hoàn thành**; thiết bị *Đã lắp đặt* gắn mã TB + số HĐ; **thuê bao Đang hoạt động** (ngày đấu nối = ngày nghiệm thu); WO KD Hoàn thành |
| 11 | **Happy call** (người gọi không phải KTV của WO): hài lòng 1–5, dịch vụ ổn định, KTV đúng hẹn, thái độ, vệ sinh. Không liên hệ được ≥ 3 lần → TNKT / Điều phối đóng "không liên hệ được". KH chưa hài lòng → TNKT / Điều phối xử lý | Điều phối / NOC / TNKT | WO KT **Đã đóng** |
| 12 | NOC rà thông số thuê bao (POP, thiết bị kết cuối, port, VLAN, IP) còn trống, bổ sung trên trang thuê bao; KD / KT kiểm tra gói cước, cước tháng đúng dòng hợp đồng (**↻ Lấy từ hợp đồng** nếu lệch) | NOC – KD – KT | Thuê bao đủ thông tin, sẵn sàng lập cước (QT-12) |

**Kiểm soát:**
- Mỗi dòng báo giá / hợp đồng phải đúng **hình thức tính cước**: *cước hàng tháng*, *trả trước theo chu kỳ* (năm = 12 tháng, thu 1 lần mỗi chu kỳ) hay *thu một lần, không lặp lại* (lắp đặt, thiết bị, gói trọn gói) — sai hình thức thì giá trị hợp đồng, doanh thu và kỳ cước sai theo.
- Không có báo giá được duyệt thì không lập hợp đồng; mỗi báo giá một hợp đồng. Gia hạn dùng nút **Gia hạn** (lưu lịch sử); thay đổi giá / dịch vụ lập **phụ lục** — phụ lục đã ký được cộng dồn vào giá trị hợp đồng gốc.
- Hợp đồng viễn thông luôn có Phụ lục 01 kèm theo, trình duyệt / ký cùng.
- KD chỉ xác nhận đã ký cho khách mình phụ trách, sau khi có bản ký của KH.
- **WO KD triển khai bắt buộc khai mã thuê bao và lựa chọn Có / Không có thiết bị ngay khi tạo.** Mã thuê bao do KD đặt (hoặc hệ thống cấp); Kỹ thuật không tự tạo / tự đặt mã. Chọn sai Có / Không có thiết bị thì KD sửa trên WO KD trước khi nghiệm thu.
- **Nghiệm thu chỉ dùng thiết bị đang nằm trong kho KTV và phải chọn đúng serial thực tế đã lắp**; serial trên biên bản bàn giao phải trùng serial chọn trên hệ thống. Không có hàng trong kho KTV thì không nghiệm thu — chờ kho xuất (QT-02).
- Happy call không ảnh hưởng KPI triển khai: KPI tính tới thời điểm nghiệm thu.
- Doanh thu tính theo WO KD (giá trị dòng dịch vụ / phần còn lại của hợp đồng, chưa VAT); không lập WO KT ngoài luồng cho công việc thuộc hợp đồng.

**Hồ sơ lưu:** báo giá, hợp đồng ký, WO KD, WO KT (ảnh hiện trường, biên bản bàn giao/nghiệm thu), thuê bao.

# 5. QT-04 – Thu hồi, bảo hành (RMA) và thay thế thiết bị

**Mục đích:** quản lý thiết bị trả về từ khách, thiết bị lỗi và thay thế, không để thất lạc thiết bị.

![Lưu đồ QT-04 – Thu hồi, bảo hành, thay thế](images/qt04.png)

| Bước | Nội dung công việc | Thực hiện | Kết quả / Chứng từ |
|---|---|---|---|
| 1 | Xác định trường hợp: KH thanh lý hợp đồng (thu hồi), thiết bị lỗi (bảo hành), cần thay ngay (thay thế) | TNKT / KD | WO hoặc ticket liên quan |
| 2a | **Thu hồi**: lập phiếu thu hồi, quét serial, nhận về kho | KTV / Thủ kho | Phiếu thu hồi (REC); serial Đã thu hồi |
| 2b | **Thay thiết bị cho thuê bao**: chọn thiết bị cũ và thiết bị mới. Thay khi xử lý sự cố: KTV khai trên **WO sự cố** của ticket (QT-05) | KTV / Thủ kho | Phiếu REC (cũ) + OUT (mới); thiết bị mới Đã lắp đặt |
| 3 | Kiểm tra tình trạng thiết bị thu hồi: tái sử dụng, bảo hành hay thanh lý | Kỹ thuật / RMA | Kết luận kỹ thuật |
| 4 | Lập **phiếu RMA**, gửi NCC/hãng; theo dõi đến khi Sửa xong / Thay thế | RMA | RMA ticket |
| 5 | Nhận thiết bị sau bảo hành về kho; thiết bị hỏng không sửa được thì thanh lý (BGĐ duyệt) | Thủ kho | Phiếu nhập / xuất thanh lý |

**Hồ sơ lưu:** phiếu thu hồi, biên bản thu hồi có ký KH, phiếu RMA, chứng từ NCC.

# 6. QT-05 – Tiếp nhận và xử lý sự cố (Ticket)

**Mục đích:** tiếp nhận, xử lý sự cố của khách hàng đúng cam kết SLA.

![Lưu đồ QT-05 – Xử lý sự cố](images/qt05.png)

| Bước | Nội dung công việc | Thực hiện | Kết quả / Chứng từ |
|---|---|---|---|
| 1 | Tiếp nhận phản ánh (điện thoại, email, giám sát mạng), **tạo ticket**, chọn mức ưu tiên P1–P4 | NOC / Điều phối | Ticket mới; hạn phản hồi & khắc phục tự tính theo bảng SLA |
| 2 | **Phân công** người xử lý | Điều phối / TNKT | Ticket đã gán |
| 3 | Phản hồi KH trong hạn phản hồi; chẩn đoán, xử lý từ xa. Cần xử lý tại chỗ: **hẹn lịch** với KH (KH yêu cầu giờ muộn → tích *KH yêu cầu*, SLA tạm dừng trong khoảng chờ) và **tạo WO sự cố** giao KTV (được tạo nhiều WO cho nhiều điểm / nhiều KTV / xử lý lại) | Người xử lý / Điều phối | Nhật ký xử lý; lịch hẹn; WO sự cố |
| 3a | KTV xử lý tại chỗ, chụp ảnh; **hoàn tất WO sự cố**: kết quả, nguyên nhân, thiết bị thay thế (thu hồi về kho KTV / lắp mới từ kho KTV — chọn đúng serial), lắp thêm thiết bị (chọn thuê bao của KH trong danh sách), RMA thiết bị lỗi, vật tư tiêu hao, cáp | KTV | Phiếu REC + OUT; phiếu RMA; ticket Đã khắc phục khi WO cuối cùng hoàn tất |
| 4 | Không xử lý kịp hoặc ảnh hưởng diện rộng: **nâng mức** (escalate) | Người xử lý / TNKT | Ưu tiên tăng một bậc |
| 5 | **Happy call** sau khi WO sự cố hoàn tất (không phải KTV của WO): KH hài lòng (≥ 3★ và dịch vụ ổn định) → WO đóng, **ticket tự đóng**; chưa hài lòng → WO đóng, **ticket mở lại** để xử lý tiếp; không liên hệ được ≥ 3 lần → TNKT / Điều phối đóng WO, đóng ticket thủ công | Điều phối / NOC / TNKT | WO sự cố Đã đóng; ticket Đã đóng / mở lại |
| 6 | Theo dõi vi phạm SLA trên Dashboard hỗ trợ, phân tích nguyên nhân sự cố lặp lại | TNKT | Báo cáo tháng |

**Kiểm soát:**
- Dời lịch phải có lý do; chỉ tạm dừng SLA khi KH yêu cầu thời gian, có ghi nhận trên ticket.
- Happy call không ảnh hưởng KPI xử lý: SLA khắc phục tính tới lúc ticket *Đã khắc phục* / WO hoàn tất.
- Thiết bị thay tại hiện trường phải khai trên WO sự cố (đúng serial); thiết bị lỗi thu hồi về kho KTV, chuyển RMA hoặc về Kho Tổng theo QT-04.
- Người xử lý dùng **Tra cứu thuê bao** (mã TB, account, PPPoE, IP, serial…) để xác định ngay dịch vụ, POP, thiết bị kết cuối, port, VLAN của khách trước khi chẩn đoán.

**Hồ sơ lưu:** ticket, nhật ký xử lý, lịch hẹn, WO sự cố (ảnh, kết quả), phiếu thu hồi / xuất, phiếu RMA.

# 7. QT-06 – Kiểm kê và điều chỉnh tồn kho

**Mục đích:** bảo đảm tồn kho trên hệ thống khớp thực tế; mọi điều chỉnh có lý do và được phê duyệt.

**Tần suất:** Kho Tổng kiểm kê định kỳ **hằng tháng** (trước ngày khóa sổ của Kế toán); kho chi nhánh và kho KTV **hằng quý** hoặc đột xuất khi bàn giao, nghỉ việc, có nghi vấn.

![Lưu đồ QT-06 – Kiểm kê và điều chỉnh tồn](images/qt06.png)

| Bước | Nội dung công việc | Thực hiện | Kết quả / Chứng từ |
|---|---|---|---|
| 1 | Thông báo lịch kiểm kê, **tạm dừng nhập/xuất** kho kiểm kê | Thủ kho / TNKT | Thông báo |
| 2 | **Lập phiếu kiểm kê** (chốt sổ) theo kho, toàn kho hoặc theo nhóm hàng | Thủ kho | Phiếu KK – Đang kiểm kê |
| 3 | **Đếm thực tế**: quét từng serial (app quét liên tục), nhập số lượng vật tư, đo từng cuộn cáp | Thủ kho (+ Kế toán chứng kiến) | Số đếm trên phiếu KK |
| 4 | Rà soát dòng lệch, tìm nguyên nhân, chọn **lý do** cho từng dòng | Thủ kho | Lý do: Mất / Hỏng / Thừa / Sai số liệu / Khác |
| 5 | **Gửi duyệt**; in **biên bản kiểm kê** (Excel), ký xác nhận | Thủ kho – Kế toán | Phiếu KK Chờ duyệt; biên bản ký |
| 6 | **Duyệt** (hệ thống lập ADJ-IN / ADJ-OUT, cập nhật tồn) hoặc **Trả lại** để đếm lại | BGĐ | Phiếu KK Đã duyệt; phiếu ADJ |
| 7 | Xử lý trách nhiệm hàng mất/hỏng theo quy chế; hạch toán điều chỉnh (QT-07) | BGĐ – Kế toán | Quyết định xử lý; chứng từ MISA |

**Kiểm soát:**
- Serial thừa đang ở trạng thái lắp đặt, bảo hành hoặc đang chuyển phải được xử lý trước khi gửi duyệt (hệ thống chặn).
- Không điều chỉnh tồn ngoài chức năng kiểm kê.

**Hồ sơ lưu:** phiếu kiểm kê, biên bản kiểm kê có chữ ký, phiếu ADJ, quyết định xử lý chênh lệch.

# 8. QT-07 – Hạch toán, đối chiếu MISA và khóa sổ tháng

**Mục đích:** đưa chứng từ phát sinh trên hệ thống vào MISA SME đầy đủ, không trùng lặp; giá vốn và lợi nhuận khớp sổ kế toán.

![Lưu đồ QT-07 – Hạch toán và khóa sổ](images/qt07.png)

| Bước | Nội dung công việc | Thực hiện | Thời điểm |
|---|---|---|---|
| 1 | Thiết lập một lần: tài khoản mặc định, TK kho và mã kho MISA theo nhóm hàng, ghép mã vật tư/NCC, phương pháp tính giá (bình quân cuối kỳ), tồn đầu kỳ | KT | Khi bắt đầu sử dụng |
| 2 | Xuất **Chứng từ mua hàng** (hóa đơn NCC đã xác minh/duyệt) và nhập vào MISA | KT | Hằng tuần |
| 3 | Xuất **Phiếu xuất kho** (vật tư WO đã nghiệm thu, xuất tiêu hao) và **Chuyển kho** | KT | Hằng tuần |
| 4 | Sau kiểm kê tháng được duyệt: xuất **Điều chỉnh kiểm kê** | KT | Sau QT-06 |
| 5 | Trên MISA: chạy **Tính giá xuất kho** cho tháng | KT | Ngày làm việc đầu tháng sau |
| 6 | Đối chiếu báo cáo **Nhập – xuất – tồn (giá trị)** trên hệ thống với *Tổng hợp nhập xuất tồn* MISA; xử lý chênh lệch | KT | Như trên |
| 7 | Lập **Báo cáo lợi nhuận gộp** theo hợp đồng/khách hàng/tháng trình BGĐ | KT | Trước ngày 10 tháng sau |
| 8 | Cập nhật **tồn đầu kỳ** mới khi có điều chỉnh lớn trên MISA (nếu cần) | KT | Khi phát sinh |

**Kiểm soát:**
- Luôn dùng chế độ **Chỉ chứng từ chưa xuất** và **Đánh dấu đã xuất** để không nhập trùng.
- Cảnh báo "chưa ghép mã MISA" phải được xử lý trước khi nhập vào MISA.

**Hồ sơ lưu:** file Excel đã xuất (lưu theo tháng), báo cáo đối chiếu, báo cáo lợi nhuận đã trình duyệt.

# 9. QT-08 – Quản lý danh mục vật tư, thiết bị

**Mục đích:** danh mục thống nhất, không trùng mã, không trùng tên; đúng nhóm quản lý (serial / số lượng / cáp).

| Bước | Nội dung công việc | Thực hiện |
|---|---|---|
| 1 | Đề nghị tạo mã mới (tên chuẩn, nhóm, đơn vị tính, danh mục) | Kho / Mua hàng |
| 2 | Kiểm tra cảnh báo trùng; nếu đã có mã tương đương thì dùng mã cũ | Người tạo mã |
| 3 | Tạo mã trên hệ thống; khai **Mã MISA** nếu khác (QT-07) | TKT / KT |
| 4 | Hằng tháng chạy **⚠ Kiểm tra trùng**, gộp/ngừng dùng mã thừa không còn tồn | TKT – KT |

**Quy tắc đặt tên:** *Loại thiết bị + Hãng + Model + Thông số chính*, ví dụ "ONT GPON ZTE F670L", "Cáp quang 4FO treo". Đơn vị đếm được (Cái, Bộ, Chiếc) chỉ dùng số nguyên.

# 10. QT-09 – Quản lý tài khoản và phân quyền

| Bước | Nội dung công việc | Thực hiện |
|---|---|---|
| 1 | Trưởng bộ phận đề nghị cấp/thay đổi/khóa tài khoản (họ tên, bộ phận, vai trò, kho phụ trách) | Trưởng bộ phận |
| 2 | Tạo tài khoản đúng **vai trò**; gán **kho** (thủ kho, KTV, trưởng nhóm); tùy chỉnh module nếu cần | Quản trị hệ thống |
| 3 | Giao mật khẩu ban đầu; người dùng đổi mật khẩu ở lần đăng nhập đầu (trên app) | Quản trị – Người dùng |
| 4 | Nhân sự nghỉ việc/chuyển bộ phận: khóa tài khoản trong ngày; kho KTV phải kiểm kê, bàn giao (QT-06) trước khi khóa | Trưởng bộ phận – Quản trị |
| 5 | Rà soát danh sách tài khoản và nhật ký hoạt động hằng quý | Quản trị hệ thống |

**Phân quyền theo vai trò:** do Quản trị cấu hình ở *Cấu hình chung › Phân quyền* theo đề nghị của Trưởng bộ phận (thay đổi ghi nhật ký hoạt động):
- module của từng vai trò;
- chức năng **Chăm sóc khách hàng** (tạo / phân công / xử lý / đóng ticket, tạo WO sự cố, leo thang, happy call);
- chức năng **Thuê bao** (xem / tra cứu, tạo & khai báo mã, sửa dịch vụ, sửa cước, sửa thông số kỹ thuật, chặn / mở, thanh lý). Mặc định: chỉ Kinh doanh (khách mình phụ trách), QLKD, BGĐ tạo / khai báo / đổi mã thuê bao; Kỹ thuật, NOC chỉ sửa thông số kỹ thuật; Kế toán sửa cước, chặn / mở.

Mỗi KTV phải được gán **kho cá nhân** trước khi nhận WO (nghiệm thu chỉ dùng hàng trong kho này).

**Nguyên tắc:** cấp quyền tối thiểu đủ dùng; không dùng chung tài khoản; vai trò "Chỉ xem" cho người cần tra cứu.

# 11. QT-10 – Cập nhật phần mềm và sao lưu dữ liệu

| Bước | Nội dung công việc | Thực hiện |
|---|---|---|
| 1 | Thay đổi phần mềm được thực hiện qua Pull Request trên GitHub; PR mô tả nội dung, cách kiểm thử, việc cần làm khi triển khai | Phát triển |
| 2 | Duyệt và merge PR; với app di động, chờ bản build Android thành công | Quản trị hệ thống |
| 3 | **Sao lưu CSDL** trước khi cập nhật bản có thay đổi dữ liệu | Quản trị hệ thống |
| 4 | Cập nhật máy chủ: `cd /opt/wms && git pull && sudo systemctl restart wms` (bắt buộc khởi động lại — thiếu bước này trang mới có thể trống), kiểm tra `/api/v1/ping`; người dùng tải lại trang bằng **Ctrl + F5** | Quản trị hệ thống |
| 5 | Thực hiện các bước triển khai ghi trong PR (script dữ liệu: chạy thử, xem kết quả, rồi mới `--apply`) | Quản trị hệ thống |
| 6 | Thông báo người dùng về chức năng mới; phát hành APK mới (mục Releases) | Quản trị hệ thống |
| 7 | Sao lưu tự động hằng ngày (CSDL + thư mục uploads), giữ tối thiểu 14 bản; thử khôi phục định kỳ hằng quý | Quản trị hệ thống |

**Bảo mật:** khóa Firebase, mật khẩu CSDL, khóa phiên đăng nhập không lưu trong mã nguồn hay gửi qua kênh chat, email. Khóa nghi bị lộ phải thu hồi và tạo lại ngay.

# 12. QT-11 – Tiếp nhận yêu cầu từ portal khách hàng

**Phạm vi:** yêu cầu khách gửi qua portal (`/portal`) hoặc app điện thoại *LewuTech CSKH* (cùng dữ liệu): mua dịch vụ, dùng thử, báo sự cố, khiếu nại, góp ý. **Thời hạn phản hồi đầu tiên:** trong giờ làm việc ≤ 4 giờ; sự cố theo SLA ticket.

| Bước | Nội dung công việc | Thực hiện |
|---|---|---|
| 1 | Nhận thông báo (chuông / app) khi có tài khoản mới hoặc yêu cầu mới; mở **Kinh doanh › Yêu cầu từ portal** | Quản lý KD / Điều phối |
| 2 | Kiểm tra thông tin khách; với khách mới bấm **Tạo / liên kết khách hàng CRM** (trùng MST thì hệ thống tự liên kết khách hàng có sẵn). Khách cũ: liên kết tài khoản ở thẻ *Tài khoản khách hàng* (theo mã KH / MST) | Quản lý KD |
| 3 | Phân công người phụ trách, chuyển trạng thái **Đang xử lý** | Quản lý KD / Điều phối |
| 4 | Mua dịch vụ / dùng thử: tư vấn, khảo sát, lập báo giá theo QT-03 | Sales phụ trách |
| 5 | Báo sự cố: khách đã liên kết → hệ thống tự tạo ticket; chưa liên kết → xác minh rồi bấm **Tạo ticket**; xử lý theo QT-05 | Điều phối / NOC / KTV |
| 6 | Khiếu nại / góp ý: xác minh, đề xuất xử lý, trình BGĐ nếu cần | Quản lý KD / BGĐ |
| 7 | **Trả lời khách** trong ô phản hồi (khách nhận email + xem trên portal), chuyển **Đã xử lý** hoặc **Từ chối** (ghi rõ lý do) | Người phụ trách |
| 8 | Theo dõi điểm đánh giá hài lòng; khiếu nại / đánh giá ≤ 2 sao được rà soát trong họp tuần | Quản lý KD |

# 13. QT-12 – Quản lý thuê bao, cước và công nợ khách hàng

**Mục đích:** mọi dịch vụ đang cung cấp có thuê bao đúng thông tin; cước tháng lập đủ, đúng kỳ; công nợ được theo dõi và xử lý chặn / mở kịp thời.

| Bước | Nội dung công việc | Thực hiện | Kết quả / Chứng từ |
|---|---|---|---|
| 1 | Khai báo thuê bao khi tạo WO KD (QT-03 bước 6): mã, dòng dịch vụ hợp đồng, Có / Không thiết bị | KD | Thuê bao *Chờ đấu nối* |
| 2 | Nghiệm thu → thuê bao **Đang hoạt động**, ngày đấu nối = ngày nghiệm thu; KTV nhập thông số kỹ thuật | KTV | Thuê bao đủ thông tin kỹ thuật |
| 3 | Rà thông tin hằng tuần: thuê bao thiếu gói cước / cước tháng (dùng **↻ Lấy từ hợp đồng**), thiếu POP / thiết bị kết cuối / port / VLAN (NOC bổ sung) | KD – NOC | Danh sách thuê bao đầy đủ |
| 4 | Đầu tháng: **Lập kỳ cước** tháng trước (Thuê bao & cước › Cước & công nợ), kiểm tra dòng *Nháp*, sửa / xóa nếu sai, **Xác nhận tất cả nháp** | KT | Cước tháng đã xác nhận → vào công nợ |
| 5 | Ghi nhận khuyến mại / điều chỉnh / phí một lần (có lý do) | KT | Dòng điều chỉnh |
| 6 | Ghi nhận **thanh toán** khi nhận tiền (hợp đồng / trả chung, số UNC); nhập nhầm thì **Hủy** kèm lý do | KT | Thanh toán; công nợ giảm |
| 7 | Theo dõi **Tồn thu & gợi ý chặn** hằng tuần: nợ quá hạn ≥ số ngày cài đặt (mặc định 30) → KD liên hệ khách; quá hạn không thanh toán → **Chặn 1 chiều / 2 chiều** (QLKD / BGĐ / KT thực hiện trên hệ thống, NOC chặn trên thiết bị mạng) | KT – KD – NOC | Thuê bao chặn; lý do tự ghi lịch sử |
| 8 | Khách thanh toán xong → **Mở chặn** trên trang thuê bao; NOC mở trên thiết bị | KT / QLKD – NOC | Thuê bao Đang hoạt động |
| 9 | Khách ngừng dịch vụ: **Thanh lý** thuê bao (ngày thanh lý tính cước theo ngày dùng), thu hồi thiết bị theo QT-04 | QLKD / BGĐ – KTV | Thuê bao Đã thanh lý; phiếu thu hồi |

**Kiểm soát:**
- Chỉ thuê bao *Đang hoạt động* (đã nghiệm thu / đấu nối) mới vào kỳ cước: cước hàng tháng lập mỗi tháng (tháng đấu nối và tháng thanh lý tính theo ngày); cước trả trước theo chu kỳ (năm = 12 tháng) lập 1 lần đầu mỗi chu kỳ tính từ tháng đấu nối; dịch vụ thu một lần không lập cước.
- Mọi lần chặn / mở / tạm ngưng / thanh lý / đổi mã / sửa cước đều bắt buộc lý do và lưu lịch sử trên thuê bao.
- Đổi mã thuê bao chỉ KD / QLKD / BGĐ; thiết bị và WO đang gắn mã cũ tự cập nhật theo.

**Hồ sơ lưu:** thuê bao (lịch sử), kỳ cước đã xác nhận, chứng từ thanh toán, giải trình thanh toán theo khách hàng / hợp đồng.

# 14. QT-13 – Kế hoạch chỉ tiêu và báo cáo kinh doanh

**Mục đích:** giao chỉ tiêu rõ ràng theo tháng / quý / năm cho từng nhân viên, theo dõi tiến độ trên Dashboard kinh doanh và đánh giá định kỳ.

| Bước | Nội dung công việc | Thực hiện | Thời điểm |
|---|---|---|---|
| 1 | Xây dựng kế hoạch năm: doanh thu, giá trị HĐ ký mới, khách hàng mới — toàn công ty và từng nhân viên | QLKD – BGĐ | Tháng 12 năm trước |
| 2 | Nhập chỉ tiêu trên hệ thống: Dashboard kinh doanh › **🎯 Thiết lập chỉ tiêu** — chọn nhân viên, nhập cả năm rồi **Chia đều 12 tháng** hoặc phân bổ theo mùa vụ từng tháng | QLKD | Trước ngày 05/01 |
| 3 | Nhân viên theo dõi tiến độ của mình: tab **Tổng quan** (kỳ Tháng), **KPI nhân viên** | KD | Hằng tuần |
| 4 | Họp giao ban tuần: tab **Tổng quan** (Cần xử lý ngay: báo giá chờ duyệt, WO quá hạn, HĐ sắp hết hạn), tab **Báo giá & SLA** | QLKD | Hằng tuần |
| 5 | Báo cáo tháng: Dashboard kỳ *Tháng*, **⬇ Xuất Excel** (bảng tháng/quý/năm + KPI nhân viên) trình BGĐ; nhân viên dưới 80% chỉ tiêu giải trình và đề xuất biện pháp | QLKD | Trước ngày 05 tháng sau |
| 6 | Đánh giá quý / năm: kỳ *Quý* / *Năm*, so cùng kỳ năm trước; điều chỉnh chỉ tiêu các tháng còn lại nếu BGĐ duyệt | QLKD – BGĐ | Tuần đầu quý sau |

**Kiểm soát:**
- Doanh thu tính theo WO kinh doanh (chưa VAT, theo ngày tạo WO); giá trị HĐ ký mới theo ngày ký hợp đồng gốc (gồm phụ lục đã ký). Số liệu chỉ đúng khi WO KD gắn đúng hợp đồng / dòng dịch vụ và hợp đồng có đủ bảng giá.
- Chỉ QLKD / BGĐ / Quản trị đặt chỉ tiêu; Sales chỉ xem số liệu và chỉ tiêu của mình.

**Hồ sơ lưu:** file kế hoạch năm đã duyệt, báo cáo tháng (Excel xuất từ Dashboard), biên bản đánh giá quý.

# 15. Biểu mẫu và hồ sơ

| Biểu mẫu / Hồ sơ | Nguồn | Lưu tại |
|---|---|---|
| PR, PO (in/xuất từ hệ thống) | Mua hàng | Hệ thống + bản ký (nếu có) |
| Phiếu nhập kho / xuất kho / điều chuyển | Kho vật tư › Phiếu nhập/xuất › In/PDF | Hệ thống + bản ký |
| Biên bản bàn giao / nghiệm thu | Đính kèm WO | Hệ thống |
| Biên bản kiểm kê | Kiểm kê kho › Biên bản Excel | Bản ký lưu Kế toán |
| File chứng từ xuất MISA | Kế toán › Kết nối MISA | Thư mục kế toán theo tháng |
| Báo cáo lợi nhuận gộp | Kế toán › Giá vốn & lợi nhuận › Excel | Kế toán, trình BGĐ |
| Báo cáo kinh doanh tháng / quý | Dashboard kinh doanh › Xuất Excel | QLKD, trình BGĐ |
| Giải trình thanh toán, tồn thu | Thuê bao & cước › Cước & công nợ › Excel | Kế toán |
