"""One-time local provisioning. Run with docker compose exec auth python admin.py."""

from getpass import getpass

from auth import Login, create, db


def provision():
    with db() as c:
        if c.execute("SELECT 1 FROM accounts WHERE role='admin'").fetchone():
            raise SystemExit(
                "Đã có quản trị viên. Hãy đăng nhập hoặc nhờ quản trị viên hiện tại cấp quyền."
            )
    password = getpass("Mật khẩu mới cho admin (từ 8 đến 128 ký tự): ")
    if (
        len(password) < 8
        or len(password) > 128
        or password != getpass("Nhập lại mật khẩu: ")
    ):
        raise SystemExit("Mật khẩu chưa hợp lệ hoặc không khớp.")
    with db() as c:
        c.execute("SELECT pg_advisory_xact_lock(87981)")
        if c.execute("SELECT 1 FROM accounts WHERE role='admin'").fetchone():
            raise SystemExit("Đã có quản trị viên.")
        create(c, Login(name="admin", password=password), role="admin")
    print("Đã tạo tài khoản admin. Đăng nhập tại cửa hàng.")


if __name__ == "__main__":
    provision()
