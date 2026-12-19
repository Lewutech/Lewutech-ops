# 1. Giới thiệu chung

## 1.1 Mục đích tài liệu

Tài liệu này hướng dẫn cán bộ, nhân viên Công ty TNHH LewuTech sử dụng **Hệ thống quản trị vận hành LewuTech Ops** trên trình duyệt web và ứng dụng di động. Hệ thống gồm các phân hệ: **Kinh doanh** (khách hàng, báo giá, hợp đồng, WO kinh doanh, doanh thu, chỉ tiêu KPI), **Thuê bao & cước**, **Kỹ thuật** (WO kỹ thuật, nghiệm thu, bảo hành), **Chăm sóc khách hàng** (ticket sự cố, happy call, tra cứu thuê bao, portal khách hàng), **Kho vật tư**, **Mua hàng**, **Kế toán**, cùng **Trao đổi nội bộ** (chat) và **ứng dụng di động**.

> Phiên bản tài liệu: cập nhật **18/12/2026**, theo hệ thống sau bản cập nhật PR #100.

Trình tự công việc giữa các bộ phận (ai làm, làm khi nào, cần duyệt gì) được quy định tại **Bộ quy trình vận hành (LWT-QT-01)**. Tài liệu này chỉ hướng dẫn thao tác trên hệ thống.

## 1.2 Đối tượng sử dụng

| Vai trò trên hệ thống | Bộ phận | Phân hệ chính |
|---|---|---|
| Quản trị (admin) | Phòng CNTT | Toàn bộ, quản trị người dùng và hệ thống |
| Ban Giám đốc (director) | Ban Giám đốc | Toàn bộ, phê duyệt |
| Kinh doanh / Quản lý KD | Phòng Kinh doanh | Kinh doanh (CRM), Thuê bao & cước, Dashboard & chỉ tiêu KPI |
| Thủ kho tổng / Thủ kho chi nhánh | Kho | Kho vật tư, Mua hàng (thủ kho tổng), Kiểm kê |
| Điều phối / Trưởng nhóm KT / Kỹ thuật viên / NOC / RMA | Phòng Kỹ thuật | WO kỹ thuật, nghiệm thu, bảo hành; Chăm sóc khách hàng (ticket, happy call, tra cứu thuê bao) |
| Kế toán | Phòng Kế toán | Mua hàng, Cước & công nợ, Kết nối MISA, Giá vốn & lợi nhuận |
| Chỉ xem (viewer) | Theo phân công | Xem, không sửa |

## 1.3 Quy ước trong tài liệu

- **Chữ đậm**: tên nút, menu hoặc ô nhập trên màn hình.
- Ký hiệu **›**: đường dẫn menu, ví dụ **Kho vật tư › Phiếu nhập / xuất**.
- Hình minh họa chụp từ dữ liệu thử nghiệm. Số liệu trên hệ thống thật sẽ khác.

> Tài liệu đi kèm: **Bộ quy trình vận hành (LWT-QT-01)** — ai làm gì, khi nào, kiểm soát gì. Tài liệu này hướng dẫn thao tác trên màn hình.

> Lưu ý: Mỗi tài khoản chỉ thấy những menu và nút thuộc quyền của mình. Nếu không thấy một chức năng được mô tả trong tài liệu, hãy liên hệ Quản trị hệ thống để kiểm tra phân quyền.

# 2. Bắt đầu sử dụng

## 2.1 Truy cập và đăng nhập

1. Mở trình duyệt (Chrome, Edge, Safari bản mới) và truy cập địa chỉ hệ thống do Phòng CNTT cung cấp.
2. Nhập **Tên đăng nhập** và **Mật khẩu**, bấm **Đăng nhập**.
3. Sau khi đăng nhập, hệ thống mở **Trang chủ** (toàn màn hình, không có menu trái): lời chào, nút **Tạo nhanh**, khối **Việc của tôi** (việc đang chờ anh/chị xử lý), **Mở gần đây** và các **phân hệ** bạn được phép dùng — Kinh doanh, Thuê bao & cước, Kỹ thuật, Chăm sóc khách hàng, Kho vật tư, Mua hàng, Kế toán, Danh mục, Hệ thống. Bấm một phân hệ để vào trang chính của phân hệ đó; các chức năng con nằm ở menu trái (xem mục 2.2).
4. **Tự đăng xuất:** nếu không thao tác (bấm, gõ, cuộn) trong **5 phút**, hệ thống tự đăng xuất. Trước 1 phút sẽ có thông báo kèm nút **Tiếp tục làm việc**. Đang mở nhiều tab thì thao tác ở bất kỳ tab nào cũng được tính. **App di động** cũng tự đăng xuất sau 5 phút không chạm màn hình hoặc gõ phím (kể cả khi để app chạy nền hoặc tắt app); mở lại app sẽ phải đăng nhập lại.

Không chia sẻ tài khoản cho người khác. Mọi thao tác thêm, sửa, xóa, duyệt đều được ghi vào **Nhật ký hoạt động** kèm tên người thực hiện.

## 2.2 Giao diện chung

- **Trang chủ**: bấm logo **LW**, mục **Trang chủ** đầu menu hoặc biểu tượng ngôi nhà trên thanh tiêu đề để quay lại. Trang chủ gồm:
  - **Tạo nhanh**: nút mở thẳng hộp thoại tạo mới theo quyền (Khách hàng, Báo giá, WO kinh doanh, Ticket sự cố, WO kỹ thuật, Nhập kho, Xuất kho, Đề nghị mua);
  - **Việc của tôi**: số việc đang chờ anh/chị (quá hạn xếp đầu, màu đỏ); bấm một ô để mở đúng danh sách đã lọc; ô số 0 hiện mờ;
  - **Mở gần đây**: các trang / chứng từ vừa mở trên trình duyệt này;
  - **Phân hệ**: lối vào từng nhóm chức năng.
- **Thanh tiêu đề** (trên cùng): hiện vị trí trang hiện tại (*Nhóm / Trang*); nút ẩn/hiện menu ở bên trái.
- **Bấm thẳng để xem**: ở mọi danh sách, **bấm vào bất kỳ chỗ trống nào của dòng** (hoặc vào mã chứng từ màu xanh) để mở chứng từ — không cần tìm nút **Xem**. Giữ **Ctrl** (Mac: **⌘**) khi bấm để mở ở tab mới. Mã chứng từ trong các bảng tổng hợp (Phiếu gần đây, Báo giá gần đây, WO/Ticket trên trang khách hàng, Doanh thu, Giá vốn…) cũng bấm được; loại không có trang riêng (phiếu nhập/xuất, PR, PO, hóa đơn NCC) mở ngăn **Xem nhanh** bên phải. Ở danh mục (sản phẩm, NCC, người dùng, nhóm dịch vụ, liên hệ, địa điểm…), bấm vào dòng là mở form sửa. Các nút trong dòng (Duyệt, Xóa, In…) vẫn hoạt động như cũ; muốn sao chép chữ thì bôi đen như bình thường.
- **Quay lại nhanh**: nút **← Quay lại** trên thanh tiêu đề (mọi trang trừ Trang chủ). Nếu anh/chị mở trang từ một trang khác trong hệ thống, nút đưa về đúng trang trước (giữ bộ lọc); nếu mở trực tiếp, trang chi tiết về danh sách, trang danh sách về Trang chủ. Trên đường dẫn của trang chi tiết, bấm tên danh sách (vd **Báo giá**) để về danh sách. Phím tắt của trình duyệt **Alt + ←** cũng dùng được.
- **Nút thao tác của trang** (góc phải, ngang tên trang) theo một quy ước chung:
  - nút **màu chủ đạo** là việc chính của trang (vd **+ Nhập kho**, **+ Tạo WO**);
  - khi trang có từ 2 việc "tạo mới" trở lên, các việc này gom vào nút **＋ Tạo mới ▾** (vd trang khách hàng: Liên hệ, Báo giá, WO kinh doanh);
  - nút ít dùng (Xuất Excel, Import…) và nút **Xóa** nằm trong nút **⋯** (Thao tác khác); Xóa luôn ở cuối, chữ đỏ.
- **Tab lọc**: một số danh sách lọc theo trạng thái bằng hàng tab có số đếm (vd **WO kỹ thuật**: Tất cả · Chờ xử lý · Đang thực hiện · Chờ happy call · Hoàn thành…; **Mua hàng**: PR · PO · Nhận hàng · Hóa đơn · Trả hàng · Công nợ NCC).
- **Trên điện thoại**: các thẻ thông tin xếp 1 cột; bảng rộng vuốt ngang trong khung của bảng, trang không bị tràn.
- **Menu bên trái**: chia theo nhóm **Kinh doanh** (khách hàng → báo giá → hợp đồng → WO kinh doanh → doanh thu), **Thuê bao & cước**, **Kỹ thuật**, **Chăm sóc khách hàng** (ticket, happy call, yêu cầu từ portal), **Kho vật tư**, **Mua hàng**, **Kế toán**, **Danh mục**, **Hệ thống**. Bấm tên nhóm để thu gọn hoặc mở rộng. Mô tả ngắn của từng mục hiện khi rê chuột.
- **Số việc chờ** (nhãn đỏ cạnh mục menu, tự cập nhật 2 phút / lần): WO chưa gán KTV hoặc WO của tôi, ticket chưa phân công / tôi đang xử lý, happy call chờ gọi, yêu cầu xuất kho, hàng đang chuyển đến, báo giá / PR chờ duyệt, yêu cầu portal mới — chỉ tính việc thuộc quyền của anh/chị. Rê chuột lên nhãn để xem chi tiết. Nhóm đang thu gọn hiện tổng số việc ở tên nhóm.
- **Trao đổi nội bộ** (biểu tượng bong bóng chat trên thanh tiêu đề, hoặc mục **Trao đổi nội bộ** đầu menu): nhắn tin trực tiếp giữa các bộ phận — xem mục 2.4.
- **Ô tìm nhanh** (phím tắt **Ctrl + K**) ở đầu menu: gõ tên menu để lọc, hoặc gõ **mã chứng từ** (số phiếu, mã PO, mã báo giá, mã WO…) để mở thẳng chứng từ đó.
- **Xem nhanh** (biểu tượng con mắt): nằm cạnh các mã chứng từ trong bảng. Bấm để mở ngăn xem chi tiết mà không rời trang hiện tại.
- **Chuông thông báo** (góc trên bên phải): báo việc được giao, chứng từ chờ duyệt, hàng chuyển đến… Bấm vào một thông báo để mở đúng chứng từ.
- **Giao diện** (biểu tượng bảng màu, cạnh chuông): đổi giao diện sáng/tối và màu chủ đạo.
- Các ô chọn có nhiều lựa chọn đều cho phép **gõ để tìm**.
- Hầu hết danh sách có nút **Xuất Excel**, xuất đúng những dòng đang lọc trên màn hình.

## 2.3 Đổi mật khẩu và đăng xuất

- Đổi mật khẩu: trên app di động, tab **Thêm › Đổi mật khẩu**. Trên web, Quản trị hệ thống đặt lại mật khẩu tại **Hệ thống › Người dùng › Reset mật khẩu**. Đổi mật khẩu sẽ đăng xuất app di động trên mọi thiết bị đang dùng tài khoản đó.
- Đăng xuất: hệ thống tự đăng xuất sau 5 phút không thao tác; muốn đăng xuất ngay thì bấm biểu tượng **Đăng xuất** cạnh tên tài khoản (menu trái) hoặc nút **Đăng xuất** trên Trang chủ. Trên máy dùng chung, luôn đăng xuất khi rời máy.

## 2.4 Trao đổi nội bộ (chat)

Đường dẫn: **Trao đổi nội bộ** (đầu menu) — trang đầy đủ; hoặc biểu tượng 💬 trên thanh tiêu đề — **cửa sổ chat nổi** ngay trên trang đang làm. Số đỏ trên biểu tượng là số tin chưa đọc.

**Cửa sổ chat nổi** (góc phải dưới, có ở mọi trang):
- Bấm 💬 để mở / thu nhỏ; giữ **Ctrl** (Mac: **⌘**) khi bấm để mở trang chat đầy đủ. Đang ở trang chat đầy đủ: bấm **⌄ Thu nhỏ** (góc phải tiêu đề cuộc trò chuyện) hoặc 💬 để quay lại trang đang làm, cuộc trò chuyện mở tiếp ở cửa sổ nổi. Trong cửa sổ: **⌄** thu nhỏ thành thanh nhỏ, **✕** đóng, **⧉** mở toàn trang (tạo nhóm, quản lý thành viên).
- Cửa sổ **giữ nguyên khi chuyển trang**: đang mở cuộc trò chuyện nào thì sang trang khác vẫn mở đúng cuộc đó; đang thu nhỏ thì vẫn thu nhỏ. Tin đang gõ dở được giữ lại.
- Đang đóng cửa sổ mà có tin mới thì **thanh thu nhỏ tự hiện** với người gửi và nội dung tin; viền cam khi có người nhắc đến bạn.
- Ô tìm trong cửa sổ: gõ tên cuộc trò chuyện, hoặc gõ tên đồng nghiệp để nhắn riêng ngay.

**Nhắc tên (@)**: gõ **@** rồi vài chữ của tên → chọn người trong danh sách (↑ ↓, Enter). Trong nhóm có thêm **@Tất cả** để nhắc mọi thành viên. Người được nhắc thấy tên mình tô sáng, tin có viền cam, cuộc trò chuyện có nhãn **@**, và nhận **thông báo ở chuông** (và trên app điện thoại) — kể cả khi đã tắt thông báo cuộc trò chuyện đó.

- **Nhắn riêng**: bấm biểu tượng ✏ › chọn đồng nghiệp (danh sách chia theo bộ phận, gõ để tìm). Mỗi cặp người chỉ có 1 cuộc trò chuyện riêng. Trong thông tin nhóm, bấm 💬 cạnh tên một thành viên để nhắn riêng người đó.
- **Tạo nhóm** (theo bộ phận, dự án, khách hàng…): bấm biểu tượng 👥 › nhập tên, mô tả › chọn thành viên; **Chọn cả bộ phận** để thêm nhanh cả Kinh doanh / Kỹ thuật / Kho / Kế toán / Ban Giám đốc. Người tạo là **trưởng nhóm**.
- **Gửi tin**: gõ nội dung, **Enter** để gửi, **Shift + Enter** xuống dòng. Đính kèm tệp (📎, kéo thả vào khung chat hoặc dán ảnh chụp màn hình; ảnh, PDF, Word, Excel, nén… tối đa 20 MB). Đường dẫn trong tin bấm được (vd dán link WO, báo giá để đồng nghiệp mở ngay).
- **Trả lời có trích dẫn**: rê chuột lên tin (điện thoại: chạm vào tin) › **↩** → ô soạn hiện đoạn trích tin gốc; gửi đi, tin mới kèm khung trích dẫn (người gửi + nội dung tin gốc). Bấm khung trích dẫn để cuộn tới tin gốc (tin gốc nháy sáng). Dùng được cả ở trang chat và cửa sổ nổi.
- **Thả cảm xúc**: rê chuột / chạm vào tin › **😊+** › chọn 👍 ❤️ 😂 😮 😢 🙏 ✅. Cảm xúc hiện dưới tin kèm số người; rê chuột lên để xem ai đã thả. Bấm vào một cảm xúc có sẵn để thả cùng, bấm lại cảm xúc của mình để bỏ.
- **Thu hồi**: rê chuột lên tin của mình › 🗑 (trang chat đầy đủ; tệp đính kèm bị xóa theo).
- **Đã xem**: dưới tin cuối của anh/chị hiện ai đã xem.
- **Thông tin nhóm** (ⓘ): danh sách thành viên; trưởng nhóm đổi tên / mô tả, **thêm người**, mời ra khỏi nhóm; ai cũng **rời nhóm** được (trưởng nhóm rời thì quyền chuyển cho thành viên khác). Biểu tượng 🔔 tắt / bật thông báo của từng cuộc trò chuyện.
- Lọc **Tất cả / Chưa đọc / Nhóm / Cá nhân**, ô tìm theo tên cuộc trò chuyện hoặc nội dung tin cuối.
- Riêng tư: chỉ thành viên mới đọc được tin của cuộc trò chuyện — kể cả Quản trị cũng không xem được nhóm mình không ở trong. Tài khoản *Chỉ xem* đọc được, không gửi được. Tin cập nhật tự động vài giây một lần (không cần tải lại trang). App điện thoại nhân viên chưa có mục chat (dùng trình duyệt trên điện thoại).

