# orderly-shipping

Tính phí giao hàng và cấp mã vận đơn.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/shipping:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

HTTP cổng 8000. Kiểm tra bằng `GET /health`. Swagger tại `/api/shipping/docs`.
