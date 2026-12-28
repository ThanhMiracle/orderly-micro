# orderly-products

Thực đơn và ảnh món trên S3.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/products:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

HTTP cổng 8000. Kiểm tra bằng `GET /health`. Swagger tại `/api/products/docs`.
