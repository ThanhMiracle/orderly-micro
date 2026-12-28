# orderly-inventory

Tồn kho, giữ món và hoàn tồn theo chi nhánh.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/inventory:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

HTTP cổng 8000. Kiểm tra bằng `GET /health`. Swagger tại `/api/inventory/docs`.