# 3. Phân hệ Kho vật tư

## 3.1 Các loại hàng trong kho

| Nhóm | Cách quản lý | Ví dụ | Lưu ý khi nhập/xuất |
|---|---|---|---|
| A – Thiết bị | Theo từng **serial** | ONT, router, switch | Phải quét/nhập đúng serial; số lượng = số serial |
| B – Vật tư | Theo **số lượng** | Đầu nối, dây nhảy, ốc vít | Đơn vị đếm (Cái, Bộ, Chiếc) chỉ nhập số nguyên |
| C – Cáp | Theo **cuộn và mét** | Cáp quang | Nhập/xuất theo chiều dài; ghi rõ cuộn |
| D – Thuê bao đầu vào | Theo **gói thuê bao** | Gói Internet đầu vào | Theo dõi hạn dùng, gia hạn, hủy |

## 3.2 Dashboard kho

Đường dẫn: **Kho vật tư › Dashboard kho**.

![Dashboard kho: tổng quan tồn kho và vị trí thiết bị](images/01_dashboard.jpg)

- **Tổng quan kho vật tư**: thiết bị tồn kho, đã lắp đặt, đã thu hồi, đang bảo hành. Bấm vào từng ô để xem danh sách serial tương ứng.
- **Vị trí thiết bị** (Quản lý, Thủ kho, Kế toán):
  - **Tồn tại Kho Tổng**: thiết bị đang nằm ở Kho Tổng.
  - **Đã xuất khỏi Kho Tổng (chưa lắp)**: thiết bị đang ở kho chi nhánh, kho KTV hoặc đang trên đường chuyển.
  - **Đang trên đường chuyển**: phiếu điều chuyển chưa được bên nhận xác nhận.
  - **Đã lắp đặt tại KH**.
- **Thiết bị theo vị trí**: mỗi kho (kèm tên KTV với kho cá nhân) đang giữ bao nhiêu thiết bị. Bấm vào một dòng để mở tồn kho của kho đó.
- **Tra cứu vị trí thiết bị**: nhập Serial hoặc MAC, bấm **Tra cứu** để biết thiết bị đang ở kho nào, KTV nào giữ, hay đã lắp cho khách nào, kèm lịch sử phiếu.

![Tra cứu vị trí thiết bị theo serial](images/01b_lookup.jpg)

## 3.3 Tồn kho

Đường dẫn: **Kho vật tư › Tồn kho**. Lọc theo kho, nhóm hàng hoặc gõ mã/tên sản phẩm. Bấm ▸ ở dòng thiết bị để xem danh sách serial (SN, MAC, trạng thái, thuê bao). Nút **⬇ Xuất Excel** xuất đúng danh sách đang lọc.

![Màn hình Tồn kho](images/02_stock.jpg)

## 3.4 Phiếu nhập / xuất

Đường dẫn: **Kho vật tư › Phiếu nhập / xuất**.

![Tìm phiếu theo mã thiết bị: các dòng khớp hiện ngay dưới số phiếu](images/03_movements.jpg)

**Tìm kiếm và lọc**
- Ô **Tìm kiếm** nhận số phiếu, chứng từ gốc, ghi chú, **mã/tên thiết bị, serial hoặc MAC**. Kết quả hiển thị các dòng thiết bị khớp ngay dưới số phiếu (dấu ✓).
- Lọc theo **Loại phiếu** (Nhập, Xuất điều chuyển, Xuất dùng, Thu hồi), **Trạng thái**, **Kho**, **Từ ngày – Đến ngày**, hoặc bấm nhanh **Hôm nay / 7 ngày / 30 ngày / Tháng này**.
- Danh sách hiển thị 50 phiếu mỗi trang. **⬇ Xuất Excel** xuất toàn bộ phiếu theo bộ lọc.

**Lập phiếu xuất / điều chuyển** (nút **– Xuất kho**)
1. Chọn **Kho xuất** và **Kho nhận**. Bỏ trống Kho nhận nếu là xuất dùng, tiêu hao hoặc thanh lý. Chỉ điều chuyển được giữa kho cha và kho con trực tiếp.
2. Nhập **Chứng từ gốc** (mã WO, đề nghị…) và ghi chú.
3. Thêm dòng hàng: thiết bị thì quét/chọn serial, vật tư thì nhập số lượng, cáp thì chọn cuộn và số mét.
4. Bấm **✓ Xuất kho**. Phiếu có kho nhận chuyển sang **Đang chuyển** cho đến khi bên nhận xác nhận.

**Nhập kho**: nút **+ Nhập kho** (nhập thủ công) hoặc **Nhập kho theo PO** (xem mục 8.3).

**Phiếu nháp** (cả nhập và xuất): khi chưa đủ thông tin, bấm **💾 Lưu nháp** — phiếu được giữ lại với trạng thái **Nháp** và **chưa ghi tồn kho**. Muốn làm tiếp: ở danh sách (hoặc trong chi tiết phiếu) bấm **✏ Mở nháp** → bổ sung / sửa dòng hàng, kho, chứng từ, ghi chú → bấm **Lưu nháp** để lưu tiếp, hoặc **✓ Nhập kho / ✓ Xuất kho** để gửi (giữ nguyên số phiếu; lúc này hệ thống mới kiểm tra serial, tồn kho và ghi kho). Phiếu nháp không dùng nữa: **🗑 Xóa nháp** (bấm 2 lần). Chỉ người tạo, Thủ kho tổng, BGĐ hoặc Quản trị được mở / gửi / xóa nháp của người khác.

**Nhận hàng chuyển đến**: khi có phiếu chuyển đến kho của mình, người nhận kiểm đếm rồi bấm **Chấp nhận** để cộng tồn, hoặc **Từ chối** (ghi lý do) để hàng hoàn về kho xuất.

**Sửa số lượng dòng phiếu đã lập** (Admin, BGĐ, Thủ kho tổng): mở chi tiết phiếu, bấm **✏** ở dòng cần sửa, nhập số đúng và **lý do**. Hệ thống điều chỉnh tồn theo chênh lệch và ghi nhật ký.

**In / PDF / Excel**: nút **🖨 In/PDF** trên từng phiếu in theo mẫu phiếu nhập/xuất kho.

## 3.5 Yêu cầu xuất kho (theo WO kỹ thuật)

Đường dẫn: **Kho vật tư › Yêu cầu xuất kho** (Thủ kho, BGĐ, Quản trị; Trưởng nhóm KT / Điều phối xem). Thủ kho chi nhánh chỉ thấy yêu cầu xuất từ kho mình.
- Tab **Chờ xuất** liệt kê yêu cầu kỹ thuật lập trên WO: WO, khách hàng, KTV, kho xuất → kho nhận, từng mã với **đã xuất / yêu cầu**.
- **Xuất kho**: mở form *Xuất kho* điền sẵn kho xuất, kho nhận (kho KTV), tham chiếu WO, ghi chú, kèm khung **Cần xuất theo YC-…** (số còn phải xuất). Thủ kho chọn serial / số lượng / cuộn cáp thực tế như phiếu xuất thường rồi **Xuất kho**. Số đã xuất được cộng vào yêu cầu: đủ hết → *Đã xuất đủ*, chưa đủ → *Xuất một phần* (xuất tiếp lần sau). KTV nhận thông báo để **Chấp nhận** phiếu.
- **Từ chối** (khi chưa xuất gì) hoặc **Đóng** (đã xuất một phần, phần còn lại không xuất) — bắt buộc lý do, người yêu cầu nhận thông báo.
- WO **chưa nghiệm thu được** khi yêu cầu xuất kho của WO còn *Chờ xuất* / *Xuất một phần* — xuất đủ, hoặc **Đóng** yêu cầu khi phần còn lại không xuất nữa (KTV dùng hàng có sẵn).
- Lưu ý: phải bấm **Xuất kho** ngay trong form mở từ yêu cầu; *Lưu nháp* rồi mở lại thì phiếu không còn gắn với yêu cầu.

## 3.6 Danh mục vật tư / thiết bị

Đường dẫn: **Danh mục › Sản phẩm / vật tư**.

![Danh mục vật tư có cột Mã](images/04_products.jpg)

**Thêm vật tư mới**: bấm **+ Thêm**, nhập tên, nhóm, đơn vị tính, danh mục. Khi gõ tên, hệ thống gợi ý các vật tư đã có tên giống hoặc gần giống, kèm mã.
- Trùng **mã**: không cho lưu.
- Trùng hoặc gần giống **tên**: hệ thống hỏi **"Vẫn lưu sản phẩm này?"** và liệt kê các mã đã có. Người quản lý quyết định lưu hay dùng mã cũ.

**Kiểm tra trùng toàn danh mục**: nút **⚠ Kiểm tra trùng** liệt kê các nhóm vật tư nghi trùng (mã, tên, tồn, số serial). Bấm vào mã để mở vật tư đó; nút ⧉ sao chép mã. Nên giữ 1 mã và ngừng dùng các mã thừa không còn tồn.

![Báo cáo vật tư nghi trùng](images/05_dup.jpg)

**Nhập từ Excel**: nút **⬆ Import Excel**. Dòng trùng tên bị bỏ qua, trừ khi tích **Vẫn nhập dòng trùng tên**. Dòng có tên gần giống vẫn được nhập nhưng được liệt kê để kiểm tra lại.

## 3.7 Kiểm kê kho

Đường dẫn: **Kho vật tư › Kiểm kê kho** (trên app: tab **Kho › Kiểm kê kho**).

![Danh sách phiếu kiểm kê](images/07_stocktakes.jpg)

**Bước 1 – Lập phiếu**: bấm **+ Lập phiếu kiểm kê**, chọn kho, chọn nhóm hàng (bỏ trống = toàn kho), bấm **Lập phiếu & chốt sổ**. Hệ thống ghi lại số sổ sách tại thời điểm này. Mỗi kho chỉ có 1 phiếu đang mở. Trong thời gian đếm, hạn chế nhập/xuất kho đó.

**Bước 2 – Đếm**

![Chi tiết phiếu kiểm kê](images/08_stocktake_detail.jpg)

- **Thiết bị**: quét hoặc gõ serial vào ô **Quét / nhập serial**, bấm **Ghi nhận** (máy quét mã vạch tự Enter; có thể dán nhiều serial, mỗi dòng 1 serial). Kết quả:
  - *Khớp sổ sách* (xanh).
  - *Thừa*: serial đang ghi ở kho khác (hệ thống cho biết vị trí trên sổ).
  - *Serial mới*: chưa có trong hệ thống, chọn sản phẩm rồi bấm **Ghi nhận** lại.
- **Vật tư và cáp**: nhập số **Thực tế** cho từng dòng (cáp theo từng cuộn), bấm **💾 Lưu**. Nút **Điền số sổ sách cho dòng chưa đếm** dùng cho các dòng đã kiểm và khớp.
- Vật tư thừa chưa có trên sổ: nút **+ Vật tư thừa**.
- Bấm ✕ cạnh serial để bỏ ghi nhận khi quét nhầm.

![Các dòng lệch phải chọn lý do](images/08b_stocktake_lines.jpg)

**Bước 3 – Gửi duyệt**: mỗi dòng lệch phải chọn **Lý do** (Mất / Hỏng–thanh lý / Thừa chưa ghi nhận / Sai số liệu trước đây / Khác) và ghi chú nếu cần, rồi bấm **Gửi duyệt**. Hệ thống chặn gửi khi còn dòng chưa đếm, dòng lệch chưa có lý do, hoặc serial thừa đang ở trạng thái lắp đặt/bảo hành/đang chuyển (phải xử lý các serial đó trước).

**Bước 4 – Duyệt** (Admin / Ban Giám đốc): bấm **✔ Duyệt & điều chỉnh tồn**. Hệ thống tự lập phiếu **ADJ-IN** (phần thừa) và **ADJ-OUT** (phần thiếu), rồi cập nhật tồn:
- Serial thiếu chuyển sang **Đã mất** (lý do Hỏng: **Đã thanh lý**).
- Serial lệch kho được chuyển về kho kiểm kê.
- Serial mới được tạo trong kho.

Người duyệt có thể bấm **Trả lại** kèm lý do để thủ kho đếm lại.

### Tem QR cho thiết bị có serial

Mỗi thiết bị có serial được in 1 tem gồm: logo / tên công ty, **mã QR**, tên + mã sản phẩm, **SN**, **MAC**, kho và ngày nhập. Mã QR là đường dẫn `<web nội bộ>/wms/s/<SERIAL>`.

- **Chỗ in tem** (nút **🏷 In tem QR**):
  - Sau khi **Nhập kho** có serial: hệ thống tự mở trang in tem cho các serial vừa nhập.
  - Chi tiết **phiếu nhập / xuất** có serial.
  - **Tồn kho**: in hàng loạt theo kho / sản phẩm đang lọc; nút 🏷 trên từng dòng serial để in 1 tem.
  - **Phiếu kiểm kê**: in tem cho thiết bị trong phiếu để dán trước khi đếm.
  - Trang thông tin thiết bị (quét QR bằng camera điện thoại): nút **In lại tem**.
- **Khổ in**: *Tem nhiệt 40 × 30 mm* (mỗi tem 1 trang) hoặc giấy decal **A4** 3 × 8, 3 × 7, 4 × 10, 2 × 7. Với A4 dùng dở, nhập **Bỏ qua … ô đầu**. Khi in: Lề = Không, Tỉ lệ 100 %, tắt *Đầu trang và chân trang*.
- **Địa chỉ trong QR**: đặt ở **Cấu hình chung › Thông tin công ty › Địa chỉ web nội bộ** (vd `https://ops.lewutech.vn`). Để trống thì dùng địa chỉ đang mở web lúc in. Đổi địa chỉ thì tem đã in vẫn quét được khi kiểm kê (app lấy serial trong đường dẫn), chỉ có mở bằng camera thường là theo địa chỉ cũ.
- **Kiểm kê**: ở phiếu kiểm kê (web hoặc app), quét tem QR như quét mã vạch serial, mỗi lần quét được ghi nhận ngay (*Khớp / Thừa / Serial mới*).
- **Quét bằng camera thường**: mở trang thông tin thiết bị (cần đăng nhập): trạng thái, kho, KTV, thuê bao, hợp đồng, bảo hành, lịch sử phiếu và phiếu kiểm kê đang mở của kho đó.

**Biên bản**: nút **⬇ Biên bản Excel** xuất biên bản kiểm kê để in và ký.

# 4. Phân hệ Kỹ thuật

## 4.1 Tổng quan WO kỹ thuật

Đường dẫn: **Kỹ thuật › WO kỹ thuật** (KTV dùng **WO của tôi**; trên app: tab **Công việc**).

![Danh sách Work Order kỹ thuật](images/06_workorders.jpg)

Có 3 loại WO kỹ thuật:

| Loại | Sinh ra từ | Kết thúc bằng |
|---|---|---|
| **Triển khai dịch vụ** (lắp mới, nâng cấp…) | Tự sinh khi Kinh doanh tạo **WO kinh doanh** | **Nghiệm thu** (mục 4.5) → Happy call |
| **Khảo sát** | WO kinh doanh loại *Khảo sát* | **Trả kết quả khảo sát** (mục 4.4) |
| **Xử lý sự cố** | Nút **🔧 Tạo WO sự cố** trên ticket | **Hoàn tất xử lý sự cố** (mục 7.1) → Happy call |

Luồng trạng thái: **Chờ xử lý** (chưa gán KTV / chưa bắt đầu) → **Đang thực hiện** → **Hoàn thành** → **📞 Chờ happy call** → **🔒 Đã đóng**. WO nghiệm thu trước 18/12/2026 có thể còn **Chờ điều chuyển** (xem mục 4.5, cuối mục). Hàng tab trên danh sách lọc theo từng trạng thái, kèm số đếm.

