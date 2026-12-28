import React, { useState } from "react";
import {
  ClipboardList,
  ChartColumn,
  UsersRound,
  Store,
  Utensils,
  Plus,
  ChevronRight,
  Trash2,
  Pencil,
  MapPin,
  ArrowRight,
  RefreshCw,
  ShieldCheck,
  Search,
} from "lucide-react";
import {
  api,
  useList,
  useOrderList,
  useAction,
  money,
  date,
  day,
  code,
  method,
  status,
  roles,
  normalize,
  Detail,
  State,
  Branches,
  SearchBox,
  Modal,
  Empty,
} from "./ui";
import MenuManager from "./MenuManager";

const tabs = [
  ["orders", "Đơn hàng", ClipboardList],
  ["menu", "Thực đơn", Utensils],
  ["report", "Doanh thu", ChartColumn],
  ["users", "Tài khoản", UsersRound],
  ["stores", "Chi nhánh", Store],
];
export default function Operations({ me, branches, refresh }) {
  const [page, show] = useState("orders");
  const admin = me.role === "admin";
  return (
    <section className="ops">
      <div className="row welcome">
        <span>
          <ShieldCheck />
          {roles[me.role]} · {me.name}
        </span>
        {!admin && (
          <span>
            <MapPin />
            {branches.find((b) => b.id === me.branch_id)?.name}
          </span>
        )}
      </div>
      <div className="tabs">
        {tabs
          .filter(([id]) => admin || id === "orders" || id === "menu")
          .map(([id, title, Icon]) => (
            <button key={id} className={page === id ? "current" : ""} onClick={() => show(id)}>
              <Icon />
              {title}
            </button>
          ))}
      </div>
      {page === "orders" && <Queue {...{ me, admin, branches }} />}
      {page === "menu" && <MenuManager {...{ me, admin, branches }} />}
      {admin && page === "report" && <Report branches={branches} />}
      {admin && page === "users" && <Accounts {...{ branches, me }} />}
      {admin && page === "stores" && <Locations {...{ branches, refresh }} />}
    </section>
  );
}

