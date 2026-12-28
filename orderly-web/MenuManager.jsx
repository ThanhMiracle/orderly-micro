import React, { useState } from "react";
import { Pencil, Plus, Search, Trash2, Utensils } from "lucide-react";
import {
  api,
  useAction,
  useMenu,
  money,
  normalize,
  Photo,
  Modal,
  Empty,
  Branches,
  SearchBox,
} from "./ui";

const categories = ["Món chính", "Đồ uống", "Bánh ngọt"];

async function readPhoto(file) {
  if (file.size > 8 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(file.type))
    throw Error("Chọn ảnh JPG, PNG hoặc WebP tối đa 8 MB.");
  const bitmap = await createImageBitmap(file).catch(() => null);
  if (!bitmap) throw Error("Không mở được ảnh. Hãy chọn một ảnh khác.");
  const size = Math.min(bitmap.width, bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = Math.min(640, size);
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "white";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(
    bitmap,
    (bitmap.width - size) / 2,
    (bitmap.height - size) / 2,
    size,
    size,
    0,
    0,
    canvas.width,
    canvas.height,
  );
  bitmap.close();
  return canvas.toDataURL("image/jpeg", 0.86).split(",")[1];
}

function DishEditor({ item, close, saved }) {
  const { busy, run, alert } = useAction();
  const [category, select] = useState(item.category || categories[0]);
  const [image, setImage] = useState(null);
  function submit(e) {
    e.preventDefault();
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    const body = {
      ...fields,
      price: Number(fields.price),
      available: fields.available === "yes",
      image,
    };
    run(async () => {
      if (item.id) await api("products/" + item.id, { ...body, revision: item.revision }, "PATCH");
      else await api("products", body);
      saved();
    });
  }
  return (
    <Modal title={item.id ? "Sửa món" : "Thêm món"} close={close}>
      <form className="stack" onSubmit={submit}>
        <div className="flex dishPreview">
          {image ? (
            <img className="photo uploaded" src={"data:image/jpeg;base64," + image} alt="Ảnh mới" />
          ) : (
            <Photo item={{ ...item, category, photo_id: image ?? item.photo_id }} />
          )}
          <div className="stack grow">
            <label>
              Ảnh món
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                disabled={busy}
                onChange={(e) => {
                  const file = e.target.files[0];
                  e.target.value = "";
                  if (file) run(async () => setImage(await readPhoto(file)));
                }}
              />
            </label>
            {(image ||
              (image === null && (item.photo_id || (item.id <= 9 && item.photo_id !== "")))) && (
              <button className="link" type="button" onClick={() => setImage("")}>
                Bỏ ảnh
              </button>
            )}
          </div>
        </div>
        <label>
          Tên món
          <input
            name="name"
            defaultValue={item.name}
            placeholder="Ví dụ, Bún bò Huế"
            required
            minLength={2}
            maxLength={80}
          />
        </label>
        <div className="pair">
          <label>
            Nhóm món
            <select name="category" value={category} onChange={(e) => select(e.target.value)}>
              {categories.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            Giá bán (₫)
            <input
              name="price"
              type="number"
              inputMode="numeric"
              required
              min="1"
              max="999999999"
              defaultValue={item.price}
              placeholder="45000"
            />
          </label>
        </div>
        <label>
          Mô tả
          <input
            name="description"
            defaultValue={item.description}
            maxLength={240}
            placeholder="Thành phần, hương vị…"
          />
        </label>
        <label>
          Trạng thái toàn hệ thống
          <select name="available" defaultValue={item.available === false ? "no" : "yes"}>
            <option value="yes">Mở bán tại các chi nhánh còn hàng</option>
            <option value="no">Hết hàng tại tất cả chi nhánh</option>
          </select>
        </label>
        <small>
          {item.id
            ? "Thay đổi áp dụng cho mọi chi nhánh. Đơn đã đặt giữ nguyên thông tin và giá cũ."
            : "Mỗi chi nhánh bắt đầu với 12 phần. Chọn chi nhánh để điều chỉnh tồn kho."}
        </small>
        {alert}
        <button className="primary" disabled={busy}>
          {item.id ? "Lưu thay đổi" : "Thêm món"}
        </button>
      </form>
    </Modal>
  );
}

export default function MenuManager({ admin, me, branches }) {
  const [selected, pick] = useState(0);
  const branch = branches.find((b) => b.id === (admin ? selected : me.branch_id));
  const [[products, refresh, error], [stock, reload, stockError]] = useMenu(branch?.id, true);
  const [query, search] = useState("");
  const [group, select] = useState("");
  const [editor, edit] = useState(null);
  const [removing, remove] = useState(null);
  const [adjust, adjustStock] = useState(null);
  const { run, alert, busy, clear } = useAction();
  const currentStock = adjust && branch && stock?.[adjust.item.id];
  const activeItem = removing || editor || adjust?.item;
  const deleted = activeItem?.id && products && !products.some((p) => p.id === activeItem.id);
  function closeDialog() {
    edit(null);
    adjustStock(null);
    remove(null);
    clear();
  }
  function confirmDelete() {
    run(async () => {
      try {
        await api(
          "products/" + removing.id + "?revision=" + removing.revision,
          undefined,
          "DELETE",
        );
        remove(null);
      } finally {
        refresh();
        reload();
      }
    });
  }
  const stockChanged =
    currentStock &&
    (currentStock.qty !== adjust.local.qty || currentStock.available !== adjust.local.available);
  const visible = (products || []).filter(
    (item) =>
      (!group || item.category === group) && normalize(item.name).includes(normalize(query.trim())),
  );

  function changeStock(item, current, qty, available) {
    run(async () => {
      try {
        const updated = await api(
          "inventory/" + item.id + "?branch_id=" + branch.id,
          {
            qty,
            available,
            expected_qty: current.qty,
            expected_available: current.available,
          },
          "PATCH",
        );
        reload({ ...stock, [item.id]: updated });
        adjustStock(null);
      } catch (error) {
        reload();
        throw error;
      }
    });
  }
  function toggle(item, current) {
    if (branch) return changeStock(item, current, current.qty, !current.available);
    run(async () => {
      try {
        const updated = await api(
          "products/" + item.id,
          { revision: item.revision, available: !item.available },
          "PATCH",
        );
        refresh(products.map((p) => (p.id === updated.id ? updated : p)));
      } catch (error) {
        refresh();
        throw error;
      }
    });
  }
  if (!admin && !branch) return <Empty>Chưa tìm thấy chi nhánh làm việc.</Empty>;
  return (
    <>
      <div className="title">
        <div>
          <h1>Quản lý thực đơn</h1>
          <p>
            {branch
              ? "Điều chỉnh số lượng và trạng thái bán tại " + branch.name + "."
              : "Tên, giá và trạng thái bán áp dụng cho tất cả chi nhánh."}
          </p>
        </div>
        {admin && (
          <button
            className="primary"
            onClick={() => {
              clear();
              edit({});
            }}
          >
            <Plus /> Thêm món
          </button>
        )}
      </div>
      <div className="toolbar opsbar">
        <SearchBox value={query} onChange={search} placeholder="Tìm món…" />
        <select aria-label="Lọc nhóm món" value={group} onChange={(e) => select(e.target.value)}>
          <option value="">Tất cả nhóm món</option>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        {admin && (
          <Branches
            branches={branches}
            all
            value={branch?.id || 0}
            onChange={(id) => {
              clear();
              pick(id);
            }}
          />
        )}
      </div>
      {error}
      {stockError}
      {!adjust && !removing && alert}
      <div className="panel menuRecords">
        {visible.map((item) => {
          const local = branch && stock?.[item.id];
          const ready = branch ? !!local : !!stock;
          const enabled = branch ? local?.available : item.available;
          const selling =
            !branch && stock && item.available
              ? stock.total - (stock.unavailable[item.id] || 0)
              : 0;
          const soldOut = branch ? !item.available || !enabled || local?.qty === 0 : selling === 0;
          return (
            <div className="menuRecord" key={item.id}>
              <div className="flex">
                <Photo item={item} />
                <div className="grow">
                  <b>{item.name}</b>
                  <small>{item.category}</small>
                </div>
              </div>
              <b>{money(item.price)}</b>
              <div>
                <span className={"tag " + (soldOut ? "cancelled" : "ready")}>
                  {!ready ? "Đang tải…" : soldOut ? "Hết hàng" : "Còn hàng"}
                </span>
                {!branch && stock && (
                  <small>
                    {item.available
                      ? selling + "/" + stock.total + " chi nhánh còn hàng"
                      : "Ngừng bán toàn hệ thống"}
                  </small>
                )}
                {local && (
                  <small>
                    {!item.available ? "Ngừng bán toàn hệ thống" : local.qty + " phần trong kho"}
                  </small>
                )}
              </div>
              <div className="flex menuActions">
                {branch && (
                  <button
                    className="link"
                    disabled={busy || !local}
                    onClick={() => {
                      clear();
                      adjustStock({ item, local, branchId: branch.id });
                    }}
                  >
                    <Pencil /> Sửa kho
                  </button>
                )}
                {admin && !branch && (
                  <button
                    className="link"
                    aria-label={"Sửa " + item.name}
                    onClick={() => {
                      clear();
                      edit(item);
                    }}
                  >
                    <Pencil /> Sửa
                  </button>
                )}
                <button
                  className="secondary"
                  disabled={busy || !ready || (branch && (!item.available || !local?.qty))}
                  onClick={() => toggle(item, local)}
                >
                  {!enabled || (branch && soldOut)
                    ? "Mở bán"
                    : soldOut
                      ? "Ngừng bán"
                      : "Báo hết hàng"}
                </button>
                {admin && !branch && (
                  <button
                    className="link red"
                    aria-label={"Xóa món " + item.name}
                    disabled={busy}
                    onClick={() => {
                      clear();
                      remove(item);
                    }}
                  >
                    <Trash2 /> Xóa
                  </button>
                )}
              </div>
            </div>
          );
        })}
        {!visible.length && (
          <Empty icon={products ? Search : Utensils}>
            {!products
              ? "Đang tải thực đơn…"
              : products.length
                ? "Không tìm thấy món phù hợp."
                : "Thực đơn chưa có món."}
          </Empty>
        )}
      </div>
      {deleted && (
        <Modal title="Món đã được xóa" close={closeDialog}>
          <div className="stack">
            <p>
              <b>{activeItem.name}</b> không còn trong thực đơn.
            </p>
            <button className="secondary" onClick={closeDialog}>
              Quay lại thực đơn
            </button>
          </div>
        </Modal>
      )}
      {removing && !deleted && (
        <Modal title="Xóa món khỏi thực đơn?" close={closeDialog}>
          <div className="stack">
            <div className="flex dishPreview">
              <Photo item={removing} />
              <div className="grow">
                <b>{removing.name}</b>
                <p>
                  {removing.category} · {money(removing.price)}
                </p>
              </div>
            </div>
            <p>
              Món sẽ bị xóa khỏi thực đơn của <b>tất cả chi nhánh</b> và giỏ hàng chưa đặt. Các đơn
              đã đặt vẫn giữ nguyên. Bạn không thể hoàn tác thao tác này.
            </p>
            <small>Nếu chỉ tạm hết món, hãy chọn “Báo hết hàng”.</small>
            {alert}
            <div className="row">
              <button className="secondary" disabled={busy} onClick={closeDialog}>
                Quay lại
              </button>
              <button className="primary danger" disabled={busy} onClick={confirmDelete}>
                <Trash2 /> Xác nhận xóa
              </button>
            </div>
          </div>
        </Modal>
      )}
      {editor && !deleted && (
        <DishEditor
          item={editor}
          close={() => edit(null)}
          saved={() => {
            edit(null);
            search("");
            select("");
            refresh();
            reload();
          }}
        />
      )}
      {adjust && !deleted && branch?.id === adjust.branchId && (
        <Modal title={"Tồn kho · " + adjust.item.name} close={() => adjustStock(null)}>
          <form
            key={adjust.local.qty + "-" + adjust.local.available}
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              const fields = new FormData(e.currentTarget);
              changeStock(
                adjust.item,
                adjust.local,
                Number(fields.get("qty")),
                fields.get("available") === "yes",
              );
            }}
          >
            <b>{branch.name}</b>
            {stockChanged && (
              <div className="soft" role="alert">
                <p>
                  Kho vừa thay đổi. Hiện có {currentStock.qty} phần
                  {currentStock.available && currentStock.qty
                    ? " đang bán."
                    : ", món đang hết hàng."}
                </p>
                <button
                  type="button"
                  className="link"
                  onClick={() => {
                    clear();
                    adjustStock({ ...adjust, local: currentStock });
                  }}
                >
                  Dùng số liệu mới
                </button>
              </div>
            )}
            <label>
              Số phần còn lại
              <input
                type="number"
                name="qty"
                min="0"
                max="1000000"
                required
                defaultValue={adjust.local.qty}
              />
            </label>
            <label>
              Trạng thái tại chi nhánh
              <select name="available" defaultValue={adjust.local.available ? "yes" : "no"}>
                <option value="yes">Mở bán khi còn hàng</option>
                <option value="no">Báo hết hàng</option>
              </select>
            </label>
            <small>
              Số lượng bằng 0 sẽ tự báo hết hàng. Báo hết hàng thủ công vẫn giữ số lượng trong kho.
            </small>
            {alert}
            <button className="primary" disabled={busy || !currentStock || stockChanged}>
              Lưu tồn kho
            </button>
          </form>
        </Modal>
      )}
    </>
  );
}
