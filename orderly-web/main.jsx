import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { Soup, UserRound, LogOut, Bell, ArrowRight, ShoppingBag } from "lucide-react";
import { api, useAction, useList, key, roles, leave, save, Modal, Empty, date } from "./ui";
import Storefront from "./Storefront";
import Operations from "./Operations";
import "@fontsource/be-vietnam-pro/400.css";
import "@fontsource/be-vietnam-pro/500.css";
import "@fontsource/be-vietnam-pro/600.css";
import "@fontsource/be-vietnam-pro/700.css";
import "./style.css";

function Login({ close, me }) {
  const [signup, set] = useState(false);
  const { busy, alert, run, clear } = useAction();
  function submit(e) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => save((await api(signup ? "auth/register" : "auth/login", data)).token));
  }
  return (
    <Modal
      title={me.role !== "guest" ? "Tài khoản" : signup ? "Đăng ký" : "Đăng nhập"}
      close={close}
    >
      {me.role === "guest" ? (
        <form onSubmit={submit} className="stack">
          {alert}
          <label>
            Tên đăng nhập
            <input
              autoComplete="username"
              name="name"
              placeholder="Tên tài khoản"
              pattern="[A-Za-z0-9_.\-]{3,32}"
              required
              title="3–32 ký tự, không dấu"
            />
          </label>
          <label>
            Mật khẩu
            <input
              autoComplete={signup ? "new-password" : "current-password"}
              name="password"
              type="password"
              placeholder="Ít nhất 8 ký tự"
              minLength={8}
              maxLength={128}
              required
            />
          </label>
          <button className="primary" disabled={busy}>
            {signup ? "Tạo tài khoản" : "Đăng nhập"}
            <ArrowRight />
          </button>
          <button
            className="link"
            type="button"
            onClick={() => {
              set(!signup);
              clear();
            }}
          >
            {signup ? "Đã có tài khoản? Đăng nhập" : "Chưa có tài khoản? Đăng ký"}
          </button>
          <small>Giỏ và đơn của khách sẽ không chuyển sang tài khoản khi đăng nhập.</small>
        </form>
      ) : (
        <div className="stack">
          <p>
            {me.name} · {roles[me.role]}
          </p>
          <button className="secondary" onClick={leave}>
            <LogOut />
            Đăng xuất
          </button>
        </div>
      )}
    </Modal>
  );
}
function App() {
  const [me, setMe] = useState(null),
    [view, go] = useState("menu"),
    [modal, open] = useState(""),
    [error, setError] = useState("");
  const [branches, refresh, branchError] = useList("auth/branches", 10000);
  const [seen, read] = useState(localStorage.getItem("food-seen"));
  useEffect(() => {
    let live = true,
      first = true;
    const check = async () => {
      try {
        if (!localStorage.getItem(key))
          localStorage.setItem(key, (await api("auth/guest", {})).token);
        const next = await api("auth/me");
        if (!live) return;
        if (first) {
          go(["admin", "staff"].includes(next.role) ? "ops" : "menu");
          first = false;
        }
        setMe(next);
        setError("");
      } catch (e) {
        if (live) setError(e.message);
      }
    };
    check();
    const t = setInterval(check, 5000);
    const reload = (e) => {
      if (e.key === key) location.reload();
    };
    window.addEventListener("storage", reload);
    return () => {
      live = false;
      clearInterval(t);
      window.removeEventListener("storage", reload);
    };
  }, []);
  if (!me || !branches || error)
    return (
      <Empty>
        {error || branchError || "Đang mở cửa hàng…"}
        <button className="link" onClick={() => location.reload()}>
          Tải lại
        </button>
      </Empty>
    );
  return (
    <Session
      {...{ me, view, go, modal, open, seen, read, branches, refresh, branchError }}
      key={[me.uid, me.role, me.branch_id].join("/")}
    />
  );
}
function Session({ me, view, go, modal, open, seen, read, branches, refresh, branchError }) {
  const operator = ["admin", "staff"].includes(me.role),
    ops = operator && view === "ops";
  const [notes, , noteError] = useList("notifications");
  const [cart, update, cartError] = useList("cart", 5000);
  const count = Object.values(cart?.items || {}).reduce((a, b) => a + b, 0);
  const latest = notes?.[0] ? notes[0].oid + notes[0].status : "";
  const close = () => open("");
  function navigate(v) {
    go(v);
    close();
    window.scrollTo(0, 0);
  }
  return (
    <>
      <header>
        <div className="wrap bar">
          <button className="logo" onClick={() => navigate("menu")}>
            <span>
              <Soup />
            </span>
            orderly<span className="dot">.</span>
          </button>
          <nav>
            <button
              className={!ops && view !== "mine" ? "active" : ""}
              onClick={() => navigate("menu")}
            >
              Thực đơn
            </button>
            <button className={view === "mine" ? "active" : ""} onClick={() => navigate("mine")}>
              Đơn của tôi
            </button>
            {operator && (
              <button className={ops ? "active" : ""} onClick={() => navigate("ops")}>
                {me.role === "admin" ? "Quản trị" : "Ca làm việc"}
              </button>
            )}
          </nav>
          <div className="actions">
            <button
              className="icon"
              aria-label="Thông báo"
              onClick={() => {
                open("notes");
                read(latest);
                localStorage.setItem("food-seen", latest);
              }}
            >
              <Bell />
              {latest && latest !== seen && <i />}
            </button>
            <button
              className="account"
              aria-label={me.role === "guest" ? "Đăng nhập" : "Tài khoản cá nhân"}
              onClick={() => open("login")}
            >
              <UserRound />
              <span>{me.role === "guest" ? "Đăng nhập" : me.name}</span>
            </button>
            {!ops && branches.length > 0 && (
              <button className="bag" aria-label="Giỏ hàng" onClick={() => open("cart")}>
                <ShoppingBag />
                {count}
              </button>
            )}
          </div>
        </div>
      </header>
      <main className="wrap">
        {branchError}
        {cartError}
        {ops ? (
          <Operations {...{ me, branches, refresh }} />
        ) : (
          <Storefront {...{ branches, view, modal, open, close, cart, update, navigate }} />
        )}
      </main>
      {modal === "login" && <Login {...{ close, me }} />}
      {modal === "notes" && (
        <Modal title="Thông báo" close={close}>
          {noteError}
          {notes?.length ? (
            notes.map((n) => (
              <button key={n.oid + n.status} className="note" onClick={() => navigate("mine")}>
                <b>#{n.oid.slice(0, 8).toUpperCase()}</b>
                {n.message}
                <small>{date(n.created)}</small>
              </button>
            ))
          ) : (
            <Empty icon={Bell}>Chưa có thông báo</Empty>
          )}
        </Modal>
      )}
      <footer className="wrap row">
        <b>Orderly Food</b>
        <small>Bản thử nghiệm · Không thu tiền thật</small>
      </footer>
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
