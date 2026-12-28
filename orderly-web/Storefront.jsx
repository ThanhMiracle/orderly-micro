import React, { useState, useEffect, useRef } from "react";
import {
  Plus,
  Minus,
  Trash2,
  ShoppingBag,
  ArrowRight,
  ReceiptText,
  Search,
  Store,
  ChevronRight,
  Check,
  MapPin,
  Soup,
  Coffee,
  Croissant,
  LayoutGrid,
  ArrowUpDown,
  Clock3,
} from "lucide-react";
import {
  api,
  useList,
  useMenu,
  useOrderList,
  useAction,
  code,
  method,
  money,
  date,
  normalize,
  Modal,
  Photo,
  Detail,
  Branches,
  SearchBox,
  Empty,
  State,
} from "./ui";

export default function Storefront({ branches, view, modal, open, close, cart, update, navigate }) {
  const [branch, pick] = useState(+localStorage.getItem("food-branch") || 1);
  const chosen = branches.find((b) => b.id === branch) || branches[0];
  const [[products, reloadMenu, pError], [qty, recheck, iError]] = useMenu(chosen?.id);
  const [reviewed, review] = useState("");
  const [prices, , rError] = useList("shipping/rates", 60000);
  const [history, reload, hError] = useOrderList("orders");
  const [category, select] = useState("Tất cả"),
    [search, query] = useState(""),
    [sort, sortBy] = useState("default");
  const [mode, ship] = useState("standard"),
    [selected, show] = useState(null),
    [notice, setNotice] = useState("");
  const { busy, run, alert, clear } = useAction();
  const retry = useRef({}),
    timer = useRef();
  const pending = history?.some((o) => o.status === "pending");
  const [sent, remember] = useState(null);
  const previousLines = useRef([]);
  const [removed, setRemoved] = useState("");
  const missing =
    cart &&
    products &&
    Object.keys(cart.items).some((pid) => !products.some((p) => String(p.id) === pid));
  useEffect(() => {
    if (!cart || !products) return;
    const gone = previousLines.current.filter((line) => !products.some((p) => p.id === line.id));
    if (gone.length) setRemoved(gone.map((p) => p.name).join(", "));
    previousLines.current = products.filter((p) => cart.items[p.id]);
  }, [products, cart]);
  useEffect(() => {
    if (missing) {
      setNotice("");
      update();
    }
  }, [missing, cart?.version]);
  useEffect(() => {
    if (chosen?.id === branch) return;
    // Never transfer an open checkout to another branch without review.
    if (modal === "checkout" || modal === "cart") close();
    if (chosen) choose(chosen.id);
  }, [chosen?.id, branch, modal]);
  useEffect(() => {
    if (sent && history?.some((o) => o.id === sent && o.status !== "pending")) {
      update();
      recheck();
      remember(null);
    }
  }, [sent, history]);
  const errors = (
    <>
      {pError}
      {rError}
      {iError}
      {hError}
      {alert}
    </>
  );
  const removalNotice = removed && (
    <div className="error" role="alert">
      {removed} đã ngừng bán và được bỏ khỏi giỏ món.
      <button type="button" onClick={() => setRemoved("")} aria-label="Đóng thông báo">
        <Check />
      </button>
    </div>
  );
  if (!chosen && view !== "mine")
    return <Empty>Hiện chưa có chi nhánh nhận đơn. Vui lòng quay lại sau.</Empty>;
  if (!products || (chosen && !qty) || !prices || !cart || !history)
    return (
      <>
        {errors}
        <Empty>Đang tải thực đơn…</Empty>
      </>
    );
  const lines = products
    .filter((p) => cart.items[p.id])
    .map((p) => ({ ...p, qty: cart.items[p.id] }));
  const subtotal = lines.reduce((s, p) => s + p.qty * p.price, 0);
  const remaining = (p) => (p.available ? qty?.[p.id] || 0 : 0);
  const invalid = missing || !chosen || lines.some((p) => p.qty > remaining(p));
  const versions = Object.fromEntries(lines.map((p) => [p.id, p.revision]));
  const snapshot = JSON.stringify([cart.version, versions]);
  const count = lines.reduce((s, p) => s + p.qty, 0);
  const fee = prices[mode];
  const menu = products.filter(
    (p) =>
      (category === "Tất cả" || category === p.category) &&
      normalize(p.name + " " + p.description).includes(normalize(search)),
  );
  if (sort !== "default") menu.sort((a, b) => (a.price - b.price) * (sort === "asc" ? 1 : -1));
  function change(p, n) {
    run(async () => {
      const saved = await api("cart/" + p.id, { qty: n, branch_id: chosen.id }, "PUT");
      setRemoved("");
      update(saved);
      if (!modal && n > 0) {
        setNotice(p.name);
        clearTimeout(timer.current);
        timer.current = setTimeout(() => setNotice(""), 1800);
      }
    });
  }
  function choose(id) {
    pick(id);
    localStorage.setItem("food-branch", id);
  }
  function submit(e) {
    e.preventDefault();
    if (reviewed !== snapshot || invalid) return;
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => {
      const body = {
        ...fields,
        decline: fields.decline === "yes",
        branch_id: chosen.id,
        method: mode,
        version: cart.version,
        menu_versions: versions,
      };
      const fingerprint = JSON.stringify(body);
      if (fingerprint !== retry.current.fingerprint)
        retry.current = {
          fingerprint,
          id: Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) =>
            n.toString(16).padStart(2, "0"),
          ).join(""),
        };
      let o;
      try {
        o = await api("orders", body, "POST", retry.current.id);
      } catch (error) {
        reloadMenu();
        recheck();
        throw error;
      }
      retry.current = {};
      setRemoved("");
      remember(o.id);
      reload();
      update();
      setNotice("");
      navigate("mine");
    });
  }
  const basket = chosen && (
    <div className="stack basket">
      <div className="basketHead">
        <ShoppingBag />
        <h2>Giỏ món</h2>
        <span>{count}</span>
      </div>
      {removalNotice}
      <div className="location">
        <MapPin />
        <div>
          <b>{chosen.name}</b>
          <small>{chosen.address}</small>
        </div>
      </div>
      {pending || sent ? (
        <Empty icon={Clock3}>
          Đang xử lý đơn
          <button onClick={() => navigate("mine")} className="link">
            Theo dõi đơn
          </button>
        </Empty>
      ) : !count ? (
        <Empty icon={ShoppingBag}>
          <b>Giỏ của bạn đang trống</b>
          <small>Nhấn dấu + để thêm món.</small>
          {(modal || view === "mine") && (
            <button className="link" onClick={() => navigate("menu")}>
              Xem thực đơn
            </button>
          )}
        </Empty>
      ) : (
        <>
          {lines.map((p) => (
            <div className="row product" key={p.id}>
              <Photo item={p} />
              <div className="grow">
                <b>{p.name}</b>
                <small>
                  {money(p.price)}
                  {!remaining(p)
                    ? " · Hết hàng"
                    : p.qty > remaining(p) && " · Chỉ còn " + remaining(p)}
                </small>
              </div>
              <div className="counter">
                <button
                  aria-label={"Giảm " + p.name}
                  disabled={busy}
                  onClick={() => change(p, p.qty - 1)}
                >
                  {p.qty === 1 ? <Trash2 /> : <Minus />}
                </button>
                {p.qty}
                <button
                  aria-label={"Tăng " + p.name}
                  disabled={busy || p.qty >= Math.min(remaining(p), 20)}
                  onClick={() => change(p, p.qty + 1)}
                >
                  <Plus />
                </button>
              </div>
            </div>
          ))}
          <div className="row split">
            <b>Tạm tính</b>
            <strong>{money(subtotal)}</strong>
          </div>
          {invalid && (
            <p className="error">Bỏ món hết hàng hoặc giảm số lượng trước khi thanh toán.</p>
          )}
          <button
            className="primary"
            disabled={busy || invalid}
            onClick={() => {
              clear();
              review(snapshot);
              open("checkout");
            }}
          >
            Thanh toán
            <ArrowRight />
          </button>
        </>
      )}
    </div>
  );
  const selectedOrder = history.find((o) => o.id === selected);
  return (
    <>
      {!modal && errors}
      {view === "mine" ? (
        <section className="history">
          <div className="title">
            <h1>Đơn của tôi</h1>
            <button className="secondary" onClick={() => navigate("menu")}>
              Đặt thêm món
              <Plus />
            </button>
          </div>
          {history.length === 0 ? (
            <Empty icon={ReceiptText}>Bạn chưa đặt món nào.</Empty>
          ) : (
            history.map((o) => (
              <button className="panel orderRow" key={o.id} onClick={() => show(o.id)}>
                <Photo item={o.lines[0]} />
                <div className="grow">
                  <b>
                    {code(o)} · {o.branch}
                  </b>
                  <p>{o.lines.map((l) => l.qty + " × " + l.name).join(", ")}</p>
                  <small>
                    {date(o.created)} · {method[o.method]}
                  </small>
                </div>
                <State s={o.status} />
                <b>{money(o.total)}</b>
                <ChevronRight />
              </button>
            ))
          )}
          {selectedOrder && (
            <Modal title={"Đơn " + code(selectedOrder)} close={() => show(null)}>
              <Detail o={selectedOrder} />
            </Modal>
          )}
        </section>
      ) : (
        <>
          <div className="title">
            <div>
              <h1>
                Thực đơn hôm nay<span>.</span>
              </h1>
              <p>Chọn chi nhánh để đặt giao hàng hoặc đến lấy món.</p>
            </div>
            <Branches branches={branches} value={chosen.id} onChange={choose} />
          </div>
          <div className="shop">
            <div>
              <div className="toolbar">
                <div className="chips">
                  {[
                    ["Tất cả", LayoutGrid],
                    ["Món chính", Soup],
                    ["Đồ uống", Coffee],
                    ["Bánh ngọt", Croissant],
                  ].map(([v, I]) => (
                    <button
                      key={v}
                      className={v === category ? "selected" : ""}
                      onClick={() => select(v)}
                    >
                      <I />
                      {v}
                    </button>
                  ))}
                </div>
                <SearchBox value={search} onChange={query} placeholder="Tìm món…" />
              </div>
              <div className="row sort">
                <small>{menu.length} món</small>
                <label>
                  <ArrowUpDown />
                  <select
                    value={sort}
                    onChange={(e) => sortBy(e.target.value)}
                    aria-label="Sắp xếp"
                  >
                    <option value="default">Đề xuất</option>
                    <option value="asc">Giá tăng dần</option>
                    <option value="desc">Giá giảm dần</option>
                  </select>
                </label>
              </div>
              <div className="grid">
                {menu.map((p) => {
                  const n = cart.items[p.id] || 0;
                  return (
                    <article className="dish" key={p.id}>
                      <div className="image">
                        <Photo item={p} />
                        {!remaining(p) ? (
                          <span className="red">Hết hàng</span>
                        ) : remaining(p) <= 3 ? (
                          <span>Còn {remaining(p)} phần</span>
                        ) : (
                          <span className="inStock">Còn hàng</span>
                        )}
                      </div>
                      <div className="copy">
                        <h3>{p.name}</h3>
                        <small>{p.description}</small>
                        <div className="row">
                          <strong>{money(p.price)}</strong>
                          <button
                            className="add"
                            aria-label={"Thêm " + p.name}
                            disabled={busy || pending || !!sent || n >= Math.min(remaining(p), 20)}
                            onClick={() => change(p, n + 1)}
                          >
                            {n || ""}
                            <Plus />
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
              {!products.length ? (
                <Empty icon={Soup}>Hiện chưa có món trong thực đơn.</Empty>
              ) : (
                !menu.length && (
                  <Empty icon={Search}>
                    Không tìm thấy món phù hợp
                    <button
                      className="link"
                      onClick={() => {
                        query("");
                        select("Tất cả");
                      }}
                    >
                      Xóa bộ lọc
                    </button>
                  </Empty>
                )
              )}
            </div>
            <aside className="panel">{basket}</aside>
          </div>
          {notice && !modal && (
            <button className="toast" onClick={() => open("cart")}>
              <Check />
              Đã thêm {notice}
              <ArrowRight />
            </button>
          )}
        </>
      )}
      {modal === "cart" && (
        <Modal title="Món đã chọn" close={close}>
          {errors}
          {basket}
        </Modal>
      )}
      {chosen && chosen.id === branch && modal === "checkout" && (
        <Modal title="Xác nhận đặt món" close={close}>
          <form onSubmit={submit} className="stack">
            <div className="location">
              <Store />
              <div>
                <b>{chosen.name}</b>
                <small>{chosen.address}</small>
              </div>
            </div>
            <label>
              Hình thức nhận món
              <select value={mode} onChange={(e) => ship(e.target.value)}>
                {Object.entries(method).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v} · {money(prices[k])}
                  </option>
                ))}
              </select>
            </label>
            <div className="pair">
              <label>
                Người nhận
                <input
                  required
                  name="recipient"
                  minLength={2}
                  maxLength={72}
                  placeholder="Họ tên"
                />
              </label>
              <label>
                Số điện thoại
                <input
                  type="tel"
                  required
                  name="phone"
                  pattern="0[0-9]{9}"
                  title="10 chữ số bắt đầu bằng 0"
                  placeholder="0900000000"
                />
              </label>
            </div>
            {mode !== "pickup" && (
              <label>
                Địa chỉ giao hàng
                <input
                  name="address"
                  required
                  minLength={5}
                  maxLength={180}
                  placeholder="Số nhà, tên đường…"
                />
              </label>
            )}
            <label>
              Ghi chú cho bếp
              <input name="note" maxLength={200} placeholder="Ví dụ, ít đá, không hành" />
            </label>
            <label>
              Thanh toán giả lập
              <select name="decline">
                <option value="no">Thành công</option>
                <option value="yes">Bị từ chối</option>
              </select>
            </label>
            <small>Chỉ dùng dữ liệu mẫu. Không phát sinh giao dịch thật.</small>
            {lines.map((p) => (
              <div className="row" key={p.id}>
                <span>
                  {p.qty} × {p.name}
                </span>
                <b>{money(p.price * p.qty)}</b>
              </div>
            ))}
            <div className="row">
              Phí giao hàng<span>{money(fee)}</span>
            </div>
            {errors}
            {removalNotice}
            {invalid || !count ? (
              <>
                <p className="error">Giỏ món đã thay đổi hoặc chi nhánh không còn đủ món.</p>
                <button type="button" className="secondary" onClick={() => open("cart")}>
                  Xem lại giỏ món
                </button>
              </>
            ) : reviewed !== snapshot ? (
              <>
                <p role="alert">Món hoặc giá vừa thay đổi. Vui lòng kiểm tra lại trước khi đặt.</p>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => {
                    clear();
                    review(snapshot);
                  }}
                >
                  Xác nhận thay đổi · {money(subtotal + fee)}
                </button>
              </>
            ) : (
              <button className="primary" disabled={busy || pending}>
                Đặt món · {money(subtotal + fee)}
                <ArrowRight />
              </button>
            )}
          </form>
        </Modal>
      )}
    </>
  );
}
