# Orderly Food

Repo gồm 10 service ứng dụng và thư mục hạ tầng `orderly-infra`.

- [Triển khai Kubernetes bằng Helm, Jenkins CI và Argo CD](orderly-infra/KUBERNETES.md)
- [Chạy Docker Compose và thiết lập tài khoản admin](orderly-infra/README.md)

## Chạy nhanh bằng Docker Compose

```bash
cd orderly-infra
cp .env.example .env
```

Đặt ADMIN_USERNAME và ADMIN_PASSWORD trong .env rồi chạy lệnh dưới đây.

```bash
docker compose up -d --build --wait
```

Mở http://localhost:8080 và bấm Đăng nhập. Dùng thông tin mẫu khi thử đặt món.