Trang chi tiết WO gồm: *Thông tin chung* (khách hàng, dịch vụ lắp đặt, **thuê bao**, địa chỉ, KTV, hạn hoàn thành, WO kinh doanh liên kết), *Yêu cầu xuất kho*, *Vật tư / thiết bị đã dùng*, *Đính kèm nghiệm thu* (ảnh hiện trường, biên bản bàn giao), *Happy call*, *Lịch sử dời hạn*.

## 4.2 Điều phối và gán KTV

- **Gán KTV**: chỉ quản lý kỹ thuật (Quản trị, BGĐ, Trưởng nhóm KT, Điều phối) gán được — nút **Gán KTV** trên WO. KTV nhận thông báo (chuông và điện thoại). Kinh doanh tạo WO kinh doanh thì WO kỹ thuật để trống KTV; quản lý kỹ thuật tạo WO kinh doanh và chọn KTV thì KTV được gán luôn.
- **Kho của KTV**: mỗi KTV phải được gán **kho cá nhân** (Hệ thống › Người dùng › Sửa › Kho). Vật tư, thiết bị dùng khi nghiệm thu chỉ lấy từ kho này; KTV chưa có kho thì không nghiệm thu được.
- **Loại dịch vụ của WO tự sinh**: luôn đúng loại theo nhóm dịch vụ của WO kinh doanh (cột **Loại WO kỹ thuật** ở *Danh mục › Nhóm dịch vụ*; mặc định theo cùng mã / tên nhóm, chưa có thì tự tạo). Quản trị / BGĐ / Trưởng nhóm KT / Điều phối đổi được ánh xạ; đổi xong các WO tự sinh chưa khai vật tư được sửa theo.
- **Hạn hoàn thành**: theo hạn của WO kinh doanh; đổi bằng nút **Xin dời hạn** (chọn hạn mới, ghi lý do) — mục *Lịch sử dời hẹn* trên WO ghi lại từng lần.

## 4.3 Yêu cầu xuất kho theo WO

WO kỹ thuật mới (Chờ xử lý / Đang thực hiện) hiện khung **📦 Đề xuất vật tư / thiết bị cho WO này?** cho KTV của WO, Trưởng nhóm KT, Điều phối, BGĐ, Quản trị.

1. **+ Lập yêu cầu xuất kho**: chọn **kho xuất** (mặc định kho cha của kho KTV) và **kho nhận** (kho KTV), thêm từng dòng **vật tư / thiết bị theo chủng loại** + số lượng (cáp nhập số mét; thiết bị không cần serial), ghi chú → **Gửi yêu cầu cho kho**. Thủ kho kho xuất nhận thông báo.
2. Thủ kho xuất hàng theo yêu cầu (mục 3.5); KTV nhận thông báo và bấm **Chấp nhận** phiếu xuất để hàng vào kho KTV.
3. **Bỏ qua** nếu WO không cần vật tư (hoặc KTV đã có sẵn hàng trong kho). Vẫn lập yêu cầu được sau đó bằng nút **+ Yêu cầu** ở khung *Yêu cầu xuất kho* trên WO.

Khung *Yêu cầu xuất kho* hiện từng phiếu YC-…, trạng thái (Chờ xuất / Xuất một phần / Đã xuất đủ / Từ chối / Đã đóng / Đã hủy) và số đã xuất / yêu cầu từng mã. Người lập **Hủy** được khi còn *Chờ xuất*.

> Quan trọng: yêu cầu xuất kho của WO còn **Chờ xuất** hoặc **Xuất một phần** thì **WO chưa nghiệm thu được** — hàng chưa về kho KTV. Nếu không cần nữa (đã dùng hàng có sẵn), người lập **Hủy** yêu cầu, hoặc thủ kho **Đóng** yêu cầu.

## 4.4 Thi công và khảo sát

1. Mở WO, gọi khách hoặc chỉ đường ngay từ app.
2. Bấm **Bắt đầu** khi tới hiện trường (WO → *Đang thực hiện*).
3. Tải lên **ảnh hiện trường** và **biên bản bàn giao** có chữ ký khách hàng ở khung *Đính kèm nghiệm thu* (ảnh / PDF; trên app chụp trực tiếp). Hai loại này **bắt buộc** trước khi nghiệm thu.
4. Cần đổi lịch hẹn với khách: **Xin dời hạn**, ghi lý do (số lần dời hẹn được thống kê ở Dashboard kỹ thuật).

**WO khảo sát**: KTV bấm **Trả kết quả khảo sát** — Đạt / Không đạt, nội dung, ảnh hiện trường. WO kinh doanh liên kết hiện khung **📝 Kết quả khảo sát** và Sales phụ trách nhận thông báo. Kết quả cũng hiện trên ngăn xem nhanh 👁 và app.

## 4.5 Nghiệm thu WO triển khai dịch vụ

Bấm **✓ Nghiệm thu** trên WO (web) hoặc **Nghiệm thu** (app).

**Điều kiện — thiếu điều kiện nào hệ thống báo rõ và không cho nghiệm thu:**

| Điều kiện | Ai lo | Khi thiếu |
|---|---|---|
| Ảnh hiện trường + biên bản bàn giao đã tải lên | KTV | Báo thiếu loại đính kèm nào |
| KTV của WO đã được gán kho | Quản trị | Báo gán kho cho KTV |
| Dịch vụ **đã có mã thuê bao** do Kinh doanh khai báo (WO triển khai dịch vụ tính cước tháng / trả trước) | Kinh doanh | Hộp Nghiệm thu báo đỏ; Sales phụ trách nhận thông báo *Cần khai báo mã thuê bao* |
| Yêu cầu xuất kho của WO đã xuất xong (hoặc đã hủy / đóng) | Thủ kho / KTV | Báo phiếu YC-… còn chờ, mã nào, đã xuất bao nhiêu |
| Thiết bị có serial: chọn đúng serial **đang nằm trong kho KTV** | KTV | Báo chọn serial / serial không còn trong kho KTV |
| Dịch vụ **Có thiết bị**: ít nhất 1 thiết bị có serial. Dịch vụ **Không có thiết bị**: không có dòng thiết bị serial | Kinh doanh chọn khi tạo WO KD; KTV khai đúng | Báo theo lựa chọn trên WO kinh doanh |

**Các phần trong hộp Nghiệm thu:**

1. **Thuê bao (dịch vụ của khách hàng)**: hệ thống **khóa sẵn** đúng mã thuê bao Kinh doanh đã khai cho dịch vụ này (dòng gợi ý: *Thuê bao của dịch vụ: …*). KTV **không tự cấp / tự đặt mã**. Dòng gợi ý dưới ô cũng cho biết dịch vụ *CÓ thiết bị* hay *KHÔNG có thiết bị*.
2. **📡 Thông số kỹ thuật của thuê bao** (mở ra khi đã có thuê bao): **Công nghệ**, **POP / điểm tập trung**, **Thiết bị kết cuối** (OLT / switch), **Port**, **VLAN**, **IP tĩnh**, **Account PPPoE**. Ô điền sẵn giá trị đang có; ô không biết để trống (NOC bổ sung sau ở trang thuê bao). Khi nghiệm thu các ô đã nhập được ghi vào thuê bao và lịch sử thay đổi.
3. **Vật tư / thiết bị đã dùng** — mỗi dòng chọn 1 mặt hàng trong danh mục (gõ để tìm):
   - **Thiết bị có serial** (ONT, router, switch…): ô số lượng ẩn đi, hiện danh sách **serial đang ở kho của KTV**. **Bấm chọn đúng serial thực tế đã lắp** (bấm lại để bỏ); gõ hoặc quét serial vào ô lọc — gõ / quét khớp đúng 1 serial thì tự chọn. Số lượng = số serial đã chọn. Kho KTV không có serial nào: hộp báo đỏ *chờ kho xuất và nhận hàng trước khi nghiệm thu*.
   - **Vật tư** (đầu nối, dây nhảy…): nhập số lượng (đơn vị đếm được chỉ nhập số nguyên).
   - **Cáp**: nhập số mét (trừ dần trên các cuộn trong kho KTV).
   - **+ Thêm dòng vật tư/thiết bị** để thêm; **✕** để bỏ dòng.
   - Dịch vụ *Không có thiết bị* (chỉ đấu nối): được nghiệm thu không cần dòng nào.
4. Bấm **✓ Xác nhận nghiệm thu**.

**Kết quả:** WO **Hoàn thành** ngay (không còn bước *Chờ điều chuyển*); serial đã chọn chuyển **Đã lắp đặt**, gắn **mã thuê bao** và **số hợp đồng**; vật tư, cáp trừ khỏi kho KTV; thuê bao *Chờ đấu nối* chuyển **Đang hoạt động** với **ngày đấu nối = ngày nghiệm thu**; WO chuyển **📞 Chờ happy call** (mục 4.6). WO kinh doanh tự **Hoàn thành** khi WO kỹ thuật xong.

**Trên app**: màn hình *Nghiệm thu* liệt kê hàng trong kho của KTV; thiết bị có serial hiện các serial dạng nút — chạm để chọn; ô tìm / quét lọc theo mã, tên hoặc serial. (Cần bản app từ 12/2026 trở đi; app cũ gửi nghiệm thu không có serial sẽ bị máy chủ từ chối.)

**WO đã nghiệm thu từ trước (còn Chờ điều chuyển)**: dòng thiết bị hiện nút **→ Điều chuyển (chọn serial)** — chọn đúng serial đã lắp trong kho KTV; chọn đủ các dòng thì WO **Hoàn thành**. Nếu thực tế KTV không giữ thiết bị đó: không chọn serial, báo thủ kho kiểm kê kho KTV.

**Kiểm tra một WO** (Quản trị, trên máy chủ, chỉ đọc): `python3 tools/check_wo_stock.py <mã WO>` — kho KTV, serial từng mã trong kho, serial đang giữ cho WO khác, yêu cầu xuất kho của WO.

## 4.6 Happy call

Đường dẫn: **Chăm sóc khách hàng › Happy call** (người có module Chăm sóc khách hàng và quyền *Happy call* — mặc định Quản trị, BGĐ, Điều phối, NOC, Trưởng nhóm KT; chỉnh ở **Cấu hình chung › 🛡 Phân quyền**).

- WO **triển khai** (sau **Nghiệm thu**) và WO **xử lý sự cố** (sau **Hoàn tất**) chuyển sang **📞 Chờ happy call**. Thời điểm nghiệm thu / hoàn tất giữ nguyên → **KPI triển khai và xử lý của kỹ thuật không bị ảnh hưởng**.
- Bấm **📞 Gọi** (ở danh sách hoặc trên WO), chọn kết quả cuộc gọi. **Liên hệ được** → nhập người nghe, mức hài lòng 1–5, *dịch vụ ổn định?* (bắt buộc), KTV đúng hẹn, thái độ, vệ sinh (WO triển khai), ghi chú → **WO đóng** (🔒 Đã đóng).
- Hài lòng = từ 3★ và dịch vụ ổn định. WO sự cố: hài lòng thì **ticket tự đóng** (lưu điểm hài lòng); chưa hài lòng thì **ticket mở lại**. WO triển khai chưa hài lòng: báo Trưởng nhóm KT / Điều phối.
- Không nghe máy / máy bận / sai số: ghi nhận lần gọi, WO vẫn chờ. Sau **3 lần** không được, Trưởng nhóm KT / Điều phối / BGĐ / Quản trị bấm **Đóng WO — không liên hệ được** (ghi lý do).
- KTV của WO không tự happy call được. Danh sách lọc **Triển khai / Xử lý sự cố**, cột **Chờ** (vàng ≥ 1 ngày, đỏ ≥ 2 ngày). WO kinh doanh hiện kết quả happy call của WO kỹ thuật liên kết.

## 4.7 Bảo hành / RMA và thay thiết bị

- **Kỹ thuật › Bảo hành / RMA**: tạo phiếu bảo hành cho thiết bị lỗi, theo dõi gửi nhà cung cấp, sửa xong hoặc thay thế.
- **Thay thiết bị cho thuê bao**: chọn thiết bị cũ (thu hồi) và thiết bị mới (xuất). Hệ thống tự lập phiếu thu hồi và phiếu xuất, có thể tạo phiếu RMA cho thiết bị cũ.
- **Thay thiết bị khi xử lý sự cố**: KTV khai ngay trên **WO sự cố** (mục 7.1) — không cần thủ kho thao tác; thiết bị lỗi về kho KTV, thiết bị mới lấy từ kho KTV, RMA gắn với ticket.

## 4.8 Dashboard kỹ thuật

**Kỹ thuật › Dashboard kỹ thuật**: chọn kỳ 3 / 6 / 12 tháng và KTV. Chỉ số: WO đã nghiệm thu, tỷ lệ đúng hạn, WO trễ, WO đang mở quá hạn, sắp đến hạn, thời gian hoàn thành (trung vị), số lần dời hẹn. Biểu đồ: WO nghiệm thu theo tháng (đúng hạn / trễ / chưa đặt hạn), tỷ lệ đúng hạn, WO đang mở theo tình trạng hạn, SLA theo KTV và theo loại dịch vụ; bảng WO đang mở đã quá hạn. Mỗi biểu đồ có nút **Bảng số liệu**.

## 4.9 Tra cứu thuê bao (cho Kỹ thuật, NOC)

Menu **Kỹ thuật › Tra cứu thuê bao** (người có module Chăm sóc khách hàng: **Chăm sóc khách hàng › Tra cứu thuê bao**), hoặc gõ mã ở ô tìm nhanh **Ctrl + K**. Chi tiết ở mục 6.3.

# 5. Phân hệ Kinh doanh (CRM)

## 5.1 Khách hàng

**Kinh doanh › Khách hàng / Khách hàng tiềm năng**: tạo khách hàng, địa điểm lắp đặt (site), người liên hệ. Trang chi tiết khách hàng gom báo giá, hợp đồng, WO và thiết bị đã lắp.

- **Sales phụ trách / hỗ trợ khi tạo mới:** nhân viên KD tạo khách hàng thì tự là **Sales phụ trách** (Quản lý KD/BGĐ mới đổi được), và **được chọn Sales hỗ trợ** ngay khi tạo hoặc sau đó (với khách mình phụ trách).
- **Chống tạo trùng:** khi nhập Tên pháp lý / MST, hệ thống kiểm tra toàn bộ khách hàng (kể cả của Sales khác):
  - **MST đã có → không cho lưu**, báo mã KH và Sales đang phụ trách để liên hệ;
  - **Tên gần giống** (đã bỏ "Công ty / TNHH / Cổ phần…", bỏ dấu) → cảnh báo, người tạo xác nhận mới lưu.
- Quản lý KD/BGĐ: nút **⚠ KH nghi trùng** trên danh sách khách hàng liệt kê các nhóm trùng MST / tên gần giống kèm số báo giá, hợp đồng để xử lý: giữ 1 mã; mã thừa **chưa có chứng từ** (báo giá, hợp đồng, ticket, WO, thiết bị lắp đặt…) bấm **Xóa** để xóa hẳn, mã đã có chứng từ hiện "Có chứng từ" (rê chuột xem chi tiết) → chuyển trạng thái Ngừng giao dịch.
- Trên trang chi tiết khách hàng, nút **🗑 Xóa** dành cho **Sales phụ trách khách hàng** và Quản lý KD/BGĐ (chỉ xóa được khách chưa có chứng từ). Hệ thống kiểm tra lại trước khi xóa; liên hệ và địa điểm của KH bị xóa theo, thao tác ghi vào nhật ký hệ thống và **không hoàn tác được**.

**🏛 Hồ sơ pháp nhân** (trên trang chi tiết khách hàng › **Sửa hồ sơ pháp nhân**): tên pháp nhân, MST, số và nơi cấp ĐKDN, người đại diện pháp luật, chức vụ, CCCD, địa chỉ trụ sở, điện thoại, email, tài khoản ngân hàng — kèm **bản tiếng Anh**. Hồ sơ này được **tự điền vào Bên A** mọi hợp đồng và phụ lục mới của khách hàng. Khai một lần; khi sửa Bên A trong hợp đồng, hệ thống cũng tự cập nhật ngược lại hồ sơ.

