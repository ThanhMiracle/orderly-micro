# orderly-orders

Đặt món, trạng thái đơn, biên nhận và doanh thu.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/orders:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

HTTP cổng 8000. Kiểm tra bằng `GET /health`. Swagger tại `/api/orders/docs`.
