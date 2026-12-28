# Orderly Food • Chạy tại máy bằng Docker Compose

Đây là bản lab đặt đồ ăn, đồ uống gồm 11 repo Git độc lập. Repo này quản lý hạ tầng và các bài kiểm thử liên dịch vụ. Giữ 10 repo ứng dụng cùng cấp với orderly-infra để Docker Compose tìm được từng thư mục build.

## 1. Khởi động và tạo quản trị viên

Dùng Docker Desktop ở chế độ Linux containers hoặc Docker Engine với Compose v2. Cần Internet cho lần tải image và thư viện đầu tiên. Không cần tài khoản AWS. Mở terminal trong orderly-infra.

```bash
cp .env.example .env
```

Sửa hai dòng sau trong .env trước khi chạy lần đầu. Tự đặt mật khẩu riêng từ 8 đến 128 ký tự. Tên đăng nhập dài 3 đến 32 ký tự, có thể dùng chữ cái Latin không dấu, chữ số, dấu chấm, gạch dưới và gạch ngang. Tên được chuyển thành chữ thường.

```dotenv
ADMIN_USERNAME=admin
ADMIN_PASSWORD=''
```

Điền mật khẩu giữa hai dấu nháy đơn. Không dùng chuỗi trống nếu muốn tự động tạo admin. File .env được bỏ qua bởi Git và nằm ngoài các thư mục build. Hai biến chỉ được truyền vào container auth. Có thể dùng biến môi trường của shell thay .env. Không chia sẻ nội dung .env hoặc kết quả đầy đủ của docker compose config.

```bash
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps
```

