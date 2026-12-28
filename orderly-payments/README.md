# orderly-payments

Thanh toán giả lập có chống trùng.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/payments:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

HTTP cổng 8000. Kiểm tra bằng `GET /health`. Swagger tại `/api/payments/docs`.
