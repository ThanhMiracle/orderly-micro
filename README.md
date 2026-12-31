# Orderly Food

Repo gồm 10 service ứng dụng và thư mục hạ tầng `orderly-infra`.

- [Setup Jenkins, Harbor và Argo CD trên lab Proxmox](orderly-infra/JENKINS-ARGOCD.md)
- [Triển khai Kubernetes bằng Helm, Jenkins CI và Argo CD](orderly-infra/KUBERNETES.md)
- [Chạy Docker Compose và thiết lập tài khoản admin](orderly-infra/README.md)

## CI/CD trên Proxmox

Đưa tính năng từ `feature/*` vào `develop`, tách `release/*` để kiểm tra trước khi merge vào `master`. Bản sửa khẩn cấp dùng `hotfix/*` từ `master` rồi đồng bộ về `develop`.

Jenkins chạy CI riêng và chỉ chuẩn bị bản phát hành từ `master`. Trong job `orderly-delivery/release`, admin xem diff rồi phê duyệt trước khi Jenkins cập nhật `gitops`. Argo CD theo dõi `refs/heads/gitops`. Rollback cũng cần duyệt.

Trước lần triển khai đầu tiên, [thiết lập quyền ghi GitOps và tài khoản phê duyệt](orderly-infra/JENKINS-ARGOCD.md#5-tạo-credentials-và-seed-job).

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
