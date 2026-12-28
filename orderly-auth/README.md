# orderly-auth

Đăng ký, phiên JWT, người dùng, phân quyền và chi nhánh.

Build image độc lập ngay trong repo bằng lệnh sau.

```bash
docker build -t orderly/auth:local .
```

Dùng orderly-infra để chạy cùng các dịch vụ phụ thuộc. Repo này tự chứa đầy đủ mã nguồn để build.

HTTP cổng 8000. Kiểm tra bằng `GET /health`. Swagger tại `/api/auth/docs`.

Cấu hình ADMIN_USERNAME và ADMIN_PASSWORD qua môi trường của auth, hoặc đặt trong .env của orderly-infra. Mật khẩu phải dài từ 8 đến 128 ký tự. Khi chưa có admin, auth tạo quản trị viên đầu tiên nếu nhận mật khẩu khác rỗng. Các lần khởi động sau không đổi mật khẩu đã lưu, không cấp quyền mới cho tài khoản đã tồn tại.

Nếu không dùng biến môi trường, chạy `docker compose exec auth python admin.py` từ orderly-infra để tạo tài khoản admin đầu tiên theo cách tương tác.