**🔧 Thiết bị & vật tư đã triển khai** (trang chi tiết khách hàng, cuối trang): danh mục mọi thiết bị, vật tư, cáp đã dùng cho khách hàng — từ WO **triển khai mới** (khai lúc nghiệm thu) và WO **ứng cứu sự cố** (khai lúc hoàn tất, kể cả phần Quản trị bổ sung sau và thiết bị thay thế). Mỗi dòng có ngày, loại (Lắp đặt / Lắp thêm / Thay thế cho serial… / Thu hồi / Vật tư / Cáp), serial + MAC, số lượng, mã thuê bao, số HĐ, số WO + ticket, KTV và trạng thái hiện tại (*Đang sử dụng*, *Đã thu hồi*, *Bảo hành*, *Chờ điều chuyển serial*, *Đã xuất kho*). Lọc **Triển khai mới / Ứng cứu**, tích **Chỉ thiết bị đang dùng**, nút **⬇ Xuất Excel**. Ticket không gắn hợp đồng vẫn hiện đủ.

**🔗 Dịch vụ theo địa điểm lắp đặt** (trang chi tiết khách hàng, dưới bảng Điểm lắp đặt): mọi dòng báo giá gắn địa điểm — dịch vụ 1 điểm (ILL, FTTH…) và kênh 2 đầu (P2P, MPLS…) — kèm báo giá, hợp đồng, WO KD triển khai. Cột **Dịch vụ** trong bảng Điểm lắp đặt cho biết số dịch vụ tại / đi qua từng địa điểm. Địa điểm đang được dùng trong báo giá không xóa được.

**Hồ sơ khách hàng (trang chi tiết) chia tab:**

- Đầu trang là **dải số liệu**: báo giá (số chờ duyệt), hợp đồng hiệu lực, thuê bao đang dùng (số đang chặn), công nợ / số dư, ticket đang mở (và WO kỹ thuật đang mở), thiết bị đang dùng. Bấm một ô để mở đúng tab.
- **Tổng quan**: thông tin cơ bản, địa chỉ, hồ sơ pháp nhân, người liên hệ.
- **Kinh doanh**: báo giá, hợp đồng, WO kinh doanh (bấm mã để mở), dịch vụ đang / ngừng sử dụng.
- **Địa điểm**: điểm lắp đặt, dịch vụ theo địa điểm.
- **Thuê bao & cước**: thuê bao (chặn / mở), giải trình thanh toán.
- **Kỹ thuật & hỗ trợ**: ticket sự cố, **WO kỹ thuật của khách** (từ WO kinh doanh hoặc từ ticket, kèm trạng thái happy call), thiết bị & vật tư đã triển khai.
- Nút thao tác: **Sửa**, **＋ Tạo mới ▾** (Liên hệ, Báo giá, WO kinh doanh), **⋯** (Xóa).
- Liên kết hai chiều: tên khách hàng trên **báo giá, hợp đồng, ticket, WO kỹ thuật** đều bấm được để về hồ sơ khách hàng; liên kết dạng `…/customers/12#billing` mở thẳng tab chứa mục đó.

## 5.2 Báo giá

1. **Kinh doanh › Báo giá › Tạo báo giá**: chọn khách hàng, thêm dòng dịch vụ (đơn giá, chiết khấu, VAT theo từng dòng).
   - **Địa điểm lắp đặt** theo kiểu của nhóm dịch vụ (khai ở Danh mục › Nhóm dịch vụ):
     - **1 địa điểm** (Internet kênh riêng ILL / Leased Line, FTTH, Internet): chọn **Địa điểm lắp đặt** của khách hàng.
     - **2 đầu A–B** (quang trắng P2P, MPLS, MetroWAN, truyền dẫn): chọn **Điểm đầu (A)** và **Điểm cuối (B)**, A khác B. MPLS / MetroWAN nhiều chi nhánh: mỗi chi nhánh một dòng (A = chi nhánh, B = trụ sở / hub).
     - Địa điểm chưa có: chọn **+ Thêm địa điểm mới…** (tên điểm, địa chỉ, tỉnh/TP) để lưu thẳng vào hồ sơ khách hàng. Dòng phí lắp đặt kèm theo dùng cùng địa điểm.
   - **📦 Gói Combo** (VD: Main Leased Line Viettel + Backup FTTH VNPT): tích **Gói Combo** trên form thêm dịch vụ, khai từng **dịch vụ thành phần**:
     - mỗi thành phần có vai trò (Chính / Dự phòng / Khác), tên, nhóm dịch vụ, nhà cung cấp (ISP), băng thông trong nước / quốc tế, MPLS, địa điểm (theo kiểu của nhóm), ghi chú;
     - giá nhập chung cho cả gói ở dòng chính, tối thiểu 2 thành phần;
     - báo giá hiện danh sách thành phần dưới dòng; hợp đồng / phụ lục ghi tóm tắt băng thông từng thành phần (VD "Chính (Viettel): …; Dự phòng (VNPT): …");
     - khi lập WO kinh doanh, có thể chọn **từng thành phần** để triển khai riêng;
     - sửa thành phần gói trên web (app hiện danh sách, không sửa thành phần).
   - **Hình thức tính cước** của từng dòng — quyết định dòng vào mục nào của hợp đồng / phụ lục và cách tính giá trị:
     - **Cước hàng tháng**: thu mỗi tháng (mục *Cước dịch vụ hàng tháng*);
     - **Trả trước theo chu kỳ**: nhập **số tháng mỗi chu kỳ** (năm = 12, nửa năm = 6) — thu **1 lần cho mỗi chu kỳ**, lặp lại mỗi chu kỳ trong thời hạn hợp đồng (VD tên miền, hosting, gói Internet trả năm) — mục *Cước trả trước theo chu kỳ*;
     - **Thu một lần, không lặp lại**: phí lắp đặt, thiết bị, **gói dịch vụ trọn gói** — mục *Thu một lần*.
     - Báo giá cũ chưa có ô này: hệ thống nhận "trả trước" theo nội dung (chữ "trả trước", đơn vị Gói/Năm).
   - Trên báo giá, dòng hiện **📍 địa điểm** (hoặc **📍 A · …** / **📍 B · …**) và nhãn *Trả trước N tháng* / *Thu một lần*.
2. **Gửi duyệt** → Quản lý (Admin, BGĐ, Trưởng nhóm, Quản lý KD) **Duyệt** hoặc **Từ chối**.
3. Đã duyệt: **Gửi khách hàng** → ghi nhận **Khách hàng chấp nhận** hoặc **Từ chối**.

Luồng trạng thái: Nháp → Chờ duyệt → Đã duyệt → Đã gửi → KH chấp nhận / Từ chối.

**Xóa bản nháp** (báo giá, hợp đồng, WO kinh doanh): chứng từ còn ở trạng thái **Nháp** có nút **Xóa** (trên danh sách và trang chi tiết) cho **người tạo**, **Sales phụ trách khách hàng / WO**, Quản lý KD và BGĐ. Hệ thống không cho xóa khi chứng từ đã được dùng tiếp (ví dụ báo giá đã gắn WO hoặc hợp đồng) — khi đó dùng **Từ chối / Hủy**. Chứng từ đã trình duyệt trở đi không xóa được. Xóa không hoàn tác được và được ghi nhật ký.

**Giá USD tham khảo**: báo giá VND hiện thêm dòng nhỏ **≈ $** dưới đơn giá, thành tiền, VAT, tổng cộng (cả ở danh sách báo giá, trang khách hàng và ô Đơn giá khi thêm / sửa dịch vụ), quy đổi theo **tỷ giá đang áp dụng** ở Hệ thống › Cấu hình chung — tỷ giá tự cập nhật nên số $ luôn theo tỷ giá mới nhất; ghi chú dưới Tổng cộng cho biết tỷ giá, nguồn và thời điểm. Đây là giá tham khảo; muốn **chốt** giá USD gửi khách thì dùng *Báo giá bằng USD* bên dưới.

**Báo giá bằng USD**: trên trang chi tiết báo giá (khi còn **Nháp**), dòng **Tiền tệ báo giá** › **Đổi** › chọn **USD** › **Áp dụng**. Hệ thống chốt tỷ giá USD đang áp dụng (Hệ thống › Cấu hình chung) vào báo giá; đơn giá, thành tiền, VAT, tổng cộng hiện bằng **USD** kèm số VND tương ứng. Đơn giá vẫn nhập bằng VND như cũ. Tỷ giá đã chốt giữ nguyên đến khi bấm **Đổi › Áp dụng** lại (lấy tỷ giá mới nhất) — sau khi trình duyệt thì không đổi được nữa. Quản lý KD/BGĐ được nhập **tỷ giá riêng** cho một báo giá. File Excel danh sách báo giá có thêm cột Tiền tệ, Tỷ giá, Tổng tiền (USD).

## 5.3 Hợp đồng

**Hợp đồng chỉ được tạo từ báo giá đã duyệt** (trạng thái Đã duyệt, Đã gửi hoặc KH chấp nhận), mỗi báo giá một hợp đồng:

1. Mở báo giá (hoặc ở danh sách báo giá bấm **→ Hợp đồng**) › **📄 Tạo hợp đồng**.
2. Số hợp đồng được gợi ý theo số kế tiếp (vd `017/2026/HĐDV-LWT`, sang năm mới tự về 001); chọn mẫu Word (song ngữ / tiếng Việt), ngày ký, hiệu lực, **thời hạn (tháng)** → tự tính ngày hết hạn, chu kỳ thanh toán, SLA.
3. Khung **Bên A sẽ được điền tự động** cho xem trước: pháp nhân, MST, người đại diện, chức vụ, địa chỉ, tài khoản (lấy từ Hồ sơ pháp nhân; chưa có thì lấy từ hợp đồng gần nhất của KH, rồi tới thông tin cơ bản), người liên hệ lắp đặt (liên hệ chính) và địa chỉ lắp đặt (site đầu tiên).
4. **Tạo hợp đồng** → hợp đồng Nháp, bảng giá chép từ báo giá. Dòng kênh 2 đầu có cột địa chỉ lắp đặt dạng **A: … ↔ B: …** (kèm bản tiếng Anh).

**Hợp đồng dịch vụ viễn thông = Hợp đồng mẫu + Phụ lục 01.** Khi tạo hợp đồng viễn thông, hệ thống tự tạo kèm **Phụ lục 01** (số `<số HĐ>/PL01`, đánh dấu *kèm hợp đồng*) chứa **bảng giá và thiết bị bàn giao** (xuất Word theo mẫu phụ lục). Hợp đồng gốc chỉ còn phần điều khoản, có khung dẫn sang phụ lục và nút **⬇ Word phụ lục**.
- **Trình duyệt / Duyệt / Xác nhận đã ký** thao tác trên hợp đồng gốc; phụ lục kèm tự chuyển cùng trạng thái, cùng ngày ký. Trên phụ lục kèm không có nút trạng thái, không xóa riêng; xóa hợp đồng gốc (Nháp) xóa kèm phụ lục. Danh sách chờ duyệt chỉ hiện hợp đồng gốc.
- Hợp đồng viễn thông cũ còn Nháp chưa có phụ lục: bấm **+ Tạo Phụ lục 01 kèm theo** (bảng giá, thiết bị hiện có được chuyển sang phụ lục). Chưa có phụ lục kèm thì không trình duyệt được.
- Hợp đồng **dịch vụ khác** giữ nguyên: bảng giá nằm trên hợp đồng, tải lên file tự soạn trước khi trình duyệt.
- **Giá trị hợp đồng / phụ lục tự tính theo chu kỳ tính cước của từng dòng** (chưa VAT), cập nhật mỗi lần lưu bảng giá, đổi ngày hiệu lực, gia hạn hoặc ký phụ lục:
  - **Thu một lần** (lắp đặt, thiết bị, gói trọn gói): tính **1 lần**;
  - **Cước hàng tháng**: × **số tháng hiệu lực** (ngày bắt đầu → ngày hết hạn);
  - **Trả trước theo chu kỳ** (năm = 12 tháng): × **số chu kỳ** bắt đầu trong thời hạn (HĐ 24 tháng, gói năm → 2 lần; HĐ 6 tháng → 1 lần).
  - Chưa có ngày bắt đầu / hết hạn: **tạm tính 12 tháng** (nhãn *tạm tính*). Gia hạn → cước tháng / gói chu kỳ được tính thêm, phí một lần không lặp lại.
  - Trang hợp đồng có khung **📊 Giá trị hợp đồng**: Thu một lần · Cước định kỳ quy tháng (cước tháng + gói chu kỳ ÷ số tháng) · Thời hạn tính · Tổng giá trị. Danh sách hợp đồng hiện tổng và dòng nhỏ *…đ/tháng* (rê chuột xem chi tiết).
  - Ví dụ: HĐ 24 tháng gồm lắp đặt 6 tr (1 lần) + kênh 1 tr/tháng + hosting 12 tr/năm → 6 + 1 × 24 + 12 × 2 = **54 tr**; cước định kỳ quy tháng = 2 tr/tháng.
  - **Hợp đồng gốc hiện TỔNG giá trị** gồm Phụ lục 01 kèm và **các phụ lục ký thêm** (tính khi phụ lục được *Xác nhận đã ký*; mỗi phụ lục tính theo thời hạn riêng, không có thì theo hợp đồng gốc). Mỗi phụ lục vẫn hiện giá trị riêng (số mờ *“trong HĐ gốc”* ở danh sách). Báo cáo chỉ đếm hợp đồng gốc nên không cộng 2 lần. Phụ lục điều chỉnh giá: ghi bảng giá phụ lục là **phần chênh lệch** (có thể âm).
  - Hợp đồng cũ chưa có dòng bảng giá nào giữ nguyên số đã nhập. Tính lại toàn bộ hợp đồng cũ: Quản trị chạy `python3 tools/fix_contract_values.py` (chạy thử) rồi `--apply`.

Báo giá đã có hợp đồng thì hiện link **📄 Hợp đồng số…** thay cho nút tạo. Trang khách hàng và danh sách hợp đồng không còn nút tạo trực tiếp.

Luồng: Nháp → Chờ duyệt → Đã duyệt → **Hiệu lực** (bắt buộc có số hợp đồng). Bảng giá lắp đặt, cước hàng tháng, trả trước; danh sách thiết bị.

| Bước | Ai thực hiện |
|---|---|
| Trình duyệt | Kinh doanh |
| Duyệt / Trả về nháp | Admin, BGĐ, Trưởng nhóm, Quản lý KD |
| **Xác nhận đã ký** | Quản lý như trên **và nhân viên KD phụ trách khách hàng** (chính hoặc hỗ trợ) |

**Phụ lục điều chỉnh** (thay đổi giá, dịch vụ, thiết bị sau khi ký): mở hợp đồng gốc **Hiệu lực** hoặc **Hết hạn** › **+ Tạo Phụ lục**; để trống số thì tự đánh `<số HĐ>/PL02`, `/PL03`… Không tạo phụ lục của phụ lục. Phụ lục điều chỉnh trình duyệt / ký riêng.

**Song ngữ tự động.** Mỗi ô tiếng Việt có ô tiếng Anh tương ứng (Bên A, địa chỉ lắp đặt, tên/đơn vị/ghi chú dòng giá, thiết bị). Khi nhập hoặc sửa nội dung tiếng Việt, ô tiếng Anh **tự dịch** (nền vàng nhạt = máy dịch, nên kiểm tra). Nút **🌐 Điền tiếng Anh** điền tất cả ô tiếng Anh còn trống.

- Máy dịch theo **từ điển thuật ngữ + quy tắc** (loại hình công ty, chức vụ, ngân hàng, địa chỉ hành chính, nơi cấp, thuật ngữ viễn thông, đơn vị tính), không gửi dữ liệu ra ngoài.
- Câu tự do máy không dịch chắc chắn thì **để trống** để người dùng tự nhập.
- Bản tiếng Anh do người dùng sửa tay được **ghi nhớ** khi lưu hợp đồng; lần sau gặp đúng nội dung tiếng Việt đó hệ thống điền bản đã sửa.