function Queue({ me, admin, branches }) {
  const [filter, pick] = useState(me.branch_id || 0),
    [q, search] = useState(""),
    [state, set] = useState("all"),
    [selected, show] = useState(null);
  const branch = branches.some((b) => b.id === filter) ? filter : 0;
  const [rows, refresh, error] = useOrderList("orders/manage", branch);
  const { busy, alert, run, clear } = useAction();
  const matches = (rows || []).filter((o) =>
    normalize([code(o), o.recipient, o.phone, ...o.lines.map((i) => i.name)].join(" ")).includes(
      normalize(q),
    ),
  );
  const visible = matches.filter(
    (o) =>
      state === "all" ||
      (state === "active" ? !["completed", "cancelled"].includes(o.status) : o.status === state),
  );
  const current = rows?.find((o) => o.id === selected);
  const advance = (o) =>
    run(async () => {
      await api("orders/manage/" + o.id, { status: o.next_status }, "PATCH");
      refresh();
      show(null);
    });
  return (
    <>
      <div className="title">
        <div>
          <h1>Quản lý đơn hàng</h1>
          <p>Cập nhật tự động · {rows?.filter((o) => o.next_status).length || 0} đơn cần xử lý</p>
        </div>
        {admin && <Branches {...{ branches }} value={branch} onChange={pick} all />}
      </div>
      <div className="toolbar opsbar">
        <SearchBox value={q} onChange={search} placeholder="Mã đơn, tên, số điện thoại, món…" />
        <select value={state} onChange={(e) => set(e.target.value)} aria-label="Trạng thái">
          <option value="all">Tất cả trạng thái</option>
          <option value="active">Đang xử lý</option>
          {Object.entries(status).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <button className="secondary" onClick={refresh} aria-label="Làm mới">
          <RefreshCw />
          Làm mới
        </button>
      </div>
      {error}
      <div className="panel records">
        <div className="record headings">
          <span>Đơn hàng</span>
          <span>Người nhận</span>
          <span>Chi nhánh</span>
          <span>Trạng thái</span>
          <span>Tổng tiền</span>
          <span />
        </div>
        {visible.map((o) => (
          <button
            className="record"
            key={o.id}
            onClick={() => {
              clear();
              show(o.id);
            }}
          >
            <div>
              <b>{code(o)}</b>
              <small>{date(o.created)}</small>
            </div>
            <div>
              <b>{o.recipient}</b>
              <small>{o.phone}</small>
            </div>
            <div>
              {o.branch}
              <small>{method[o.method]}</small>
            </div>
            <State s={o.status} />
            <b>{money(o.total)}</b>
            <ChevronRight />
          </button>
        ))}
        {!visible.length && (
          <Empty icon={ClipboardList}>{rows ? "Chưa có đơn phù hợp" : "Đang tải đơn…"}</Empty>
        )}
      </div>
      {current && (
        <Modal title={"Đơn " + code(current)} close={() => show(null)}>
          {alert}
          <Detail o={current} advance={advance} busy={busy} />
        </Modal>
      )}
    </>
  );
}

function Report({ branches }) {
  const [start, from] = useState(day(-6)),
    [end, to] = useState(day()),
    [filter, pick] = useState(0);
  const branch = branches.some((b) => b.id === filter) ? filter : 0;
  const valid = start && end && start <= end;
  const [report, refresh, error] = useList(
    "orders/revenue?start=" +
      (start || day()) +
      "&end=" +
      (end || day()) +
      (branch ? "&branch_id=" + branch : ""),
    8000,
  );
  const t = report?.totals;
  const peak = Math.max(1, ...(report?.rows || []).map((r) => r.food));
  return (
    <>
      <div className="title">
        <div>
          <h1>Doanh thu</h1>
          <p>Tính theo thời điểm hoàn tất đơn · Giờ Việt Nam</p>
        </div>
        <Branches branches={branches} value={branch} onChange={pick} all />
      </div>
      <div className="toolbar datebar">
        <label>
          Từ ngày
          <input type="date" value={start} onChange={(e) => from(e.target.value)} />
        </label>
        <label>
          Đến ngày
          <input type="date" value={end} onChange={(e) => to(e.target.value)} />
        </label>
        <button
          className="secondary"
          onClick={() => {
            from(day());
            to(day());
            refresh();
          }}
        >
          Hôm nay
        </button>
        <button
          className="secondary"
          onClick={() => {
            from(day(-6));
            to(day());
            refresh();
          }}
        >
          7 ngày qua
        </button>
      </div>
      {!valid ? (
        <div className="error">Chọn khoảng ngày hợp lệ.</div>
      ) : (
        error ||
        (!report ? (
          <Empty>Đang tính doanh thu…</Empty>
        ) : (
          <>
            <div className="metrics">
              {[
                ["Doanh thu tiền món", money(t.food)],
                ["Đơn hoàn tất", t.orders],
                ["Phí giao hàng", money(t.delivery)],
                ["Tổng thu", money(t.collected)],
              ].map(([k, v]) => (
                <div className="panel" key={k}>
                  <small>{k}</small>
                  <strong>{v}</strong>
                </div>
              ))}
            </div>
            <div className="panel records">
              <div className="record revenue headings">
                <span>Ngày hoàn tất</span>
                <span>Chi nhánh</span>
                <span>Số đơn</span>
                <span>Tiền món</span>
                <span>Phí giao</span>
                <span>Tổng thu</span>
              </div>
              {report.rows.map((r) => (
                <div key={r.day + "-" + r.branch_id + "-" + r.branch} className="record revenue">
                  <b>{r.day.split("-").reverse().join("/")}</b>
                  <span>{r.branch}</span>
                  <span>
                    {r.orders}
                    <span className="mobile"> đơn</span>
                  </span>
                  <div>
                    <span className="mobile">Tiền món </span>
                    {money(r.food)}
                    <div className="meter">
                      <i style={{ width: (r.food / peak) * 100 + "%" }} />
                    </div>
                  </div>
                  <span>
                    <span className="mobile">Phí giao </span>
                    {money(r.delivery)}
                  </span>
                  <b>
                    <span className="mobile">Tổng </span>
                    {money(r.collected)}
                  </b>
                </div>
              ))}
              {!report.rows.length && (
                <Empty icon={ChartColumn}>Chưa có đơn hoàn tất trong khoảng này.</Empty>
              )}
            </div>
          </>
        ))
      )}
    </>
  );
}

function Accounts({ branches, me }) {
  const [users, refresh, error] = useList("auth/users");
  const [q, search] = useState(""),
    [role, setRole] = useState(""),
    [editor, edit] = useState(null),
    [removing, remove] = useState(null);
  const { busy, run, alert, clear } = useAction();
  const visible = (users || []).filter(
    (u) => (!role || role === u.role) && u.name.includes(q.trim().toLowerCase()),
  );
  function submit(e) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    run(async () => {
      const data = {
        role: editor.role,
        branch_id: editor.role === "staff" ? editor.branch_id : null,
      };
      if (editor.uid) await api("auth/users/" + editor.uid, data, "PATCH");
      else
        await api("auth/users", {
          ...data,
          name: form.get("name"),
          password: form.get("password"),
        });
      edit(null);
      refresh();
    });
  }
  return (
    <>
      <div className="title">
        <div>
          <h1>Tài khoản</h1>
          <p>{users?.length || 0} tài khoản đã đăng ký</p>
        </div>
        <button
          className="primary"
          onClick={() => {
            clear();
            edit({ role: branches.length ? "staff" : "customer", branch_id: branches[0]?.id });
          }}
        >
          <Plus />
          Tạo tài khoản
        </button>
      </div>
      <div className="toolbar opsbar">
        <SearchBox value={q} onChange={search} placeholder="Tìm tên đăng nhập…" />
        <select value={role} onChange={(e) => setRole(e.target.value)} aria-label="Lọc vai trò">
          <option value="">Tất cả vai trò</option>
          {["customer", "staff", "admin"].map((k) => (
            <option value={k} key={k}>
              {roles[k]}
            </option>
          ))}
        </select>
      </div>
      {error}
      <div className="panel records">
        <div className="record user headings">
          <span>Tên đăng nhập</span>
          <span>Vai trò</span>
          <span>Chi nhánh</span>
          <span>Thao tác</span>
        </div>
        {visible.map((u) => (
          <div className="record user" key={u.uid}>
            <b>{u.name}</b>
            <span>{roles[u.role]}</span>
            <span>
              {u.role === "admin"
                ? "Tất cả"
                : branches.find((b) => b.id === u.branch_id)?.name || "—"}
            </span>
            {u.uid === me.uid ? (
              <small>Tài khoản của bạn</small>
            ) : (
              <div className="flex">
                <button
                  className="link"
                  onClick={() => {
                    clear();
                    edit({ ...u, branch_id: u.branch_id || branches[0]?.id });
                  }}
                >
                  <Pencil />
                  Phân quyền
                </button>
                <button
                  className="icon red"
                  aria-label={"Xóa " + u.name}
                  onClick={() => {
                    clear();
                    remove(u);
                  }}
                >
                  <Trash2 />
                </button>
              </div>
            )}
          </div>
        ))}
        {!visible.length && <Empty icon={UsersRound}>Chưa có tài khoản phù hợp.</Empty>}
      </div>
      {editor && (
        <Modal
          title={editor.uid ? "Phân quyền · " + editor.name : "Tạo tài khoản"}
          close={() => edit(null)}
        >
          <form className="stack" onSubmit={submit}>
            {!editor.uid && (
              <>
                <label>
                  Tên đăng nhập
                  <input
                    name="name"
                    placeholder="3–32 ký tự không dấu"
                    pattern="[a-zA-Z0-9_.\-]{3,32}"
                    required
                    autoComplete="off"
                  />
                </label>
                <label>
                  Mật khẩu
                  <input
                    name="password"
                    type="password"
                    minLength={8}
                    maxLength={128}
                    placeholder="Tối thiểu 8 ký tự"
                    autoComplete="new-password"
                    required
                  />
                </label>
              </>
            )}
            <label>
              Vai trò
              <select
                value={editor.role}
                onChange={(e) => edit({ ...editor, role: e.target.value })}
              >
                {["customer", "staff", "admin"].map((k) => (
                  <option key={k} value={k} disabled={k === "staff" && !branches.length}>
                    {roles[k]}
                  </option>
                ))}
              </select>
            </label>
            {editor.role === "staff" && (
              <label>
                Chi nhánh làm việc
                <select
                  required
                  value={branches.some((b) => b.id === editor.branch_id) ? editor.branch_id : ""}
                  onChange={(e) => edit({ ...editor, branch_id: +e.target.value })}
                >
                  <option value="" disabled>
                    Chọn chi nhánh
                  </option>
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <p>
              {
                {
                  customer: "Chỉ xem và đặt đơn cá nhân.",
                  staff: "Xử lý đơn, cập nhật tồn kho và trạng thái món tại chi nhánh được gán.",
                  admin: "Quản lý thực đơn, giá, tồn kho, đơn hàng, doanh thu, chi nhánh và tài khoản.",
                }[editor.role]
              }
            </p>
            {alert}
            <button className="primary" disabled={busy}>
              {editor.uid ? "Lưu phân quyền" : "Tạo tài khoản"}
              <ArrowRight />
            </button>
          </form>
        </Modal>
      )}
      {removing && (
        <Modal title="Xóa tài khoản?" close={() => remove(null)}>
          <div className="stack">
            <p>
              Tài khoản <b>{removing.name}</b> sẽ mất quyền truy cập ngay. Đơn hàng và thông tin
              giao nhận vẫn được giữ để đối soát. Thao tác này không thể hoàn tác.
            </p>
            {alert}
            <div className="row">
              <button className="secondary" onClick={() => remove(null)}>
                Quay lại
              </button>
              <button
                className="primary danger"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await api("auth/users/" + removing.uid, undefined, "DELETE");
                    remove(null);
                    refresh();
                  })
                }
              >
                <Trash2 />
                Xác nhận xóa
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}

function Locations({ branches, refresh }) {
  const [editor, edit] = useState(null);
  const [removing, remove] = useState(null);
  const { alert, busy, run, clear } = useAction();
  function submit(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.currentTarget));
    run(async () => {
      if (editor.id) await api("auth/branches/" + editor.id, body, "PATCH");
      else await api("auth/branches", body);
      refresh();
      edit(null);
    });
  }
  return (
    <>
      <div className="title">
        <div>
          <h1>Chi nhánh</h1>
          <p>{branches.length} chi nhánh đang nhận đơn</p>
        </div>
        <button
          className="primary"
          onClick={() => {
            clear();
            edit({});
          }}
        >
          <Plus />
          Thêm chi nhánh
        </button>
      </div>
      <div className="grid locations">
        {branches.map((b) => (
          <div key={b.id} className="stack panel">
            <div className="row">
              <Store />
              <small>#{String(b.id).padStart(2, "0")}</small>
            </div>
            <h3>{b.name}</h3>
            <p>{b.address}</p>
            <div className="row branchActions">
              <button
                className="link"
                aria-label={"Sửa chi nhánh " + b.name}
                onClick={() => {
                  clear();
                  edit(b);
                }}
              >
                <Pencil />
                Sửa
              </button>
              <button
                className="link red"
                aria-label={"Xóa chi nhánh " + b.name}
                onClick={() => {
                  clear();
                  remove(b);
                }}
              >
                <Trash2 />
                Xóa
              </button>
            </div>
          </div>
        ))}
      </div>
      {!branches.length && <Empty>Thêm chi nhánh đầu tiên để bắt đầu nhận đơn.</Empty>}
      {editor && (
        <Modal title={editor.id ? "Sửa chi nhánh" : "Thêm chi nhánh"} close={() => edit(null)}>
          <form className="stack" onSubmit={submit}>
            <label>
              Tên chi nhánh
              <input
                name="name"
                defaultValue={editor.name}
                required
                placeholder="Ví dụ, Tây Hồ"
                minLength={2}
                maxLength={64}
              />
            </label>
            <label>
              Địa chỉ
              <input
                name="address"
                defaultValue={editor.address}
                required
                placeholder="Số nhà, đường, quận, thành phố"
                minLength={5}
                maxLength={180}
              />
            </label>
            <small>
              {editor.id
                ? "Các đơn đã đặt vẫn giữ tên và địa chỉ tại thời điểm đặt món."
                : "Chi nhánh mới nhận cùng thực đơn và có tồn kho riêng, ban đầu 12 phần mỗi món."}
            </small>
            {alert}
            <button className="primary" disabled={busy}>
              {editor.id ? "Lưu thay đổi" : "Lưu chi nhánh"}
              <ArrowRight />
            </button>
          </form>
        </Modal>
      )}
      {removing && (
        <Modal title="Xóa chi nhánh?" close={() => remove(null)}>
          <div className="stack">
            <div className="soft">
              <b>{removing.name}</b>
              <p>{removing.address}</p>
            </div>
            <p>
              {branches.length === 1
                ? "Đây là chi nhánh cuối cùng. Cửa hàng sẽ ngừng nhận đơn cho đến khi bạn thêm chi nhánh mới."
                : "Khách sẽ không thể đặt món tại chi nhánh này nữa."}{" "}
              Lịch sử đơn hàng và doanh thu vẫn được giữ lại. Thao tác này không thể hoàn tác.
            </p>
            {alert}
            <div className="row">
              <button className="secondary" onClick={() => remove(null)}>
                Quay lại
              </button>
              <button
                className="primary danger"
                disabled={busy}
                onClick={() =>
                  run(async () => {
                    await api("auth/branches/" + removing.id, undefined, "DELETE");
                    remove(null);
                    refresh();
                  })
                }
              >
                <Trash2 />
                Xác nhận xóa
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
