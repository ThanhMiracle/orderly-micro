# Orderly Food trên Kubernetes

**Lab Proxmox** dùng [hướng dẫn Jenkins và Argo CD](JENKINS-ARGOCD.md). Các lệnh kind, Helm trực tiếp và YAML thuần dưới đây dành cho môi trường riêng. Trên lab, Argo CD quản lý namespace `orderly` của cụm workload.

Chạy lệnh từ thư mục gốc của repo bằng Bash trên Linux hoặc WSL. Chọn một cách quản lý cho mỗi namespace. Dùng Helm cho lab local, Argo CD cho cụm đích hoặc áp dụng YAML trực tiếp.

| Thành phần | Cấu hình |
| --- | --- |
| [Helm chart](helm/orderly) | 8 API FastAPI cổng 8000, web cổng 80, worker không mở cổng |
| [Manifest đã render](k8s) | 11 Deployment kể cả LocalStack, 1 StatefulSet RabbitMQ, 11 Service, 2 ConfigMap, 1 NetworkPolicy |
| Redis ngoài cụm | VM `redis-01` tại `192.168.1.110:6379`, Secret `orderly-redis` |
| [Jenkinsfile](../Jenkinsfile) | Seed job tạo các pipeline riêng bằng Jenkins Job DSL |
| [Argo CD Application](argocd/application.yaml) | Đồng bộ chart từ gốc nhánh `gitops` vào namespace `orderly` |

Mỗi namespace chạy một bản Orderly vì client Python và Nginx sử dụng tên DNS cố định. Nginx chỉ chuyển tiếp API được khai báo, tắt bộ đệm cho SSE và chặn `/internal/`. Cluster cần DNS hoạt động và StorageClass cấp được PVC ReadWriteOnce cho RabbitMQ (2 Gi).

## 1. PostgreSQL và Redis bên ngoài cụm

### Redis