**Gia hạn hợp đồng** — không tạo hợp đồng mới: mở hợp đồng **Hiệu lực** hoặc **Hết hạn** › **⟳ Gia hạn** › chọn 6/12/24/36 tháng, nhập số tháng hoặc ngày hết hạn mới, ghi chú điều kiện → **Xác nhận gia hạn**. Ngày hết hạn được cập nhật ngay, hợp đồng về **Hiệu lực**, lịch sử hiện ở mục **Lịch sử gia hạn**; BGĐ/QLKD nhận thông báo. Gia hạn có thay đổi giá hoặc dịch vụ: tích **Lập phụ lục kèm theo** trong hộp gia hạn — gia hạn xong hệ thống tạo phụ lục mới và mở ra để nhập nội dung (phụ lục tự điền Bên A theo hồ sơ mới nhất). Không tích thì chỉ gia hạn.

Hệ thống tự xác định **loại hợp đồng** theo các dịch vụ trong báo giá gốc:

| Loại | Khi nào | Cách tạo file hợp đồng |
|---|---|---|
| 📡 **Dịch vụ viễn thông** | Báo giá có ít nhất 1 dịch vụ thuộc nhóm viễn thông (hoặc hợp đồng cũ không liên kết báo giá) | Bấm **⬇ Xuất Word theo mẫu** trên hợp đồng (điều khoản) và trên **Phụ lục 01** (bảng giá, thiết bị) — tiếng Việt hoặc song ngữ. Sau khi ký có thể tải lên bản scan |
| 📄 **Dịch vụ khác** (không phải viễn thông) | Mọi dịch vụ trong báo giá thuộc nhóm không phải viễn thông | Không có mẫu: bấm **⬆ Tải lên HĐ tự soạn** (PDF, Word hoặc ảnh). **Bắt buộc có file trước khi Trình duyệt** |

- File đã tải lên hiện trong mục **File hợp đồng** để xem, tải về. Chỉ xóa được khi hợp đồng còn Nháp/Chờ duyệt (Admin/BGĐ xóa được mọi lúc).
- Trên app: **Tạo hợp đồng** chọn trong danh sách báo giá đã duyệt (hoặc từ màn báo giá); mở hợp đồng › **Phụ lục 01 kèm hợp đồng** / **Gia hạn** (có tùy chọn lập phụ lục) / **Tạo phụ lục**; dòng báo giá kênh chọn **Điểm đầu (A) / Điểm cuối (B)**; **Xuất Word theo mẫu** (viễn thông) hoặc **Tải lên hợp đồng tự soạn** (dịch vụ khác), chọn file từ điện thoại; bản ký tải lên bằng **Tải lên bản đã ký / file khác**.
- Nhóm dịch vụ nào là viễn thông do Quản lý khai tại **Danh mục › Nhóm dịch vụ** (ô **Dịch vụ viễn thông**). Nhóm có sẵn từ trước mặc định là viễn thông.
- **Địa điểm lắp đặt trên báo giá** khai ở cùng màn hình: *Không yêu cầu* / **1 địa điểm** (nhãn 📍) / **2 đầu A–B** (nhãn 🔗). Lần cập nhật 12/2026 hệ thống tự xếp: Leased Line / ILL / FTTH / Internet → 1 địa điểm; quang trắng, P2P, MPLS, MetroWAN, truyền dẫn → 2 đầu — Quản lý rà lại.
- **Bảng giá hợp đồng / phụ lục** (mục cước hàng tháng, trả trước) có cột **Điểm đầu / Địa chỉ lắp đặt**, **Điểm cuối (nếu có)**, **Băng thông** (kèm tiếng Anh) và **Số tháng** (gói trả trước) — tự điền từ báo giá, dùng cho các cột Starting Point / Ending Point / Bandwidth của mẫu Word.

## 5.4 WO kinh doanh

Đường dẫn: **Kinh doanh › WO kinh doanh**; hoặc trên trang khách hàng **＋ Tạo mới ▾ › WO kinh doanh**.

**Tạo WO kinh doanh triển khai dịch vụ** (nút **+ Tạo WO**):

1. Chọn **khách hàng**, **Điểm lắp đặt** (địa điểm phải có Tỉnh/TP đã cấu hình mã tỉnh), **Loại dịch vụ** (nhóm dịch vụ), **Ưu tiên**.
2. **Hợp đồng đã ký** (bắt buộc với WO triển khai): chỉ chọn được hợp đồng **Hiệu lực** của khách hàng. Hợp đồng có dòng dịch vụ gắn địa điểm: chọn **Dịch vụ triển khai (theo dòng báo giá)** để tự điền địa điểm, địa chỉ (`A: … ↔ B: …` với kênh 2 đầu) và mô tả (băng thông, MPLS).
3. **Tên account** (phần Sales tự đặt, vd `congty`) — hệ thống ghép `<mã tỉnh>_<mã dịch vụ>_<tên>` và hiện xem trước.
4. Khung **📡 Thuê bao & đấu nối dịch vụ** (bắt buộc với WO triển khai):
   - **Mã thuê bao**: nhập mã riêng (2–30 ký tự chữ không dấu, số, `. _ / -`; vd `HCM-LL-0012`, `hcm_mw_capgemini01`) hoặc để trống để hệ thống cấp `TB-năm-số`. Mã không được trùng thuê bao khác.
   - **Dòng dịch vụ trong hợp đồng**: dòng cước tháng / trả trước của hợp đồng (kể cả Phụ lục 01 kèm và phụ lục đã ký). Hợp đồng nhiều dòng thì bắt buộc chọn; 1 dòng thì tự chọn. Gói cước, tốc độ, cước tháng, địa chỉ của thuê bao lấy theo dòng này.
   - **Thiết bị lắp đặt**: **Có thiết bị** (KTV bắt buộc chọn serial thực tế khi nghiệm thu) hoặc **Không có thiết bị — chỉ đấu nối dịch vụ**.
5. **Hạn hoàn thành**, **Mức SLA**, **Mô tả yêu cầu**, **Ghi chú** (ghi chú chuyển sang WO kỹ thuật) → **Tạo WO**.

**Kết quả:** WO kinh doanh ở trạng thái **Chờ bắt đầu** (không có bước duyệt); hệ thống tự sinh **WO kỹ thuật** liên kết (loại theo nhóm dịch vụ) và tạo **thuê bao** ở trạng thái **Chờ đấu nối** (chưa tính cước). Bấm **▶ Bắt đầu** khi triển khai. Khi kỹ thuật nghiệm thu, thuê bao tự chuyển **Đang hoạt động**, WO kinh doanh **Hoàn thành**.

**WO khảo sát**: chọn loại dịch vụ *Khảo sát* — không cần hợp đồng, account, thuê bao. Kết quả khảo sát hiện ở khung **📝 Kết quả khảo sát** trên WO kinh doanh.

**Khung 📡 Thuê bao của dịch vụ** (trang chi tiết WO kinh doanh):
- Đã có thuê bao: mã (bấm để mở), trạng thái, account / PPPoE, gói cước · cước tháng, POP · thiết bị kết cuối · port · VLAN.
- WO cũ chưa có thuê bao: Kinh doanh phụ trách nhập mã, account, PPPoE, chọn dòng dịch vụ → **💾 Khai báo thuê bao**.
- **Thiết bị lắp đặt: Có / Không**: bấm **Có thiết bị** / **Không có thiết bị** để đổi — đổi được tới khi kỹ thuật nghiệm thu.

**Quyền**: tạo WO kinh doanh triển khai và khai báo mã thuê bao cần quyền *Tạo thuê bao / khai báo mã* (mặc định Kinh doanh – khách mình phụ trách, Quản lý KD, BGĐ, Quản trị; mục 11.2).

## 5.5 Doanh thu và Dashboard kinh doanh

**Cách tính doanh thu** (dùng chung cho Dashboard, báo cáo Doanh thu, KPI nhân viên): **chưa VAT**, ghi nhận theo **ngày tạo WO kinh doanh**, tính cho **Sales của WO**. Giá trị mỗi WO:
1. WO chọn *Dịch vụ triển khai* (dòng báo giá) → **giá trị dòng đó trong thời hạn hợp đồng** (thu một lần tính 1 lần, cước tháng × số tháng, gói chu kỳ × số chu kỳ — cùng cách tính giá trị hợp đồng, mục 5.3);
2. WO cũ gắn thẳng báo giá → tổng giá trị các dòng báo giá (cùng cách tính);
3. WO chỉ gắn hợp đồng → phần giá trị hợp đồng **chưa thuộc WO nào ở cách 1–2**, chia đều cho các WO như vậy của cùng hợp đồng (tổng không vượt giá trị hợp đồng);
4. WO khảo sát, WO đã hủy → 0.

Ví dụ: hợp đồng 24 tháng giá trị 54 triệu; 1 WO chọn dòng kênh 1 triệu/tháng (= 24 triệu) + 2 WO không chọn dòng → mỗi WO không chọn dòng (54 − 24) / 2 = 15 triệu.

**Kinh doanh › Doanh thu** (báo cáo chi tiết): chọn năm, tháng. Tổng doanh thu, theo tháng, theo Sales; bảng chi tiết từng WO (khách hàng, dịch vụ, Sales, hợp đồng / báo giá, giá trị — rê chuột lên giá trị để xem lấy theo cách nào, trạng thái, ngày tạo).

**Kinh doanh › Dashboard kinh doanh**:

- **Thanh chọn kỳ** (cho cả trang): **Tháng / Quý / Năm** → chọn tháng hoặc quý → chọn **năm** → chọn **nhân viên** (Quản lý KD, BGĐ, Quản trị; Sales chỉ thấy số của mình). Kỳ đang xem hiện to bên phải và nằm trong đường dẫn — gửi link là người khác thấy đúng kỳ đó. Nút **🎯 Thiết lập chỉ tiêu** (mục 5.6), **⬇ Xuất Excel** (bảng tháng / quý / năm và KPI nhân viên của kỳ).
- **Tab Tổng quan**:
  - 4 thẻ: **Doanh thu**, **Giá trị HĐ ký mới** (hợp đồng gốc, đã gồm phụ lục, theo ngày ký), **Khách hàng mới** — mỗi thẻ có chỉ tiêu, thanh % đạt (xanh ≥ 100%, vàng 80–99%, đỏ < 80%) và so với cùng kỳ năm trước (xem *Năm* của năm hiện tại: so lũy kế tới tháng hiện tại); **Báo giá đang chào** (chờ duyệt / đã duyệt / đã gửi, chưa chốt) + tỷ lệ chốt báo giá. Bấm thẻ để mở danh sách tương ứng.
  - Biểu đồ doanh thu theo tháng (xem *Quý*: theo quý) — cột thực đạt (kỳ đang chọn tô đậm), đường chỉ tiêu, đường năm trước.
  - **Cần xử lý ngay**: báo giá chờ duyệt (và quá hạn), WO kinh doanh chờ bắt đầu / quá hạn, hợp đồng hết hạn trong 60 ngày, khách hàng tiềm năng — bấm để mở danh sách.
  - **Xếp hạng doanh thu** 5 nhân viên đứng đầu kỳ.
- **Tab Doanh thu**: bảng **Tháng 1–3 → Quý 1 → … → Cả năm**: doanh thu, chỉ tiêu, % đạt, năm trước, tăng trưởng, HĐ ký mới, KH mới, báo giá đang chào; kỳ đang chọn được tô. Biểu đồ **lũy kế** (thực đạt / chỉ tiêu / năm trước) và **doanh thu theo loại dịch vụ**. Nút **Chi tiết từng WO →** mở báo cáo Doanh thu.
- **Tab KPI nhân viên**: mỗi nhân viên — Doanh thu, HĐ ký mới, Khách hàng mới (thực đạt / chỉ tiêu / % đạt), báo giá đã gửi, tỷ lệ chốt; xếp theo % đạt doanh thu; dòng **Toàn công ty**; biểu đồ % đạt chỉ tiêu doanh thu. Doanh thu theo Sales của WO; HĐ ký, KH mới, báo giá theo Sales phụ trách khách hàng.
- **Tab Báo giá & SLA** (cả năm): báo giá tạo trong năm, tỷ lệ chốt, % duyệt đúng SLA (≤ 24h), gửi khách đúng SLA (≤ 48h), ký HĐ đúng SLA (≤ 14 ngày sau khi KH chấp nhận); phễu báo giá → hợp đồng, giá trị báo giá theo trạng thái, báo giá chờ duyệt quá hạn.
- **Tab Triển khai & khách hàng** (cả năm): WO kinh doanh đúng hạn / quá hạn, khách hàng mới theo tháng, hợp đồng hết hạn 6 tháng tới; WO kinh doanh theo trạng thái, khách hàng mới, báo giá và WO gần đây.
- Mỗi biểu đồ có nút **Bảng số liệu** để xem số.

## 5.6 Chỉ tiêu KPI kinh doanh

Nút **🎯 Thiết lập chỉ tiêu** trên Dashboard kinh doanh (Quản lý KD, BGĐ, Quản trị):

1. **Áp dụng cho**: *Toàn công ty* hoặc từng nhân viên kinh doanh. Năm = năm đang xem trên dashboard.
2. 3 chỉ tiêu: **Doanh thu**, **Giá trị HĐ ký mới** (đồng) và **Khách hàng mới** (số khách).
3. Mỗi chỉ tiêu: nhập **cả năm** rồi bấm **Chia đều 12 tháng**, hoặc nhập / sửa từng tháng (4 khối Quý 1–4, tự cộng tổng quý và cả năm).
4. **Lưu chỉ tiêu**. Dashboard tính % đạt theo kỳ: tháng = chỉ tiêu tháng, quý = tổng 3 tháng, năm = tổng 12 tháng.

Không đặt chỉ tiêu *Toàn công ty* thì chỉ tiêu công ty = **tổng chỉ tiêu các nhân viên**. Sales chỉ xem chỉ tiêu của mình.

# 6. Thuê bao & cước

## 6.1 Thuê bao là gì, sinh ra từ đâu

**Thuê bao & cước › Thuê bao**: mỗi thuê bao là **1 kênh / đường truyền / dịch vụ** đang cung cấp cho khách hàng (giống mục *Thông tin thuê bao* của BCCS). Thiết bị lắp tại khách gắn với mã thuê bao.

**Nguồn tạo thuê bao:**
- **Kinh doanh khai báo khi tạo WO kinh doanh** (mục 5.4) — cách chuẩn từ 12/2026: thuê bao tạo ngay ở trạng thái **Chờ đấu nối**; Kỹ thuật nghiệm thu → **Đang hoạt động**, ngày đấu nối = ngày nghiệm thu.
- WO kinh doanh cũ chưa có thuê bao: Kinh doanh khai ở khung **📡 Thuê bao của dịch vụ** trên WO kinh doanh.
- Dịch vụ không qua WO (khách cũ, chuyển đổi dữ liệu): nút **+ Thuê bao** trên danh sách (chọn khách hàng, hợp đồng, địa điểm, dịch vụ…; mã để trống = hệ thống cấp).
- WO triển khai đã nghiệm thu **trước 12/2026** chưa có thuê bao: hệ thống tự tạo khi mở danh sách (mã `TB-năm-số`, ngày đấu nối = ngày nghiệm thu).

**Thông tin thuê bao lấy từ đâu:**

| Nhóm thông tin | Nguồn | Ai sửa |
|---|---|---|
| Khách hàng, hợp đồng, địa điểm, account, dịch vụ | WO kinh doanh | Kinh doanh |
| Gói cước, tốc độ trong nước / quốc tế, cước tháng (chưa VAT), trả trước, địa chỉ lắp đặt | **Dòng bảng giá hợp đồng** đã chọn (gồm Phụ lục 01 kèm và phụ lục đã ký) | Kinh doanh / Kế toán — nút **↻ Lấy từ hợp đồng** |
| Công nghệ, POP, thiết bị kết cuối, port, VLAN, IP tĩnh, PPPoE | KTV nhập khi **nghiệm thu** (mục 4.5) | NOC / Kỹ thuật — nút **✏ Sửa** |
| Tuyến đầu vào (underlay) | Chọn khi cần (không bắt buộc) | NOC / Kỹ thuật |
| Thiết bị đầu cuối | Serial KTV chọn khi nghiệm thu / xử lý sự cố | Tự động |

