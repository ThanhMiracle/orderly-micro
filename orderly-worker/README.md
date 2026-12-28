# orderly-worker

Xử lý đơn nền, điều phối các API và gửi sự kiện từ outbox.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/worker:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

Tiến trình nền không mở cổng. Cần schema và bảng do orderly-orders khởi tạo, cùng RabbitMQ và các API nội bộ. Khi thay đổi cấu trúc đơn, hãy kiểm tra tương thích của flow.py giữa hai repo.
