# orderly-web

Giao diện React và cổng Nginx cho khách, nhân viên, quản trị viên.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/web:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

Chạy `npm ci && npm run build` để kiểm tra frontend. Nginx lắng nghe cổng 80, chuyển các URL /api/ tới API tương ứng trên cổng 8000 trong mạng Compose.
