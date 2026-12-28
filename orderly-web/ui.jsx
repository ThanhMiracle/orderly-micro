import React, { useEffect, useRef, useState } from "react";
import { watchEvents } from "./events";
import {
  X,
  Search,
  Download,
  Store,
  ArrowRight,
  Check,
  MapPin,
  Soup,
  Coffee,
  Croissant,
} from "lucide-react";
export const money = (v) => Number(v).toLocaleString("vi-VN") + " ₫";
export const date = (v) =>
  new Date(v).toLocaleString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    hour: "2-digit",
    minute: "2-digit",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
export const day = (offset = 0) =>
  new Date(Date.now() + 7 * 3600000 + offset * 86400000).toISOString().slice(0, 10);
export const normalize = (s) =>
  s
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replaceAll("đ", "d")
    .trim();
export const status = {
  pending: "Đang thanh toán",
  confirmed: "Đã xác nhận",
  preparing: "Đang chuẩn bị",
  ready: "Sẵn sàng",
  delivering: "Đang giao",
  completed: "Hoàn tất",
  cancelled: "Đã hủy",
};
export const method = { standard: "Giao tiêu chuẩn", express: "Giao nhanh", pickup: "Tự đến lấy" };
export const roles = {
  admin: "Quản trị viên",
  staff: "Nhân viên",
  customer: "Khách hàng",
  guest: "Khách",
};
export const key = "orderly-food-token";
export const save = (t) => {
  localStorage.setItem(key, t);
  location.reload();
};
export const leave = () => {
  localStorage.removeItem(key);
  location.reload();
};
export const code = (o) => "#" + o.id.slice(0, 8).toUpperCase();
export async function api(path, body, method, id) {
  const headers = { "Content-Type": "application/json" };
  const token = localStorage.getItem(key);
  if (token) headers.Authorization = "Bearer " + token;
  if (id) headers["Idempotency-Key"] = id;
  const res = await fetch("/api/" + path, {
    headers,
    method: method || (body ? "POST" : "GET"),
    body: JSON.stringify(body),
  });
  if (res.status === 401 && path !== "auth/login" && token === localStorage.getItem(key)) leave();
  const data = await res.json().catch(() => null);
  if (!res.ok)
    throw Error(
      typeof data?.detail === "string"
        ? data.detail
        : res.status === 422
          ? "Kiểm tra lại thông tin vừa nhập."
          : "Dịch vụ chưa sẵn sàng. Vui lòng thử lại.",
    );
  return data;
}
export function useAction() {
  const [busy, set] = useState(false),
    [error, err] = useState("");
  const running = useRef(false);
  async function run(fn) {
    if (running.current) return;
    running.current = true;
    set(true);
    err("");
    try {
      await fn();
    } catch (e) {
      err(e.message);
    } finally {
      running.current = false;
      set(false);
    }
  }
  return {
    busy,
    run,
    clear: () => err(""),
    alert: error && (
      <div className="error" role="alert">
        {error}
        <button type="button" onClick={() => err("")} aria-label="Đóng lỗi">
          <X />
        </button>
      </div>
    ),
  };
}
function useEvents(path, setConnected, reload, reloadStock) {
  useEffect(() => {
    if (!path) return;
    const refresh = (stockOnly = false) => {
      if (!stockOnly) reload.current();
      reloadStock?.current();
    };
    let stop;
    const subscribe = () => {
      stop = watchEvents(path, localStorage.getItem(key), refresh, setConnected);
    };
    // Leave HTTP connections available for other tabs on the same origin.
    const resume = () => {
      if (document.hidden) {
        stop?.();
        setConnected(false);
      } else {
        refresh();
        subscribe();
      }
    };
    if (!document.hidden) subscribe();
    document.addEventListener("visibilitychange", resume);
    return () => {
      stop?.();
      setConnected(false);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [path, setConnected, reload, reloadStock]);
}
export function useOrderList(path, branch) {
  const query = branch ? "?branch_id=" + branch : "";
  const [connected, setConnected] = useState(false);
  const [rows, refreshList, error, reload] = useList(path + query, connected ? 30000 : 3000);
  useEvents(path + "/events" + query, setConnected, reload);
  return [rows, refreshList, error];
}
export function useMenu(branch, management = false) {
  const [connected, setConnected] = useState(false);
  const interval = connected ? 30000 : 3000;
  const query = branch ? "?branch_id=" + branch : "";
  const products = useList("products", interval);
  const stockPath = management
    ? branch
      ? "inventory/manage" + query
      : "inventory/summary"
    : branch
      ? "inventory" + query
      : null;
  const stock = useList(stockPath, interval);
  const [, , , reloadProducts] = products;
  const [, , , reloadStock] = stock;
  useEvents(stockPath && "inventory/events" + query, setConnected, reloadProducts, reloadStock);
  return [products, stock];
}
export function useList(path, ms = 6000) {
  const reload = useRef();
  const [data, set] = useState(null),
    [error, err] = useState(""),
    [version, refresh] = useState(0);
  useEffect(() => {
    let live = true,
      queued = false,
      waiting = false;
    async function fetchList() {
      if (!path) return;
      if (waiting) {
        queued = true;
        return;
      }
      waiting = true;
      try {
        const d = await api(path);
        if (live) {
          set({ path, d });
          err("");
        }
      } catch (e) {
        if (live) {
          set(null);
          err(e.message);
        }
      } finally {
        waiting = false;
        if (live && queued) {
          queued = false;
          fetchList();
        }
      }
    }
    reload.current = fetchList;
    fetchList();
    return () => {
      live = false;
    };
  }, [path, version]);
  useEffect(() => {
    const timer = setInterval(() => {
      if (!document.hidden) reload.current();
    }, ms);
    return () => clearInterval(timer);
  }, [ms]);
  return [
    data?.path === path ? data.d : null,
    (optimistic) => {
      if (optimistic && !optimistic.nativeEvent) set({ path, d: optimistic });
      refresh((x) => x + 1);
    },
    path && error && <div className="error">{error}</div>,
    reload,
  ];
}
export function Modal({ title, close, children }) {
  const ref = useRef();
  useEffect(() => {
    const d = ref.current;
    d.showModal();
    document.body.style.overflow = "hidden";
    return () => {
      d.close();
      document.body.style.overflow = "";
    };
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">
        <div className="row modal-title">
          <h2>{title}</h2>
          <button onClick={close} aria-label="Đóng" className="icon">
            <X />
          </button>
        </div>
        {children}
      </div>
    </dialog>
  );
}
export function Photo({ item }) {
  if (item.photo_id) {
    return (
      <img
        className="photo uploaded"
        src={"/api/products/photos/" + item.photo_id}
        alt={item.name}
      />
    );
  }
  if (item.photo_id === "" || !item.id || item.id > 9) {
    const Icon = { "Đồ uống": Coffee, "Bánh ngọt": Croissant }[item.category] || Soup;
    return (
      <div role="img" aria-label={item.name} className="photo placeholder">
        <Icon />
      </div>
    );
  }
  const i = item.id - 1;
  return (
    <div
      role="img"
      aria-label={item.name}
      className="photo"
      style={{ backgroundPosition: (i % 3) * 50 + "% " + Math.floor(i / 3) * 50 + "%" }}
    />
  );
}
export function SearchBox({ value, onChange, placeholder }) {
  return (
    <label className="search">
      <Search />
      <input placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
      {value && (
        <button aria-label="Xóa tìm kiếm" onClick={() => onChange("")}>
          <X />
        </button>
      )}
    </label>
  );
}
export function Branches({ branches, value, onChange, all = false }) {
  return (
    <label className="selectBranch">
      <MapPin />
      <select aria-label="Chi nhánh" value={value} onChange={(e) => onChange(+e.target.value)}>
        {all && <option value="0">Tất cả chi nhánh</option>}
        {branches.map((b) => (
          <option key={b.id} value={b.id}>
            {b.name}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Empty({ icon: Icon = Store, children }) {
  return (
    <div className="empty">
      <Icon />
      {children}
    </div>
  );
}
export function State({ s }) {
  return <span className={"tag " + s}>{status[s]}</span>;
}
export function Detail({ o, advance, busy }) {
  const { run, alert } = useAction();
  async function download() {
    const receipt = await api("orders/" + o.id + "/receipt");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(receipt, null, 2)], { type: "application/json" }),
    );
    a.download = "orderly-" + o.id.slice(0, 8) + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  return (
    <div className="stack">
      <div className="row">
        <b>{o.branch}</b>
        <State s={o.status} />
      </div>
      <p>
        {date(o.created)} · {method[o.method]}
      </p>
      <div className="soft">
        <b>
          {o.recipient} · {o.phone}
        </b>
        <p>{o.method === "pickup" ? "Nhận tại " + o.branch_address : o.address}</p>
        {o.tracking && <p>Vận đơn {o.tracking}</p>}
        {o.note && (
          <p>
            <b>Ghi chú</b> {o.note}
          </p>
        )}
      </div>
      {o.lines.map((p) => (
        <div className="row product" key={p.id}>
          <Photo item={p} />
          <b>
            {p.qty} × {p.name}
          </b>
          <span>{money(p.qty * p.price)}</span>
        </div>
      ))}
      <div className="row">
        Phí giao hàng<span>{money(o.fee)}</span>
      </div>
      <div className="row split">
        <b>Tổng cộng</b>
        <strong>{money(o.total)}</strong>
      </div>
      {o.reason && <p className="error">{o.reason}</p>}
      {o.timeline.length > 0 && (
        <div className="stack timeline">
          {o.timeline.map((e) => (
            <div className="row" key={e.status}>
              <Check />
              <span>
                {status[e.status]}{" "}
                {e.actor && " · " + (e.actor === "system" ? "Hệ thống" : e.actor)}
              </span>
              <small>{date(e.at)}</small>
            </div>
          ))}
        </div>
      )}
      {alert}
      {advance
        ? o.next_status && (
            <button className="primary" disabled={busy} onClick={() => advance(o)}>
              {
                {
                  preparing: "Bắt đầu chuẩn bị",
                  ready: "Món đã sẵn sàng",
                  delivering: "Bắt đầu giao",
                  completed: "Hoàn tất đơn",
                }[o.next_status]
              }
              <ArrowRight />
            </button>
          )
        : !["pending", "cancelled"].includes(o.status) && (
            <button className="link" onClick={() => run(download)}>
              <Download />
              Tải biên nhận JSON
            </button>
          )}
    </div>
  );
}