Thuê bao cũ bị trống gói cước / cước tháng: Quản trị chạy `python3 tools/fill_subscriber_info.py` (chạy thử) rồi `python3 tools/fill_subscriber_info.py --apply` — chỉ điền ô trống; thuê bao có hợp đồng nhiều dòng được liệt kê để chọn dòng ở trang thuê bao.

## 6.2 Trang thuê bao, trạng thái, chặn / mở

**Danh sách**: lọc theo trạng thái / công nghệ, tìm theo mã TB, account, PPPoE, khách hàng, HĐ, địa chỉ, IP, POP, thiết bị kết cuối, VLAN, serial / MAC; **Xuất Excel**. Sales chỉ thấy thuê bao của khách hàng mình phụ trách.

**Trang thuê bao** gồm các tab:
- **Thông tin**: mã TB, account đường dây, dịch vụ, gói cước, ngày đấu nối, trạng thái, tốc độ trong nước / quốc tế, IP tĩnh, công nghệ, **POP / điểm tập trung**, **thiết bị kết cuối (OLT / DSLAM / switch)**, port, VLAN, account PPPoE (không lưu mật khẩu), tuyến đầu vào (underlay), địa chỉ lắp đặt; cước tháng chưa VAT / VAT / gồm VAT / hình thức tính cước; ô chọn **dòng bảng giá hợp đồng** + nút **↻ Lấy từ hợp đồng** (ghi đè gói cước, tốc độ, cước tháng, địa chỉ theo dòng đã chọn); người liên hệ kỹ thuật.
- **Thiết bị**: thiết bị đang lắp cho thuê bao (serial, MAC, trạng thái).
- **Biến động tài khoản**: giải trình thanh toán của thuê bao (mục 6.4).
- **Lịch sử CSKH**: ticket của khách hàng liên quan tới thuê bao.
- **LS chặn mở / thay đổi**: mọi lần chặn, mở, tạm ngưng, thanh lý, sửa thông tin (giá trị cũ → mới), lấy cước từ hợp đồng, thông số nhập khi nghiệm thu — kèm người làm và lý do.

**✏ Sửa**: mỗi người chỉ sửa được các ô thuộc quyền mình (ô khác bị khóa): Kinh doanh sửa thông tin dịch vụ và **đổi mã thuê bao** (thiết bị và WO đang gắn mã cũ tự đổi theo); Kế toán / Kinh doanh sửa cước; Kỹ thuật / NOC sửa thông số kỹ thuật.

**Trạng thái**: **Chờ đấu nối** → **Đang hoạt động** → **Chặn 1 chiều / Chặn 2 chiều / Tạm ngưng** → **Mở chặn / Khôi phục**; **Thanh lý** là kết thúc. Mỗi thao tác bắt buộc nhập lý do. Hệ thống chỉ ghi nhận — NOC / KTV thực hiện chặn, mở trên thiết bị mạng.

Trang khách hàng có tab **Thuê bao & cước**; trang hợp đồng có bảng **Thuê bao theo hợp đồng**.

## 6.3 Tra cứu thuê bao

Menu **Chăm sóc khách hàng › Tra cứu thuê bao** và **Kỹ thuật › Tra cứu thuê bao**; hoặc gõ mã vào ô tìm nhanh **Ctrl + K** (kết quả *Thuê bao* mở thẳng trang thuê bao).

Gõ ít nhất 2 ký tự: mã thuê bao, account, PPPoE, IP tĩnh, tên / mã khách hàng, địa chỉ, POP, thiết bị kết cuối, VLAN, serial hoặc MAC thiết bị. Mỗi kết quả là 1 thẻ gồm:
- **Dịch vụ**: dịch vụ, gói cước, tốc độ, công nghệ, hợp đồng, ngày đấu nối, địa chỉ;
- **Kết cuối & hạ tầng**: **POP**, **thiết bị kết cuối**, **port**, **VLAN**, account, PPPoE, IP tĩnh, tuyến đầu vào;
- **Thiết bị đầu cuối đã lắp** (serial, MAC, model, trạng thái) và **liên hệ kỹ thuật**;
- trạng thái thuê bao (đang chặn?), số **ticket đang mở** (bấm để mở danh sách ticket), nút **Chi tiết thuê bao**.

## 6.4 Cước & công nợ khách hàng

**Thuê bao & cước › Cước & công nợ** (Quản trị, BGĐ, Kế toán thao tác; Quản lý KD và Sales chỉ xem, Sales chỉ thấy khách mình phụ trách).

1. **Kỳ cước:** chọn tháng › **⟳ Lập kỳ cước**. Hệ thống **chỉ tính cước thuê bao tính cước hàng tháng đã nghiệm thu / đấu nối**, theo **cước tháng + VAT** trên trang thuê bao:
   - tháng đấu nối (= ngày nghiệm thu) và tháng thanh lý → tính theo số ngày dùng;
   - **Chờ đấu nối**, chưa có ngày đấu nối, **tạm ngưng** từ trước kỳ → không tính;
   - dịch vụ **trả trước theo chu kỳ** (năm = 12 tháng…): lập **1 lần đầu mỗi chu kỳ**, tính từ tháng đấu nối (cước tháng × số tháng của chu kỳ = giá gói);
   - dịch vụ **thu một lần / miễn phí** → không lập cước (thu qua *Phí một lần* nếu cần).
   Các dòng tạo ra ở trạng thái **Nháp**: kế toán xem, sửa (✏) hoặc xóa, lập lại bao nhiêu lần cũng được (dòng đã xác nhận giữ nguyên), rồi bấm **✓ Xác nhận tất cả nháp**. Chỉ cước **đã xác nhận** mới vào công nợ.
2. **Khuyến mại / điều chỉnh / phí một lần:** nút **+ KM / điều chỉnh**, chọn khách hàng › thuê bao (hoặc hợp đồng) › kỳ cước › số tiền chưa VAT + VAT › lý do. Khuyến mại luôn là số giảm; điều chỉnh nhập số âm để giảm.
3. **Thanh toán:** nút **+ Thanh toán**, chọn khách hàng (hiện số đang nợ) › hợp đồng (hoặc **Trả chung**) › ngày, số tiền, hình thức, số UNC. Nhập nhầm thì **Hủy** kèm lý do (không xóa).
4. **Giải trình thanh toán** (giống *Giải trình TT* của BCCS) theo tháng: Nợ đầu kỳ (1), Tiền khách trả (2), Cước PS + VAT (4), Khuyến mại (5), Điều chỉnh (6), Phải trả (4+5+6), **Nợ cuối kỳ = (1) − (2) + (4+5+6)**.
   - Trang **khách hàng**: tab Tổng khách hàng, từng hợp đồng, danh sách thanh toán.
   - Trang **hợp đồng**: giải trình của hợp đồng.
   - Trang **thuê bao** › tab **Biến động tài khoản**: giải trình của thuê bao. Tiền khách trả được phân bổ vào cước **cũ nhất trước** (thanh toán gắn HĐ chỉ trả cho HĐ đó).
5. **Tồn thu & gợi ý chặn:** danh sách hợp đồng còn nợ, nợ quá hạn, quá hạn lâu nhất, nợ từ kỳ nào (xuất Excel). Thuê bao nợ quá hạn từ **N ngày** vào **Gợi ý chặn** — tích chọn › **Chặn 1 chiều / 2 chiều đã chọn**; lý do "Nợ cước quá hạn … ngày, còn nợ … đ" tự ghi vào lịch sử thuê bao. Khi khách trả xong, mở chặn ở trang thuê bao.
   - **⚙ Cài đặt:** hạn thanh toán (mặc định 15 ngày sau khi hết kỳ cước, vd cước tháng 10 hạn 15/11) và số ngày quá hạn để gợi ý chặn (mặc định 30). Còn nợ dưới 1.000 đ (lệch làm tròn) không tính quá hạn.

## 6.5 Phân quyền thuê bao

Cấu hình ở **Cấu hình chung › 🛡 Phân quyền › Chức năng Thuê bao** (mục 11.2). Mặc định:

| Chức năng | Vai trò |
|---|---|
| Xem / tra cứu thuê bao | Kinh doanh (KH mình phụ trách), Quản lý KD, BGĐ, Kế toán, Điều phối, NOC, Trưởng nhóm KT, KTV, RMA, Chỉ xem |
| Tạo thuê bao / khai báo mã / đổi mã | Kinh doanh (KH mình), Quản lý KD, BGĐ |
| Sửa thông tin dịch vụ | Kinh doanh (KH mình), Quản lý KD, BGĐ |
| Sửa cước | Kinh doanh (KH mình), Quản lý KD, BGĐ, Kế toán |
| Sửa thông số kỹ thuật | NOC, Trưởng nhóm KT, Điều phối, KTV |
| Chặn / mở / tạm ngưng | Quản lý KD, BGĐ, Kế toán |
| Thanh lý | Quản lý KD, BGĐ |

Quản trị luôn có mọi quyền; Thủ kho không thấy thuê bao. Kỹ thuật **không tự tạo mã thuê bao** khi nghiệm thu.

# 7. Phân hệ Chăm sóc khách hàng

Menu **Chăm sóc khách hàng** (module riêng, trước đây nằm trong *Kỹ thuật & Hỗ trợ*) gồm **Dashboard CSKH** (SLA ticket), **Ticket sự cố**, **Happy call** (mục 4.6), **Tra cứu thuê bao** (mục 6.3), **Yêu cầu từ portal** (mục 7.2) và **Thuê bao** (với người không có module Kinh doanh). Ai vào được module và làm được chức năng nào do Quản trị cấu hình ở **Cấu hình chung › 🛡 Phân quyền** (mục 11.2).

## 7.1 Ticket sự cố

**Chăm sóc khách hàng › Ticket sự cố**:
1. **Tạo ticket**: chọn khách hàng, mức ưu tiên (P1 khẩn cấp … P4 thấp), mô tả sự cố. Hệ thống tự tính hạn phản hồi và hạn khắc phục theo bảng SLA.
2. **Phân công** người xử lý. Người xử lý ghi **nhật ký xử lý** từng bước.
3. **📅 Hẹn lịch**: thời gian bắt đầu – kết thúc, hình thức (tại chỗ / từ xa), KTV, người liên hệ, điện thoại, địa chỉ.
   - KTV nhận thông báo. Đang có lịch mà hẹn lại thì là **dời lịch**: bắt buộc ghi lý do, lịch cũ được giữ trong mục **Lịch hẹn xử lý**.
   - Tích **Khách hàng yêu cầu thời gian này** khi KH hẹn muộn: hệ thống **tạm dừng SLA khắc phục** trong khoảng chờ KH (hạn khắc phục lùi tương ứng). Ticket ghi rõ số giờ đã dừng và hạn gốc. Không lùi khi SLA đã vi phạm.
   - Đánh dấu lịch **✓ Đã thực hiện** hoặc **✗ Lỡ hẹn** (ghi lý do). Dashboard CSKH có bảng **Lịch hẹn xử lý hôm nay**.
4. **🔧 Tạo WO sự cố** (xử lý tại chỗ): WO kỹ thuật loại **Xử lý sự cố** gắn với ticket.
   - Điền sẵn: khách hàng, địa chỉ (lịch hẹn / địa điểm thiết bị lỗi / địa chỉ lắp đặt), KTV, giờ hẹn; hạn WO = hạn khắc phục SLA.
   - Ticket chuyển **Đang xử lý**.
   - Một ticket có thể có **nhiều WO sự cố** (sự cố ở nhiều điểm A/B, cần nhiều KTV, phải quay lại xử lý lần 2…). Khi ticket đang có WO chưa hoàn tất, hệ thống hỏi xác nhận trước khi tạo thêm. Không cho tạo trùng: một KTV đang có WO chưa xong cho ticket thì không giao thêm WO thứ hai cho chính KTV đó.
5. KTV xử lý xong bấm **✓ Hoàn tất xử lý sự cố** trên WO (web hoặc app), cần có ít nhất 1 ảnh hiện trường / biên bản:
   - **Kết quả xử lý**, nguyên nhân.
   - **Thay thế / thu hồi thiết bị**: chọn thiết bị lỗi trong danh sách thiết bị đang lắp cho KH, thiết bị mới trong kho của KTV (hoặc chỉ thu hồi). Tích **Tạo phiếu RMA** để gửi bảo hành thiết bị lỗi.
   - **Lắp thêm thiết bị mới** (không thay thiết bị cũ — VD lắp thêm bộ phát Wi-Fi, switch): chọn serial trong kho KTV và chọn **thuê bao** của khách hàng trong danh sách (Kỹ thuật không tạo mã thuê bao mới); thiết bị chuyển **Đã lắp đặt** và gắn hợp đồng của ticket (nếu ticket có hợp đồng).
   - **Vật tư tiêu hao** đã dùng (đầu nối…) và **Cáp** đã dùng (chọn loại cáp, nhập số mét — trừ dần trên các cuộn trong kho KTV) từ kho KTV.
   - Thiết bị / vật tư / cáp chỉ chọn được từ **kho của KTV**; thiếu thì nhờ thủ kho điều chuyển vào kho KTV trước khi hoàn tất.
   - Hệ thống tự:
     - lập **phiếu thu hồi** (thiết bị lỗi về kho KTV) và **phiếu xuất** (thiết bị mới lắp cho đúng thuê bao / hợp đồng / địa điểm của thiết bị cũ);
     - tạo **phiếu RMA** gắn ticket;
     - lập **1 phiếu xuất dùng** cho thiết bị lắp thêm + vật tư + cáp (số chứng từ = ticket / WO), trừ kho KTV;
     - chuyển ticket sang **Đã khắc phục** (ghi nguyên nhân, giải pháp) — chỉ khi đây là **WO cuối cùng** của ticket; còn WO khác chưa xong thì ticket giữ **Đang xử lý** và nhật ký ghi rõ WO còn lại.
   - Ticket hiện mục **WO sự cố & thiết bị thay thế** (thiết bị cũ → mới, số phiếu, RMA).
6. **Bổ sung sau khi đã hoàn tất** (chỉ tài khoản **Quản trị**): WO sự cố đã hoàn tất mà KTV quên khai thiết bị / vật tư / cáp → mở WO, bấm **➕ Bổ sung thiết bị / vật tư** → chọn **kho xuất / nhận thu hồi** (mặc định kho KTV, đổi được sang kho khác) → nhập **lý do bổ sung** → khai như lúc hoàn tất (thay thế / thu hồi, lắp thêm, vật tư, cáp) → **Lưu bổ sung**. Hệ thống trừ kho, lập phiếu thu hồi / xuất dùng như bình thường; WO và ticket **giữ nguyên trạng thái**, nội dung bổ sung (thời gian, người bổ sung) ghi thêm vào kết quả WO và nhật ký ticket.
7. **Nâng mức** (escalate) khi cần: P4 → P3 → P2 → P1.
8. **Đóng ticket**: thường ticket tự đóng sau **happy call** hài lòng (mục 4.6); đóng thủ công khi đã khắc phục và khách xác nhận.

**Dashboard CSKH** cho biết ticket mới, đang xử lý, vi phạm SLA, theo người xử lý, và lịch hẹn trong ngày.

## 7.2 Portal khách hàng (tiếp nhận yêu cầu)

Khách hàng tự đăng ký và gửi yêu cầu tại **https://cskh.lewutech.vn** (hoặc `<địa chỉ hệ thống>/portal`) (giao diện tiếng Việt / tiếng Anh, dùng tốt trên điện thoại):