Mở [cửa hàng](http://localhost:8080), bấm **Đăng nhập** ở góc trên bên phải, dùng tên và mật khẩu vừa đặt. Admin được đưa thẳng đến Quản trị. Trên màn hình nhỏ, bấm biểu tượng người dùng. Nếu Compose chưa hỗ trợ --wait, bỏ cờ này và theo dõi docker compose ps đến khi web healthy.

- Khi chưa có quản trị viên và ADMIN_PASSWORD có giá trị, auth tạo tài khoản đầu tiên, lưu mật khẩu dưới dạng hash scrypt có salt. Nếu tên đã thuộc về khách hàng, auth sẽ dừng để tránh cấp nhầm quyền. Chọn tên khác rồi chạy lại.
- Nếu đã có quản trị viên, thay đổi biến môi trường không đổi mật khẩu, tên hay quyền đã lưu. Sau khi tạo thành công có thể xóa mật khẩu trong .env và chạy `docker compose up -d --force-recreate auth` để bỏ biến khỏi container. Không dùng thao tác xóa volume để đổi mật khẩu.
- Nếu đã chạy với mật khẩu rỗng, sửa .env rồi chạy `docker compose up -d --force-recreate auth`. Cách khác khi chưa có admin là `docker compose exec auth python admin.py` để đặt mật khẩu tương tác cho tên admin.
- Bản này dùng project Compose orderly-food với volume riêng. Dữ liệu và tài khoản bản cửa hàng cũ không được nhập sang. Nếu bản cũ còn chạy, dừng bằng `docker compose stop` trong thư mục cũ hoặc đổi WEB_PORT, S3_PORT và RABBIT_PORT trong .env mới. Giữ nguyên cổng nội bộ.

## 2. Thử quy trình đặt món

1. Quản trị viên vào **Chi nhánh → Thêm chi nhánh**. Có sẵn hai chi nhánh ví dụ là Cầu Giấy và Hoàn Kiếm. Mỗi chi nhánh có 9 món, tồn ban đầu 12 phần mỗi món.
2. Vào **Tài khoản → Tạo tài khoản**, chọn Nhân viên rồi chọn chi nhánh. Có thể bấm Phân quyền để chuyển vai trò hoặc đổi chi nhánh của một tài khoản đã đăng ký.
3. Mở một hồ sơ trình duyệt khác hoặc cửa sổ riêng tư để thử làm khách. Chọn chi nhánh, thêm món và thanh toán. Dùng tên, số điện thoại và địa chỉ giả. Khách có thể nhập ghi chú cho bếp. Tự đến lấy có phí 0 ₫, giao tiêu chuẩn 15.000 ₫, giao nhanh 25.000 ₫.
4. Đăng nhập bằng tài khoản nhân viên trên một phiên trình duyệt riêng. Mở đơn, xem món, số lượng, thông tin nhận hàng, ghi chú và bấm nút chuyển từng bước. Nhân viên chỉ thấy và xử lý đơn thuộc chi nhánh được phân công. Khách theo dõi trong **Đơn của tôi** và chuông thông báo.
5. Vào **Quản trị → Doanh thu**, chọn ngày và chi nhánh. Báo cáo gồm tiền món sau khi tách phí giao, số đơn hoàn tất, phí giao và tổng thu. Ví dụ hai ly trà đào giao tiêu chuẩn cho doanh thu tiền món 78.000 ₫ và tổng thu 93.000 ₫. Báo cáo tính theo ngày hoàn tất tại Việt Nam, bao gồm hai đầu khoảng ngày. Đơn mới, đơn đang xử lý và đơn hủy chưa được ghi doanh thu.
6. Bấm biểu tượng thùng rác trong danh sách tài khoản để xóa sau xác nhận. Xóa tài khoản loại bỏ thông tin đăng nhập và chặn các phiên cũ tại lần gọi API tiếp theo. Dữ liệu đơn hàng, thông tin giao nhận, lịch sử thao tác và các bản ghi liên quan vẫn còn để đối soát. Tài khoản tạo lại có ID khác. Không thể tự xóa hoặc tự đổi quyền.

| Trạng thái | Bước tiếp theo |
| --- | --- |
| Đang thanh toán | Worker xác nhận hoặc hủy nếu thiếu món hay thanh toán bị từ chối |
| Đã xác nhận | Nhân viên bấm Bắt đầu chuẩn bị |
| Đang chuẩn bị | Bấm Món đã sẵn sàng |
| Sẵn sàng | Giao tận nơi chuyển sang Đang giao. Tự đến lấy chuyển thẳng sang Hoàn tất |
| Đang giao | Bấm Hoàn tất đơn |
| Hoàn tất hoặc đã hủy | Không cho chuyển tiếp |

Việc đặt đơn dùng phiên bản giỏ và Idempotency-Key. Worker giữ tồn kho theo chi nhánh, thanh toán giả lập và hoàn tồn khi bị từ chối. Các sự kiện được ghi cùng giao dịch đổi trạng thái rồi phát tới RabbitMQ. Hộp thông báo loại trùng theo cặp mã đơn và trạng thái. Thanh toán, vận chuyển và chi nhánh có sẵn là dữ liệu mô phỏng. Chưa có hủy hoặc hoàn tiền thủ công cho đơn đã thanh toán.

### Thực đơn, giá và tồn kho

| Vai trò | Thao tác |
| --- | --- |
| Admin | Vào **Quản trị → Thực đơn**, chọn **Tất cả chi nhánh** để thêm món, sửa tên, ảnh, nhóm, mô tả, giá hoặc ngừng bán trên toàn hệ thống. Chọn một chi nhánh để sửa kho riêng. |
| Nhân viên | Vào **Ca làm việc → Thực đơn** để sửa số phần, báo hết hàng hoặc mở bán lại tại chi nhánh được phân công. |
| Khách | Xem thực đơn và đặt các món còn hàng tại chi nhánh đang chọn. |

Món mới có 12 phần tại mỗi chi nhánh. **Báo hết hàng** giữ nguyên số lượng. **Sửa kho** cho phép điều chỉnh số phần còn lại. Món chỉ bán được khi cả hệ thống và chi nhánh đều mở bán và kho còn ít nhất một phần. Khi hết hàng toàn hệ thống, nhân viên không thể mở bán riêng tại chi nhánh.

Có thể tải ảnh JPG, PNG hoặc WebP tối đa 8 MB. Giao diện cắt ảnh vuông ở giữa và gửi ảnh JPEG tối đa 640 × 640. Ảnh mới được lưu riêng trong PostgreSQL để các đơn cũ vẫn dùng được ảnh trước khi sửa. Nếu bỏ ảnh, giao diện dùng biểu tượng nhóm món.

Khách thấy trạng thái còn hàng theo chi nhánh đang chọn. Ở chế độ **Tất cả chi nhánh**, admin thấy số chi nhánh còn bán từng món. Khi món hoặc giá thay đổi trong lúc thanh toán, khách phải xem lại trước khi đặt. Máy chủ kiểm tra phiên bản món, trạng thái bán và tính tiền theo giá trong cơ sở dữ liệu. Đơn đã đặt giữ nguyên món và giá khi đặt.

### Xóa món

Chỉ admin có quyền xóa món. Vào **Quản trị → Thực đơn → Tất cả chi nhánh**, bấm **Xóa** bên cạnh món, kiểm tra tên và giá rồi chọn **Xác nhận xóa**. Thao tác áp dụng cho mọi chi nhánh và không thể hoàn tác. Nếu chỉ ngừng bán tạm thời, hãy chọn **Báo hết hàng**.

Khi có đơn đang thanh toán chứa món này, hãy đợi thanh toán kết thúc rồi thử lại. Đơn đã xác nhận vẫn xử lý được. Thông tin đơn, ảnh và giá lúc đặt vẫn có trong lịch sử. Thêm lại món cùng tên sẽ tạo mã mới với tồn kho riêng. Các món mẫu đã xóa không tự xuất hiện lại khi khởi động dịch vụ.

Redis thông báo cho các màn hình đang mở. Giỏ hàng tự loại bỏ món đã xóa khi được đọc lại, kể cả sau khi khách mất kết nối. Nếu đang thanh toán, khách cần kiểm tra lại giỏ trước khi đặt tiếp.

### Cập nhật tồn kho theo thời gian thực

Sau khi giao dịch PostgreSQL thành công, products phát tín hiệu Redis Pub/Sub trên `menu:catalog` khi thêm, sửa hoặc thay đổi trạng thái bán chung. Inventory phát tín hiệu trên `menu:branch:<id>` và `menu:summary` khi thay đổi số phần, báo hết hàng, mở bán, giữ món cho đơn mới hoặc hoàn tồn do thanh toán thất bại. Xác nhận thanh toán thành công không trừ kho lần thứ hai.

Trình duyệt nhận tín hiệu SSE qua `GET /api/inventory/events?branch_id=1` với mã chi nhánh đang xem. Admin dùng `GET /api/inventory/events` cho màn hình tổng hợp. Tín hiệu không chứa thông tin đơn hay người mua. Khi có thay đổi kho, trình duyệt chỉ tải lại tồn kho hoặc số liệu tổng hợp. Khi có thay đổi thực đơn, trình duyệt tải lại cả món và kho qua các API hiện có.

Tab đang xem tự cập nhật khi có tín hiệu và đối chiếu dữ liệu mỗi 30 giây. Khi mất kết nối SSE, giao diện tạm kiểm tra mỗi 3 giây. Khi quay lại tab hoặc kết nối lại, giao diện lấy dữ liệu mới nhất. Nếu số lượng hoặc trạng thái bán thay đổi trong lúc sửa kho, chọn **Dùng số liệu mới** trước khi điều chỉnh tiếp.

Để cập nhật từ bản trước, chạy trong orderly-infra và tải lại các tab một lần.

```bash
docker compose up -d --build --wait products inventory cart orders web
```

### Sửa và xóa chi nhánh

Vào **Quản trị → Chi nhánh** và chọn **Sửa** hoặc **Xóa** trên thẻ chi nhánh. Chỉ admin có quyền này. Khi sửa, mã chi nhánh, tồn kho và phân công nhân viên được giữ nguyên. Các đơn đã đặt vẫn hiển thị tên và địa chỉ lúc đặt.

Trước khi xóa, chuyển nhân viên trong mục **Tài khoản** và xử lý hết các đơn đang mở. Kiểm tra tên, địa chỉ rồi bấm **Xác nhận xóa**. Thao tác này không thể hoàn tác. Đơn cũ và doanh thu vẫn có trong chế độ **Tất cả chi nhánh**. Nếu xóa chi nhánh cuối cùng, cửa hàng tạm ngừng nhận đơn đến khi admin thêm chi nhánh mới.

Khi cập nhật bản đang chạy, triển khai cùng lúc các dịch vụ liên quan. Auth và orders dùng chung cơ sở dữ liệu PostgreSQL để khóa theo mã chi nhánh trong lúc kiểm tra đơn đang mở và xóa.

```bash
docker compose up -d --build --wait auth orders inventory web
```

### Theo dõi đơn theo thời gian thực

Mở **Đơn của tôi** ở phiên khách và **Quản lý đơn hàng** ở phiên nhân viên hoặc admin. Khi nhân viên chuyển trạng thái, cả danh sách lẫn chi tiết đơn đang mở sẽ tự cập nhật. Nếu đã chạy bản cũ, cập nhật ba dịch vụ rồi tải lại các tab một lần.

```bash
docker compose up -d --build --wait orders worker web
```

Sau khi PostgreSQL lưu đơn mới hoặc thay đổi trạng thái, orders và worker phát tín hiệu Redis Pub/Sub đến các kênh `orders:user:<uid>`, `orders:branch:<id>` và `orders:all`. API orders kiểm tra phiên và quyền trước khi chuyển tín hiệu qua Server-Sent Events (SSE). Trình duyệt gửi token trong header Authorization, nhận tín hiệu rồi đọc lại dữ liệu qua API danh sách theo quyền hiện tại.

| Luồng SSE | Phạm vi |
| --- | --- |
| `GET /api/orders/events` | Đơn của người đang đăng nhập, kể cả phiên khách |
| `GET /api/orders/manage/events` | Chi nhánh được phân công của nhân viên hoặc tất cả chi nhánh với admin |
| `GET /api/orders/manage/events?branch_id=1` | Chi nhánh đã chọn, có kiểm tra quyền |

Redis Pub/Sub không lưu lại tín hiệu đã lỡ. Giao diện đồng bộ ngay khi kết nối lại hoặc khi quay lại tab. Khi tab hiển thị, giao diện đối chiếu với API mỗi 30 giây và rút xuống 3 giây nếu mất luồng SSE. RabbitMQ tiếp tục chuyển các thông báo vào hộp thư như trước.

## 3. Các repo độc lập

| Repo | Chức năng |
| --- | --- |
| orderly-web | React, Vite và Nginx, giao diện khách, nhân viên và admin |
| orderly-auth | Tài khoản, phiên JWT 24 giờ, phân quyền, chi nhánh |
| orderly-products | Thực đơn và ảnh món |
| orderly-cart | Giỏ món theo người dùng trong Redis |
| orderly-inventory | Tồn theo chi nhánh, khóa hàng và hoàn tồn |
| orderly-orders | Đặt món, theo dõi và chuyển trạng thái, doanh thu, biên nhận |
| orderly-payments | Thanh toán giả lập |
| orderly-shipping | Phí giao, mã vận đơn |
| orderly-notifications | Nhận sự kiện và lưu thông báo |
| orderly-worker | Xử lý nền, retry, chuyển sự kiện từ outbox đến RabbitMQ |
| orderly-infra | Compose, SQL khởi tạo PostgreSQL, ví dụ biến môi trường và kiểm thử |

Mỗi thư mục có Git riêng trên nhánh main và chưa gắn remote. Không cần git init ở thư mục cha. Mỗi repo ứng dụng chỉ lấy file trong chính nó để build Docker image. Các repo có thể được đưa lên các remote riêng. Docker Compose dùng tên tag local cho lab. Ví dụ kiểm tra repo và thay riêng orders khi hệ thống đã chạy.

```bash
git -C ../orderly-orders status
docker compose build orders
docker compose up -d --no-deps orders
docker compose logs --tail=60 orders
```

PostgreSQL 17 sử dụng role và schema riêng. Orders và worker cùng sở hữu vòng đời đơn và cùng truy cập schema orders. Khi sửa cấu trúc bảng, flow.py hoặc hợp đồng sự kiện, kiểm tra tương thích hai repo. Product và orders chứa mã kết nối S3 riêng. Không có đường dẫn import ra ngoài repo, Git submodule hay thư viện nội bộ cần xuất bản trước khi build.

Cấu hình hiện tại cho Docker Compose nội bộ, chưa gồm CI/CD hay Kubernetes. Khi di chuyển cần điều chỉnh DNS Nginx, tên dịch vụ, thông tin kết nối và secret. Các cổng host chỉ bind loopback. Mật khẩu hạ tầng mẫu, cổng nội bộ và JWT lưu trên trình duyệt phù hợp với lab cá nhân. Không mở stack mẫu ra Internet.

## 4. Kiểm tra và vận hành

| Địa chỉ mặc định | Chức năng |
| --- | --- |
| http://localhost:8080 | Cửa hàng và màn hình quản trị sau khi đăng nhập |
| http://localhost:8080/api/auth/docs | Swagger của auth |
| http://localhost:8080/api/orders/docs | Swagger của orders |
| http://localhost:15672 | RabbitMQ Management, tài khoản orderly và mật khẩu local_rabbit |
| http://localhost:4566/_localstack/health | Trạng thái LocalStack |

Các API có đường dẫn /api/{service}/health. Không cần cấu hình khóa AWS cá nhân. LocalStack Community 4.14.0 chạy S3 ở region ap-southeast-1 với bucket orderly-media. Ảnh được nạp từ orderly-products. Tải biên nhận JSON trong chi tiết đơn đã thanh toán để tạo object receipts/{id}.json lần đầu. Nếu S3 mất dữ liệu khi khởi động lại, ứng dụng tái tạo ảnh và biên nhận khi đọc.

```bash
docker compose exec localstack awslocal s3 ls s3://orderly-media/ --recursive
docker compose logs -f auth orders worker notifications
docker compose down
```

Lệnh down bình thường giữ volume PostgreSQL, Redis và RabbitMQ. Các bài test sau dành cho môi trường lab riêng, có tạo dữ liệu, phát sinh đơn, giảm tồn và làm thay đổi báo cáo. Chạy khi không có người khác thao tác.

```bash
python3 tests/smoke.py
TEST_ADMIN_USERNAME=admin python3 tests/roles.py
TEST_ADMIN_USERNAME=admin python3 tests/realtime.py
TEST_ADMIN_USERNAME=admin python3 tests/branches.py
TEST_ADMIN_USERNAME=admin python3 tests/menu.py
TEST_ADMIN_USERNAME=admin python3 tests/stock_events.py
TEST_ADMIN_USERNAME=admin python3 tests/delete_product.py
```

Thay admin bằng tên quản trị viên đã đặt. Script thứ hai hỏi mật khẩu khi chạy, tự tạo và xóa tài khoản thử, giữ lại chi nhánh và đơn test. Nếu đổi cổng, đặt BASE_URL theo địa chỉ cửa hàng. Các bài kiểm tra bao gồm thiếu tồn, từ chối thanh toán, gửi trùng, phân quyền, giao tận nơi, tự đến lấy, báo cáo và thu hồi phiên.

Bài kiểm tra realtime mở đồng thời các luồng SSE qua Nginx, kiểm tra đơn mới, cập nhật từ worker, các bước giao hàng, đơn hủy, thu hồi quyền và cách ly giữa các khách, chi nhánh. Dùng dữ liệu lab riêng vì bài kiểm tra tạo đơn và tài khoản mẫu.

Bài kiểm tra chi nhánh xác minh phân quyền, tên trùng, điều kiện xóa, tồn kho và thông tin đơn cũ. Chạy tuần tự trên dữ liệu lab còn các chi nhánh mẫu.

Bài kiểm tra thực đơn xác minh quyền sửa món và kho, giá cũ khi thanh toán, ngừng bán toàn hệ thống hoặc riêng tại chi nhánh, hết kho và bổ sung hàng.

Bài kiểm tra stock_events mở đồng thời các luồng khách, nhân viên, admin và chi nhánh khác. Kiểm tra tín hiệu khi báo hết hàng, mở bán, thanh toán thất bại, bán phần cuối và thay đổi trạng thái chung.

Bài kiểm tra delete_product tạo món thử để kiểm tra quyền xóa, xác nhận khi phiên bản món thay đổi, đồng bộ giỏ hàng và biên nhận của đơn cũ.

## 5. Phạm vi xác minh

Đã chạy các bài kiểm tra smoke, roles và realtime trên Docker Compose với Redis 7, PostgreSQL 17, RabbitMQ, LocalStack và Nginx. Đã kiểm tra bằng các phiên Chrome riêng cho khách, nhân viên và admin, bao gồm cập nhật chi tiết đơn đang mở và kết nối lại sau khi ngắt luồng SSE.
