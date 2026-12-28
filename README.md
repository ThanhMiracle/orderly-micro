# Orderly Food

Mở [hướng dẫn chạy và thiết lập tài khoản admin](orderly-infra/README.md). Các thư mục con là 11 repo Git riêng trên nhánh main. Giữ nguyên tên và vị trí các thư mục cùng cấp.

```bash
cd orderly-infra
cp .env.example .env
```

Đặt ADMIN_USERNAME và ADMIN_PASSWORD trong .env rồi chạy lệnh dưới đây.

```bash
docker compose up -d --build --wait
```

Mở http://localhost:8080 và bấm Đăng nhập. Dùng thông tin mẫu khi thử đặt món.