- **Đăng ký** bằng email + mật khẩu (xác nhận qua email nếu đã cấu hình Email ở Cấu hình chung), cập nhật hồ sơ, đổi / quên mật khẩu.
- **Gửi yêu cầu**: *Đăng ký mua dịch vụ*, *Đăng ký dùng thử*, *Báo sự cố kỹ thuật*, *Khiếu nại*, *Góp ý* — kèm tệp (PDF, ảnh, Word, Excel ≤ 10 MB). Theo dõi trạng thái, đọc phản hồi, **đánh giá mức độ hài lòng** (1–5 sao) khi đã xử lý.
- Khi tài khoản được **liên kết với khách hàng CRM**, khách xem thêm **Hợp đồng** và **Hỗ trợ kỹ thuật** (ticket) của mình; báo sự cố tự tạo ticket.
- **App điện thoại "LewuTech CSKH"** (Android; iPhone khi phát hành App Store): cùng chức năng portal, chụp ảnh sự cố đính kèm ngay, nhận **thông báo** khi yêu cầu có phản hồi / đổi trạng thái. Khách tải tại **https://cskh.lewutech.vn/portal/app** hoặc nút *Tải app Android* trên trang chủ portal (cài file APK: cho phép "Cài ứng dụng không rõ nguồn" nếu điện thoại hỏi). Đăng nhập bằng đúng tài khoản portal.

Nhân viên xử lý ở **Chăm sóc khách hàng › Yêu cầu từ portal** (người không có module Chăm sóc khách hàng: **Kinh doanh › Yêu cầu từ portal**):

- Thẻ **Yêu cầu**: lọc theo trạng thái / loại; bấm **Xử lý** để xem chi tiết, đổi trạng thái, phân công, **trả lời khách** (gửi email và hiện trên portal), **Tạo / liên kết khách hàng CRM** (tạo khách hàng tiềm năng + người liên hệ; trùng MST thì liên kết khách có sẵn), **Tạo ticket** cho sự cố / khiếu nại.
- Thẻ **Tài khoản khách hàng** (Quản lý KD, BGĐ, Quản trị): liên kết tài khoản với khách hàng theo mã KH hoặc MST, xác nhận email thay khách, mở khóa (sau 5 lần đăng nhập sai bị khóa 15 phút), khóa tài khoản.
- Mỗi yêu cầu / tài khoản mới đều có thông báo cho người phụ trách. Quy trình chi tiết: QT-11.

# 8. Phân hệ Mua hàng

## 8.1 Yêu cầu mua (PR)

**Mua hàng › Yêu cầu mua (PR)**: tạo PR (vật tư, số lượng, lý do), **Gửi duyệt**. Admin/BGĐ **Duyệt** hoặc **Từ chối**. PR đã duyệt được **chuyển thành PO**.

## 8.2 Đơn đặt hàng (PO)

**Mua hàng › Đơn đặt hàng (PO)**: chọn nhà cung cấp, kho nhận, đơn giá, VAT, ngày dự kiến giao. Bấm **Xác nhận** để gửi NCC. Có thể in/xuất PO.

## 8.3 Nhận hàng và nhập kho theo PO

1. **Mua hàng › Nhận hàng**: ghi nhận số lượng NCC giao theo phiếu giao hàng. Nhận đủ thì PO tự đóng.
2. **Kho vật tư › Phiếu nhập / xuất › Nhập kho theo PO**: Thủ kho chọn PO đã nhận, **quét serial** (thiết bị), nhập số lô, rồi bấm lưu để lập phiếu nhập kho và cộng tồn. Trên app có quét serial liên tục.

## 8.4 Hóa đơn NCC, thanh toán, công nợ, trả hàng

- **Hóa đơn NCC**: lập từ PO (số lượng không vượt phần chưa lập hóa đơn), nhập số hóa đơn, ngày hóa đơn. Trạng thái: Nháp → Đã xác minh → Đã duyệt.
- **Thanh toán**: ghi nhận thanh toán cho hóa đơn. Trạng thái tự chuyển *Trả một phần* / *Đã thanh toán*.
- **Công nợ NCC**: tổng hợp phải trả theo nhà cung cấp.
- **Trả hàng NCC**: lập phiếu trả (thiết bị kèm serial), xác nhận để hệ thống lập phiếu xuất và trừ tồn.

# 9. Phân hệ Kế toán

## 9.1 Kết nối MISA

Đường dẫn: **Kế toán › Kết nối MISA** (Admin, BGĐ, Kế toán).

![Xuất chứng từ sang MISA](images/09_misa.jpg)

**Thiết lập ban đầu** (làm một lần, tab **⚙ Tài khoản & kho**):
- Khai **tài khoản mặc định**: TK công nợ, thuế GTGT, TK Nợ khi xuất lắp đặt/xuất dùng, TK thừa/thiếu kiểm kê.
- Khai **TK kho** và **mã kho MISA** theo từng nhóm hàng (ví dụ thiết bị → kho 156, TK 1561; công cụ dụng cụ → TK 1531), hoặc mã kho MISA theo từng kho WMS.

![Khai báo tài khoản và kho](images/10_misa_acc.jpg)

**Ghép mã** (tab **Ghép mã vật tư / Ghép mã NCC**): nếu mã trên MISA khác mã WMS, bấm **⬇ Tải danh sách (Excel)**, điền cột **Mã MISA**, rồi **⬆ Nhập file đã điền**. Để trống thì dùng mã WMS.

**Xuất chứng từ hằng kỳ**
1. Tab **⬇ Xuất chứng từ**: chọn **Loại chứng từ** (Mua hàng / Phiếu xuất kho / Điều chỉnh kiểm kê / Chuyển kho) và khoảng ngày.
2. Xem trước danh sách; đọc kỹ cảnh báo vật tư/NCC chưa ghép mã.
3. Giữ tích **Chỉ chứng từ chưa xuất** và **Đánh dấu đã xuất**, bấm **⬇ Tải file Excel cho MISA**.
4. Trên MISA: phân hệ tương ứng › **Nhập từ Excel** › chọn file › bước **Ghép dữ liệu** kiểm tra cột tự khớp (lần đầu ghép tay nếu cần) › thực hiện.

Đơn giá phiếu xuất để trống để MISA tự tính giá xuất kho. Nhập lỗi cần xuất lại thì bấm **bỏ đánh dấu** ở chứng từ đó.

## 9.2 Giá vốn và lợi nhuận

Đường dẫn: **Kế toán › Giá vốn & lợi nhuận**.

![Báo cáo lợi nhuận gộp](images/11_profit.jpg)

- **⚙ Cấu hình & tồn đầu kỳ**: chọn phương pháp **Bình quân cuối kỳ (tháng)** (mặc định, giống MISA) hoặc **Bình quân tức thời**. Nhập **tồn đầu kỳ**: tải file mẫu, điền số lượng và giá trị từ báo cáo *Tổng hợp tồn kho* của MISA, chọn tháng bắt đầu, bấm **⬆ Nhập file**.
- **📦 Nhập – xuất – tồn (giá trị)**: chọn tháng để xem tồn đầu, nhập mua, nhập khác, xuất, tồn cuối và đơn giá bình quân từng mặt hàng; đối chiếu với báo cáo cùng tên trên MISA.
- **📈 Lợi nhuận gộp**: chọn khoảng ngày và cách xem (theo WO kinh doanh, khách hàng, tháng, NV kinh doanh). Doanh thu là báo giá trước VAT; giá vốn là vật tư, thiết bị của các WO kỹ thuật gắn với WO kinh doanh. Hai bảng phía dưới liệt kê vật tư dùng cho WO không gắn hợp đồng và các khoản xuất tiêu hao, thiếu hụt.

![Cấu hình phương pháp tính giá và tồn đầu kỳ](images/12_cost_cfg.jpg)

# 10. Ứng dụng di động

## 10.1 Cài đặt

- **Android**: tải tệp **LewuTech-x.y.z-bN.apk** mới nhất từ địa chỉ Phòng CNTT cung cấp (mục *Releases* của kho mã nguồn), mở tệp để cài. Lần đầu cần cho phép "Cài ứng dụng không rõ nguồn gốc".
- **iPhone**: cài qua **TestFlight** theo lời mời của Phòng CNTT.
- Cài bản mới: cài đè lên bản cũ, không cần gỡ.

## 10.2 Đăng nhập và sử dụng

1. Mở app, nhập **địa chỉ máy chủ** (nếu chưa được điền sẵn), tên đăng nhập và mật khẩu như trên web. Phiên đăng nhập giữ 60 ngày; đổi mật khẩu sẽ phải đăng nhập lại.
2. Các tab: **Trang chủ, Công việc, Kho, Mua hàng, Kinh doanh, Duyệt, Thêm**, tự ẩn/hiện theo vai trò.
3. Tab **Duyệt** gom mọi chứng từ chờ bạn duyệt (báo giá, WO KD, hợp đồng, PR, PO, hóa đơn NCC). Duyệt hoặc từ chối ngay trên điện thoại.
4. **Quét mã**: các ô có biểu tượng quét dùng camera đọc mã vạch/QR serial. Màn hình kiểm kê có chế độ **Quét liên tục**: điện thoại rung khi ghi nhận, rung 2 lần khi serial lệch.
5. **Thông báo đẩy**: tab **Thêm › Bật & gửi thử thông báo**, cho phép thông báo khi được hỏi. Bấm vào thông báo để mở đúng màn hình.
6. **Nghiệm thu WO** (tab *Công việc* › WO › **Nghiệm thu**): chọn thuê bao (khóa sẵn mã Kinh doanh đã khai), nhập **thông số kỹ thuật** (công nghệ, POP, thiết bị kết cuối, port, VLAN, IP, PPPoE), chọn **serial thực tế** của từng thiết bị (chạm vào serial), nhập số lượng vật tư / số mét cáp. Chi tiết mục 4.5.
7. **Đăng xuất**: tab **Thêm › Đăng xuất** (máy sẽ ngừng nhận thông báo của tài khoản đó).
8. App chưa có *Trao đổi nội bộ*, *Dashboard kinh doanh*, *Tra cứu thuê bao* — dùng trình duyệt trên điện thoại (giao diện web tự xếp 1 cột).
9. Tính năng mới của app chỉ có sau khi Phòng CNTT phát hành bản cài mới (mục *Releases*); máy chủ luôn kiểm tra lại mọi điều kiện (ví dụ app cũ nghiệm thu không chọn serial sẽ bị từ chối).

# 11. Cấu hình chung (quản trị)

## 11.1 Các thẻ cấu hình

**Hệ thống › Cấu hình chung** (chỉ tài khoản Quản trị) gồm các thẻ **Công ty & logo, Giao diện, Phiên đăng nhập, Phân quyền, Thông báo đẩy, Ngân hàng, Tỷ giá USD, Ngôn ngữ, Biểu mẫu, Email, App khách hàng**.

**🔔 Thông báo đẩy** — đẩy thông báo xuống điện thoại (Android, iPhone) qua Firebase:
- Khung **Máy chủ gửi thông báo**: trạng thái (đang hoạt động / lỗi gì), file khóa service account đang dùng (dự án, email dịch vụ — khóa bí mật không bao giờ hiện). Lấy file khóa ở Firebase console › Project settings › Service accounts › *Generate new private key*, chọn file › **Tải lên & kích hoạt** (hệ thống tự lưu đúng chỗ, khóa quyền, dùng ngay), rồi xóa file khỏi máy tính.
- **Gửi thử**: chọn người › **Gửi thử** tới mọi điện thoại của người đó; báo số thiết bị nhận / lỗi.
- **Tin nhắn chat**: bật / tắt đẩy tin nhắn riêng và tin nhắn nhóm (bị nhắc tên @ luôn có thông báo).
- **Cấu hình Firebase trong từng app**: cho biết app nhân viên / app khách hàng trên Android / iPhone đã có file cấu hình Firebase chưa; mở *Các bước bổ sung app vào Firebase* để xem cách thêm. Thiếu file thì phải bổ sung rồi build lại app mới có thông báo.
- **Thiết bị app nhân viên**: ai đã bật thông báo trên máy nào, phiên bản app, lỗi gần nhất; **Gỡ** thiết bị không dùng nữa.

**Công ty & logo** — tải logo (PNG/JPG/WEBP/SVG ≤ 2 MB) và nhập thông tin công ty (tên Việt/Anh, địa chỉ, MST, điện thoại, hotline, email, website, tài khoản ngân hàng, người đại diện). Logo và tên hiện ở menu trái, trang đăng nhập, phiếu in và portal khách hàng; chưa có logo thì hiện chữ viết tắt.

**Phiên đăng nhập** — thời gian **tự đăng xuất khi không thao tác**: *Web nội bộ* 1–1440 phút (nút chọn nhanh 5 phút … 8 giờ); *App điện thoại nhân viên* 0–10080 phút, **0 = không tự đăng xuất**, để trống = giống web. Áp dụng cho mọi người trong vòng 30 giây; app đọc giá trị mới khi mở lại. Không ảnh hưởng portal / app khách hàng.

**Giao diện** — chỉnh màu sắc và trang đăng nhập, có **xem trước ngay** bên phải (bấm *Lưu giao diện* mới áp dụng cho mọi người):
- **Màu chủ đạo**: chọn nhanh ở dãy màu hoặc nhập mã `#RRGGBB`. Áp cho nút, liên kết, ô logo trên menu, trang đăng nhập, portal khách hàng. Người dùng đã tự chọn màu riêng (biểu tượng bảng màu góc trên) vẫn giữ màu của họ.
- **Logo — vị trí & kích thước trên trang đăng nhập**: chọn *Góc trên trái*, *Giữa phía trên*, *Trên tiêu đề*, *Giữa khung* (căn giữa cả nội dung) hoặc *Trên khung đăng nhập* (nền trắng, dùng logo gốc); kéo thanh trượt / bấm − + để chỉnh chiều cao 24–160 px (điện thoại tự thu tối đa 40 px); tích *Hiện tên công ty cạnh logo* nếu muốn.
- **Logo trên nền màu**: *Tự động* — dùng logo riêng cho nền màu nếu đã tải lên (bản trắng / nền trong suốt), chưa có thì hệ thống **tự xóa nền trắng** của logo chính để logo nằm liền trên nền màu chủ đạo; tích *Xóa cả vùng trắng bên trong logo* nếu còn khe trắng giữa các chữ (không dùng khi logo có chữ màu trắng). *Ô trắng* — đặt logo gốc trên ô trắng bo góc. *Giữ nguyên* — logo gốc đã trong suốt.
- **Trang đăng nhập**: nền khung bên trái (màu chủ đạo / tối / màu khác), tiêu đề lớn, mô tả, tối đa 4 điểm nổi bật (chọn biểu tượng + tiêu đề + mô tả; để trống tiêu đề để bỏ dòng), tiêu đề và dòng phụ của khung đăng nhập, ghi chú dưới nút, chân trang (dùng được `{year}`, `{company}`). Ô để trống = nội dung mặc định. **Khôi phục mặc định** (bấm 2 lần) đưa tất cả về như ban đầu.

**Ngôn ngữ** — ngôn ngữ cho **portal khách hàng** và tài liệu gửi khách (hệ thống nội bộ giữ tiếng Việt). Có sẵn tiếng Việt (mặc định) và tiếng Anh; **+ Thêm ngôn ngữ** bằng mã ISO (vd *ja*, *ko*, *zh-cn*), rồi điền bản dịch từng chuỗi trong bảng (ô trống hiện tiếng Anh) → **Lưu bản dịch**. Bật / tắt, đặt mặc định từng ngôn ngữ.

**Biểu mẫu** — kho mẫu tài liệu: biên bản bàn giao, nghiệm thu, khảo sát, sự cố, thu hồi thiết bị, hợp đồng, báo giá, phiếu đề nghị… (Word, Excel, PDF ≤ 20 MB). **⬆ Bản mới** tải lên phiên bản mới, giữ lịch sử các phiên bản; **Ẩn** để thôi dùng. Nhân viên tải mẫu ở mục **Biểu mẫu** trên menu (ngay dưới Trang chủ). Phần **Mẫu hệ thống** cho phép thay mẫu Word dùng khi *Xuất Word* hợp đồng / phụ lục: hệ thống kiểm tra cú pháp trường `{{ … }}` và giữ bản cũ trước khi thay.