Helm và [YAML thuần](k8s/apps.yaml) dùng VM Redis qua `redis.externalHost`. Các Deployment `cart`, `products`, `inventory`, `orders` và `worker` cần Secret `orderly-redis` với key `REDIS_PASSWORD` trong namespace `orderly`. Xem [cấu hình VM và Secret](JENKINS-ARGOCD.md#dùng-redis-trên-vm-110). Kubernetes không cấp dung lượng lưu trữ cho Redis.

Với môi trường thử nghiệm, dùng Redis riêng có mật khẩu trên cổng 6379. Sau khi tạo namespace, tạo Secret bằng mật khẩu của Redis thử nghiệm. Với Helm, truyền `--set-string redis.externalHost="$TEST_REDIS_HOST"`. Với YAML thuần, thay `redis.externalHost` trong `values.yaml` rồi render lại riêng cho môi trường đó. Tránh dùng VM của lab cho bài test tạo dữ liệu.

### PostgreSQL

Chart chỉ cấu hình kết nối tới PostgreSQL có sẵn. Không có Pod, Service, PVC hoặc Job tạo PostgreSQL. Docker Compose giữ cấu hình lab riêng.

**Thay địa chỉ mẫu trước khi triển khai.** Sửa khối sau trong [values.yaml](helm/orderly/values.yaml), sau đó chạy `bash orderly-infra/scripts/render.sh` để đồng bộ YAML trong Git. Nếu chỉ muốn ghi đè cho cụm Argo CD, thêm khối này vào [values-deploy.yaml](helm/orderly/values-deploy.yaml). Với manifest thuần, thông tin kết nối nằm trong [database.yaml](k8s/database.yaml).

```yaml
externalDatabase:
  host: postgres.example.invalid
  port: 5432
  name: orderly
  sslMode: require
  caSecret: ""
```

Dùng địa chỉ mà pod có thể phân giải và kết nối được. Cho phép lưu lượng từ cụm tới cổng PostgreSQL. Với TLS xác thực máy chủ, đặt `sslMode: verify-full`, tạo Secret chứa key `ca.crt` bằng lệnh dưới đây rồi đặt `caSecret: orderly-pg-ca`.

```bash
kubectl config current-context
kubectl create namespace orderly
# Chỉ cần khi sử dụng CA riêng
kubectl -n orderly create secret generic orderly-pg-ca --from-file=ca.crt=/path/to/ca.crt
```

### Tạo mật khẩu và khởi tạo schema lần đầu

Chọn đúng kube-context và namespace. Chạy lệnh sau một lần. Script hỏi mật khẩu admin ứng dụng (8–128 ký tự), sinh mật khẩu cho RabbitMQ và 7 role rồi tạo Secret `orderly-secrets`. Script từ chối ghi đè Secret hiện có.

```bash
python3 orderly-infra/scripts/create-secret.py orderly
```

DBA chuẩn bị trước database trống, ví dụ `orderly`. Từ máy có kubectl và psql 17, điền thông tin thật vào các biến sau. Tài khoản DBA cần quyền tạo role, tạo schema thuộc các role đó, đặt search_path và cấp CONNECT. Dùng cơ chế nhập mật khẩu của psql hoặc file .pgpass. Thông tin đăng nhập DBA không lưu trong Secret ứng dụng.

```bash
(
  export PGHOST=postgres.example.invalid PGPORT=5432 PGDATABASE=orderly
  export PGUSER=your_dba PGSSLMODE=require
  # Với verify-full, cấu hình cả PGSSLROOTCERT trên máy DBA.
  python3 orderly-infra/scripts/init-db.py --namespace orderly
)
```

[init-db.py](scripts/init-db.py) đọc mật khẩu từ Secret rồi tạo các role và schema trùng tên `auth`, `products`, `inventory`, `orders`, `payments`, `shipping`, `notifications`. Worker dùng chung role `orders`. Các service tự tạo bảng khi khởi động. Tên role cố định trong mã nguồn và có phạm vi toàn máy chủ PostgreSQL. Nếu role hoặc schema đã tồn tại, giao dịch dừng và rollback. Không chạy lại khi nâng cấp. Đổi Secret không tự đổi mật khẩu trong PostgreSQL hoặc RabbitMQ. Sao lưu Secret cùng dữ liệu.

### Thử trên kind với PostgreSQL và Redis ngoài cụm

Dùng Docker Linux containers, Python 3, kubectl, Helm 3 và kind. Đã kiểm tra với Docker 29, kind 0.29.0, kubectl 1.33.1 và Helm 3.17.3. Lệnh nạp image cần Docker hỗ trợ `image save --platform` và node kind dùng containerd 2. Tạo cụm **trước khi thực hiện bước tạo namespace và Secret** ở trên. Dùng database riêng cho lab.

```bash
export KUBECONFIG="$HOME/.kube/orderly-local.yaml"
kind create cluster --name orderly-local --config orderly-infra/kind.yaml --kubeconfig "$KUBECONFIG" --wait 180s
bash orderly-infra/scripts/images.sh build all
bash orderly-infra/scripts/images.sh load orderly-local
# Tạo namespace, Secret và schema theo mục 1. Dùng PostgreSQL thử nghiệm trong values.yaml.
read -rp 'Host Redis thử nghiệm (không kèm cổng): ' TEST_REDIS_HOST
read -rsp 'Mật khẩu Redis thử nghiệm: ' redis_password; echo
printf '%s' "$redis_password" | kubectl -n orderly create secret generic orderly-redis \
  --from-file=REDIS_PASSWORD=/dev/stdin
unset redis_password
helm upgrade --install orderly orderly-infra/helm/orderly -n orderly \
  --set-string "redis.externalHost=${TEST_REDIS_HOST:?Cần host Redis thử nghiệm}" \
  --set webNodePort=30080 --wait --timeout 8m
kubectl -n orderly get pods,pvc
```

Mở [cửa hàng](http://127.0.0.1:8080). Cấu hình [kind.yaml](kind.yaml) chỉ ánh xạ cổng web trên loopback. Khi build lại, đặt `export IMAGE_TAG=dev-2` trước hai lệnh `images.sh` và thêm `--set-string image.tag="$IMAGE_TAG"` vào lệnh Helm. Chọn tag mới cho mỗi lần build.

## 2. Jenkins và Argo CD trên Proxmox

Xem [quy trình setup, phát hành và rollback](JENKINS-ARGOCD.md). Jenkins kiểm tra các nhánh làm việc, phát hành từ `master` và chờ admin duyệt trước khi cập nhật `gitops`. Argo CD trên `.107` đọc chart ở gốc nhánh đó, dùng [values-deploy.yaml](helm/orderly/values-deploy.yaml) và `values-ci.yaml` để triển khai qua VIP `192.168.1.100:8443`.

## 3. Kiểm tra cục bộ

```bash
bash orderly-infra/scripts/images.sh build orders
bash orderly-infra/scripts/images.sh test orders
bash orderly-infra/tests/gitops.sh
```

Bài kiểm tra GitOps dùng repo tạm trên đĩa. Để kiểm thử liên dịch vụ, chạy `bash orderly-infra/scripts/images.sh build all` rồi `bash orderly-infra/scripts/test-kind.sh`. Script tạo cụm kind, chạy PostgreSQL (5544) và Redis có mật khẩu (6379) trong hai container tạm ngoài cụm, chạy 7 bài kiểm thử và dọn tài nguyên.

## 4. Manifest thuần và đóng gói

Chart là nguồn cấu hình. Tạo lại YAML sau khi sửa template hoặc giá trị mặc định. CI và job phát hành kiểm tra sai khác bằng `render.sh --check`.

```bash
bash orderly-infra/scripts/render.sh
helm lint --strict orderly-infra/helm/orderly
helm package orderly-infra/helm/orderly -d orderly-infra/dist
kubeconform -strict -summary -kubernetes-version 1.35.0 orderly-infra/k8s
```

Để chạy YAML thuần, chuẩn bị namespace, Secret và image local giống mục 1 rồi dùng các lệnh này **thay cho Helm**. Manifest mặc định dùng ClusterIP và image `orderly/<service>:local`.

```bash
kubectl -n orderly apply -f orderly-infra/k8s
kubectl -n orderly wait --for=condition=Ready pods --all --timeout=8m
kubectl -n orderly port-forward svc/web 8080:80
```

## 5. Giới hạn vận hành

LocalStack mô phỏng S3 và không lưu bền object. Ứng dụng có thể tái tạo ảnh mẫu và biên nhận. RabbitMQ chạy một replica. Redis dùng mật khẩu và chưa bật TLS. Việc sao lưu Redis thực hiện trên VM. Các API nội bộ tin cậy mạng trong cụm. NetworkPolicy cần CNI hỗ trợ thực thi. Trước khi mở ra Internet, cần rà soát xác thực nội bộ, TLS, sao lưu và phục hồi, dịch vụ lưu trữ, phân quyền truy cập Secret và giám sát.