**Email** — máy chủ gửi email (SMTP): máy chủ, cổng, kiểu bảo mật, tài khoản, mật khẩu (được mã hóa), email và tên người gửi, email nhận trả lời. **Gửi email thử** để kiểm tra. Dùng cho portal khách hàng (xác nhận đăng ký, đặt lại mật khẩu, báo yêu cầu đã xử lý).

**App khách hàng** — phát hành app Android "LewuTech CSKH" cho khách: tải file `.apk` mới nhất từ GitHub (Releases › *LewuTech CSKH*), chọn file → **Phát hành** (bản cũ được thay). Thẻ hiển thị phiên bản đang phát hành và **liên kết gửi khách** (`<địa chỉ portal>/portal/app`, có nút Sao chép); **Gỡ bản cài** để tạm ngừng (bấm 2 lần). Khi có bản cài, trang chủ portal hiện nút *Tải app Android*.

**Danh mục ngân hàng** — tên viết tắt, tên tiếng Việt, tên tiếng Anh, mã SWIFT, thứ tự hiển thị. Đã có sẵn 19 ngân hàng phổ biến; thêm / sửa / tạm ngừng tùy ý. Khi nhập **Ngân hàng** ở *Hồ sơ pháp nhân khách hàng* hoặc *Bên A hợp đồng*, ô nhập gợi ý theo danh mục (gõ tên hoặc tên viết tắt, vd "ACB"); chọn xong tên tiếng Việt được chuẩn hóa và **tên tiếng Anh tự điền**. Bản dịch tiếng Anh của hợp đồng cũng lấy tên ngân hàng theo danh mục.

**Tỷ giá USD** — tỷ giá dùng cho báo giá USD:

- **Nguồn**: *Vietcombank (tự động)* lấy tỷ giá công bố của Vietcombank; *Chỉ dùng tỷ giá nhập thủ công* khi công ty áp tỷ giá riêng.
- **Loại tỷ giá**: *Mua chuyển khoản* (mặc định — tỷ giá ngân hàng mua vào khi khách thanh toán chuyển khoản USD), *Bán ra* hoặc *Mua tiền mặt*.
- **Tự động cập nhật** và **chu kỳ** (giờ, mặc định 4): máy chủ tự tải tỷ giá mới; bấm **Cập nhật ngay** để tải lập tức.
- **Điều chỉnh (± VND)**: cộng / trừ một khoản cố định vào tỷ giá áp dụng để dự phòng chênh lệch.
- **Nhập tỷ giá thủ công**: khi máy chủ không ra được Internet hoặc cần tỷ giá riêng.
- **Lịch sử tỷ giá**: 30 lần cập nhật gần nhất, ai nhập, lúc nào.

Báo giá đã chốt tỷ giá **không tự đổi** khi tỷ giá hệ thống thay đổi — người làm báo giá chủ động bấm cập nhật khi cần.

**Sao lưu & phục hồi** (Hệ thống › Sao lưu & phục hồi, chỉ Quản trị):

- Trang đầu cho biết **lần sao lưu gần nhất**, lịch tự động, số bản trên máy chủ và nơi lưu ngoài.
- **Sao lưu ngay**: tạo bản sao lưu CSDL (và tệp đính kèm nếu chọn), tự đẩy sang máy chủ khác (SFTP) / Google Drive nếu đã bật.
- **Cấu hình**: giờ tự sao lưu, số bản giữ lại ở từng nơi, có kèm tệp đính kèm hay không, thông tin SFTP / Google Drive và nút **Kiểm tra kết nối**.
- **Bản sao lưu trên VPS**: tải xuống, phục hồi, xóa. **Tải lên bản sao lưu** để phục hồi từ tệp lấy ở nơi khác.
- **Phục hồi**: thay toàn bộ dữ liệu hiện tại bằng dữ liệu trong bản sao lưu — mọi thay đổi sau thời điểm đó sẽ mất. Phải gõ **PHUC HOI** và nhập lại mật khẩu; hệ thống tự sao lưu an toàn trước khi phục hồi. Báo mọi người ngừng thao tác trong lúc phục hồi.
- **Nhật ký**: mọi lần sao lưu / phục hồi, ai làm, kết quả từng nơi lưu. Có lỗi thì Quản trị nhận thông báo.

## 11.2 Cấu hình phân quyền

**Cấu hình chung › 🛡 Phân quyền** (chỉ Quản trị):

1. **Module theo vai trò:** bảng vai trò × module (*Kho vật tư & Kỹ thuật*, *Kinh doanh (CRM)*, *Chăm sóc khách hàng*, *Mua hàng*). Tích để vai trò dùng được module; Quản trị luôn đủ module. Người dùng đã **tùy chỉnh module riêng** (Hệ thống › Người dùng › Sửa) vẫn theo tùy chỉnh đó.
2. **Chức năng Chăm sóc khách hàng:** bảng chức năng × vai trò — *Tạo ticket*, *Phân công*, *Xử lý ticket* (ghi nhật ký, hẹn lịch, đánh dấu đã khắc phục), *Tạo WO sự cố*, *Đóng ticket*, *Leo thang*, *Happy call*, *Đóng WO không liên hệ được*. Chỉ áp dụng cho người đã có module Chăm sóc khách hàng; tài khoản *Chỉ xem* chỉ xem.
3. **Chức năng Thuê bao:** bảng chức năng × vai trò — *Xem / tra cứu thuê bao*, *Tạo thuê bao / khai báo mã* (gồm tạo WO kinh doanh triển khai, đổi mã), *Sửa thông tin dịch vụ*, *Sửa cước*, *Sửa thông số kỹ thuật*, *Chặn / mở / tạm ngưng*, *Thanh lý thuê bao*. Mặc định xem bảng ở mục 6.5. Bỏ quyền *Xem* thì menu Thuê bao / Tra cứu thuê bao ẩn đi.
4. Bấm **💾 Lưu phân quyền**: áp dụng trong vòng 30 giây, không cần khởi động lại (người đang mở trang tải lại để thấy menu / nút mới). **↺ Khôi phục mặc định** đưa về phân quyền ban đầu.

Mặc định: module như trước (Điều phối, KTV, Trưởng nhóm KT, NOC, RMA, BGĐ, Quản trị có Chăm sóc khách hàng); mọi chức năng ticket cho tất cả vai trò có module; *Happy call*: BGĐ, Điều phối, NOC, Trưởng nhóm KT; *Đóng WO không liên hệ được*: BGĐ, Điều phối, Trưởng nhóm KT. Muốn Quản lý KD / Kinh doanh gọi happy call: bật module Chăm sóc khách hàng cho vai trò đó rồi tích *Happy call*.

# 12. Câu hỏi thường gặp

| Tình huống | Cách xử lý |
|---|---|
| Không thấy menu/nút được mô tả | Tài khoản chưa có quyền. Liên hệ Quản trị hệ thống. |
| App báo "Máy chủ chưa có chức năng này (404)" | Máy chủ chưa được cập nhật. Báo Phòng CNTT. |
| Không nhập được số lẻ cho hàng "Cái" | Đúng quy định: hàng đếm được chỉ nhập số nguyên. |
| Phiếu nhập/xuất lập sai số lượng | Thủ kho tổng/BGĐ sửa bằng nút ✏ trong chi tiết phiếu (ghi lý do). |
| Hàng chuyển đến nhưng không thấy trong tồn kho | Phiếu đang **Đang chuyển**: người nhận phải bấm **Chấp nhận**. |
| Quét serial báo "Thừa – đang lắp đặt" khi kiểm kê | Serial trên sổ đã lắp cho khách. Kiểm tra lại thực tế; nếu đã thu hồi thì lập phiếu thu hồi trước, hoặc bỏ ghi nhận serial đó. |
| Không nhận được thông báo trên điện thoại | Kiểm tra quyền thông báo của app, thử **Bật & gửi thử thông báo**; nếu vẫn lỗi, báo Phòng CNTT. |
| Quên mật khẩu | Liên hệ Quản trị hệ thống để đặt lại. |
| Nghiệm thu báo "Dịch vụ … chưa có mã thuê bao" | Kinh doanh phụ trách mở WO kinh doanh › khung **Thuê bao của dịch vụ** › khai báo mã (Sales đã nhận thông báo). Khai xong KTV mở lại hộp Nghiệm thu. |
| Nghiệm thu báo "Thiết bị / vật tư yêu cầu cho WO này chưa xuất về kho KTV (YC-…)" | Chờ thủ kho xuất và KTV **Chấp nhận** phiếu; không cần nữa thì người lập **Hủy** yêu cầu hoặc thủ kho **Đóng** yêu cầu. |
| Hộp Nghiệm thu không có serial nào để chọn | Thiết bị chưa vào kho KTV: kiểm tra phiếu xuất đang chuyển và bấm **Chấp nhận**. Có hàng thực tế mà hệ thống không có: báo thủ kho kiểm kê kho KTV. |
| Nghiệm thu báo "Dịch vụ có thiết bị — chọn thiết bị và serial" / "KHÔNG có thiết bị" | Làm theo lựa chọn Có / Không có thiết bị trên WO kinh doanh; chọn sai thì Kinh doanh đổi ở khung *Thuê bao của dịch vụ* (trước khi nghiệm thu). |
| Không thấy nút **+ Thuê bao** / không sửa được ô của thuê bao | Thuộc quyền vai trò khác (mục 6.5); đề nghị Quản trị chỉnh ở *Phân quyền › Chức năng Thuê bao* nếu cần. |
| Giá trị hợp đồng hiển thị 0 đ | Hợp đồng chưa có dòng bảng giá: mở hợp đồng (hoặc Phụ lục 01) nhập bảng giá rồi **Lưu**; giá trị tự tính lại. |
| Giá trị hợp đồng có nhãn *tạm tính* | Hợp đồng chưa có ngày bắt đầu / hết hạn nên cước tháng, gói chu kỳ đang tính 12 tháng — nhập đủ ngày rồi **Lưu**. |
| Dashboard kinh doanh trống sau khi cập nhật phần mềm | Máy chủ chưa khởi động lại: Quản trị chạy `sudo systemctl restart wms`, rồi tải lại trang bằng **Ctrl + F5**. |
| % đạt chỉ tiêu hiện "—" | Chưa đặt chỉ tiêu cho kỳ / nhân viên đó: Quản lý KD bấm **🎯 Thiết lập chỉ tiêu**. |

# Phụ lục A. Trạng thái chứng từ thường gặp

| Đối tượng | Trạng thái |
|---|---|
| Thiết bị (serial) | Tồn kho · KTV đang giữ · Đang chuyển · Đã lắp đặt · Đã thu hồi · Đang bảo hành · Đã thanh lý · Đã mất |
| Phiếu nhập/xuất | Nháp · Đang chuyển · Đã xác nhận · Đã hủy |
| WO kỹ thuật | Chờ xử lý · Đang thực hiện · Hoàn thành · 📞 Chờ happy call · 🔒 Đã đóng · Hủy (WO cũ có thể còn *Chờ điều chuyển*) |
| WO kinh doanh | Chờ bắt đầu · Đang thực hiện · Hoàn thành · Đã hủy |
| Thuê bao | Chờ đấu nối · Đang hoạt động · Chặn 1 chiều · Chặn 2 chiều · Tạm ngưng · Đã thanh lý |
| Yêu cầu xuất kho | Chờ xuất · Xuất một phần · Đã xuất đủ · Đã đóng · Từ chối · Đã hủy |
| Ticket | Đang mở · Đã phân công · Đang xử lý · Đã khắc phục · Đã đóng (mức ưu tiên P1–P4) |
| Báo giá | Nháp · Chờ duyệt · Đã duyệt · Đã gửi · KH chấp nhận · Từ chối · Hết hạn |
| Hợp đồng / phụ lục | Nháp · Chờ duyệt · Đã duyệt · Hiệu lực · Hết hạn · Đã hủy |
| PR | Nháp · Đã gửi duyệt · Đã duyệt · Từ chối · Đã chuyển PO |
| PO | Nháp · Đã xác nhận · Nhận một phần · Đã nhận đủ (đóng) · Đã hủy |
| Hóa đơn NCC | Nháp · Đã xác minh · Đã duyệt · Trả một phần · Đã thanh toán · Đã hủy |
| Phiếu kiểm kê | Đang kiểm kê · Chờ duyệt · Đã duyệt & điều chỉnh · Đã hủy |

# Phụ lục B. Bảng thuật ngữ chuẩn

Áp dụng thống nhất trên web, app di động, tài liệu và biểu mẫu (chuẩn hóa 12/2026).

**Quy tắc chính tả:** đặt dấu thanh theo kiểu truyền thống, giống văn bản pháp quy và phần mềm kế toán: **hóa đơn, xóa, hủy, khóa, tùy chọn** (không viết *hóa, xóa, hủy, khóa, tùy*). Tiêu đề và nút viết hoa chữ đầu câu: *Thêm khách hàng*, không viết *Thêm Khách Hàng*. Không ghép tiếng Anh trong ngoặc sau tiếng Việt, ví dụ không viết *Nhập kho / Inbound* hay *Vai trò (Role)*.

| Thuật ngữ chuẩn | Viết tắt dùng được | Không dùng | Ghi chú |
|---|---|---|---|
| WO kỹ thuật / WO kinh doanh | WO | Work Order, Work Orders, đơn công việc | WO = phiếu công việc; KD tạo WO kinh doanh, KT thực hiện WO kỹ thuật |
| Khách hàng | KH (trong bảng, cột hẹp) | Customer | *Khách hàng tiềm năng* = chưa ký hợp đồng |
| Báo giá | BG (mã chứng từ) | Quotation | |
| Hợp đồng | HĐ | Contract | *HĐ hiệu lực* thay cho *HĐ active* |
| Nhà cung cấp | NCC | Supplier, Vendor | |
| Hóa đơn NCC | | Invoice | |
| Yêu cầu mua / Đơn đặt hàng | PR / PO | | Giữ PR, PO vì đã quen dùng |
| Nhập kho / Xuất kho / Điều chuyển | | Inbound / Outbound / Transfer | |
| Thiết bị quản lý theo serial | | Serialized | |
| Kỹ thuật viên | KTV | Technician | |
| Kinh doanh (nhân viên) | Sales, NV KD | Sale | *Sales phụ trách*, *Sales hỗ trợ* |
| Ban Giám đốc | BGĐ | Ban Giám Đốc, Director | |
| Người dùng | | user | *Thêm người dùng*, *Tất cả người dùng* |
| Tên đăng nhập | | Username | |
| Vai trò | | Role | |
| Phân hệ | | module | Kho vật tư, Kinh doanh, Kỹ thuật & Hỗ trợ, Mua hàng, Kế toán |
| Đặt lại mật khẩu | | Reset mật khẩu | |
| Hạn hoàn thành / Hạn phản hồi / Hạn khắc phục | Hạn | Deadline | |
| Tải lên / Tải xuống | | upload / download | |
| File mẫu | | template | |
| Bấm | | Click | *Bấm để chọn file…* |
| Xuất Excel | | Export Excel | |
| Địa điểm (lắp đặt) | | site | *Mã địa điểm*, *Người liên hệ tại địa điểm* |
| Ưu tiên: Thường / Khẩn / Nghiêm trọng | | normal / urgent / critical | Ticket dùng P1–P4 |
| Loại giá: Niêm yết / Thỏa thuận | | listed / negotiated | |
| Thuê bao đầu vào | | input | Kênh thuê của nhà mạng |
| Kiểm kê | | Stocktake | |
| Dashboard | | Bảng điều khiển | Giữ *Dashboard* vì đã quen dùng |
| Ticket (sự cố) | | Phiếu sự cố | Giữ *Ticket* vì đã quen dùng |
| Serial, SLA, MST, VAT, RMA, NOC | | | Giữ nguyên |
| Thuê bao | TB | Subscriber | Mỗi kênh / đường truyền / dịch vụ đang cung cấp cho khách |
| POP | | Điểm tập trung | Giữ nguyên *POP* |
| Thiết bị kết cuối | | OLT, DSLAM, switch (khi nói chung) | Thiết bị phía nhà mạng mà thuê bao đấu vào |
| Chỉ tiêu KPI | Chỉ tiêu | Target | |
