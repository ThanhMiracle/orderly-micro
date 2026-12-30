# Orderly Food trên Kubernetes

Chạy lệnh từ thư mục gốc của repo bằng Bash trên Linux hoặc WSL. Chọn một cách quản lý cho mỗi namespace. Dùng Helm cho lab local, Argo CD cho cụm đích hoặc áp dụng YAML trực tiếp.

| Thành phần | Cấu hình |
| --- | --- |
| [Helm chart](helm/orderly) | 8 API FastAPI cổng 8000, web cổng 80, worker không mở cổng |
| [Manifest đã render](k8s) | 11 Deployment kể cả LocalStack, 2 StatefulSet, 12 Service, 2 ConfigMap, 1 NetworkPolicy |
| [Jenkinsfile](../Jenkinsfile) | Seed job tạo các pipeline riêng bằng Jenkins Job DSL |
| [Argo CD Application](argocd/application.yaml) | Đồng bộ chart từ gốc nhánh `gitops` vào namespace `orderly` |

Mỗi namespace chạy một bản Orderly vì client Python và Nginx sử dụng tên DNS cố định. Nginx chỉ chuyển tiếp API được khai báo, tắt bộ đệm cho SSE và chặn `/internal/`. Cluster cần DNS hoạt động và StorageClass cấp được PVC ReadWriteOnce cho Redis (1 Gi) và RabbitMQ (2 Gi).

## 1. PostgreSQL bên ngoài cụm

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

### Thử trên kind với PostgreSQL ngoài cụm

Dùng Docker Linux containers, Python 3, kubectl, Helm 3 và kind. Đã kiểm tra với Docker 29, kind 0.29.0, kubectl 1.33.1 và Helm 3.17.3. Lệnh nạp image cần Docker hỗ trợ `image save --platform` và node kind dùng containerd 2. Tạo cụm **trước khi thực hiện bước tạo namespace và Secret** ở trên. Dùng database riêng cho lab.

```bash
export KUBECONFIG="$HOME/.kube/orderly-local.yaml"
kind create cluster --name orderly-local --config orderly-infra/kind.yaml --kubeconfig "$KUBECONFIG" --wait 180s
bash orderly-infra/scripts/images.sh build all
bash orderly-infra/scripts/images.sh load orderly-local
# Tạo namespace, Secret và schema theo mục 1. Điền endpoint thật trong values.yaml.
helm upgrade --install orderly orderly-infra/helm/orderly -n orderly \
  --set webNodePort=30080 --wait --timeout 8m
kubectl -n orderly get pods,pvc
```

Mở [cửa hàng](http://127.0.0.1:8080). Cấu hình [kind.yaml](kind.yaml) chỉ ánh xạ cổng web trên loopback. Khi build lại, đặt `export IMAGE_TAG=dev-2` trước hai lệnh `images.sh` và thêm `--set-string image.tag="$IMAGE_TAG"` vào lệnh Helm. Chọn tag mới cho mỗi lần build.

## 2. Jenkins Seed Job và CI/CD từng service

### Tạo seed job

1. Cài các plugin **Job DSL**, Pipeline, Git và Credentials Binding. Agent Linux có nhãn `orderly-ci` cần Git, Bash, tar, diff, Docker, Python 3 với PyYAML, Helm 3 và kubeconform. Dùng agent tin cậy có quyền truy cập Docker. Jenkins không cần kubeconfig cụm đích.
2. Tạo hai credential kiểu **Username with password** theo bảng dưới. Chọn Git tool tên `Default` hoặc sửa tên trong [pipeline của service](jenkins/service.Jenkinsfile).
3. Trên Jenkins chọn **New Item → Pipeline**, đặt tên `orderly-seed`. Chọn **Pipeline script from SCM → Git**, URL `https://github.com/ThanhMiracle/orderly-micro.git`, credential `orderly-git`, branch `*/master`, Script Path `Jenkinsfile`. Giới hạn quyền ghi vào master và quyền sửa job. Nếu đã cấu hình Multibranch Pipeline cũ, tắt trigger cũ để tránh chạy trùng.
4. Bấm **Build Now** lần đầu. Mặc định `SERVICE=all` tạo 10 job ứng dụng ở thư mục gốc Jenkins và `AUTO_BUILD=false`. Seed chỉ tạo cấu hình, không chạy build ứng dụng. Sau đó dùng **Build with Parameters** để seed lại riêng một job. Các job khác được giữ nguyên.

| ID | Username | Password |
| --- | --- | --- |
| `orderly-ghcr` | Tài khoản GitHub có quyền trên package | Token ghi package vào `ghcr.io/thanhmiracle/orderly` |
| `orderly-git` | Tài khoản bot GitHub | Token đọc mã nguồn và ghi nhánh `gitops` trong repo |

### Ví dụ phát hành riêng orders

1. Muốn cập nhật cấu hình job, vào **orderly-seed → Build with Parameters**, chọn `SERVICE=orders` và giữ `AUTO_BUILD=false`. Nếu job đã có và không thay đổi cấu hình, bỏ qua bước này.
2. Mở **orderly-orders → Build with Parameters**. Bỏ chọn `PUBLISH` để kiểm tra thử. Job chỉ build `orderly-orders/Dockerfile`, kiểm tra image và schema Kubernetes. API được kiểm tra đường dẫn health trong OpenAPI, worker kiểm tra entrypoint, web kiểm tra Nginx và file index.
3. Bật `PUBLISH` để push đúng một image `ghcr.io/thanhmiracle/orderly/orders:<git-sha>-<build-number>`. Jenkins cập nhật `image.tags.orders` trong `values-ci.yaml` trên nhánh `gitops`. Argo CD đồng bộ Deployment orders. Worker giữ tag riêng dù dùng chung schema với orders.

[Job DSL](jenkins/jobs.groovy) tạo các job `orderly-auth`, `orderly-cart`, `orderly-inventory`, `orderly-notifications`, `orderly-orders`, `orderly-payments`, `orderly-products`, `orderly-shipping`, `orderly-web` và `orderly-worker`. Muốn tự động chạy, seed lại service với `AUTO_BUILD=true`. Jenkins kiểm tra nhánh master mỗi 5 phút, lọc đường dẫn theo thư mục tương ứng, ví dụ `orderly-orders/.*`. Chạy thủ công lần đầu để thiết lập mốc so sánh. Seed lại với `AUTO_BUILD=false` để tắt lịch.

### Lần phát hành đầu và nâng cấp chart

- Khi chưa có nhánh `gitops`, lần publish đầu tiên tạo chart và bật `image.onlyTagged=true`. Chỉ ứng dụng đã có tag mới có Deployment. Các Service DNS, Redis, RabbitMQ và LocalStack được tạo sẵn cho cả hệ thống. Hoàn thành cấu hình database, Secret và registry trước khi kết nối Argo CD.
- Để khởi động đủ hệ thống, phát hành từng API trước, sau đó worker rồi web. Worker đợi orders, inventory, payments, shipping và cart. Các tính năng cần service chưa chạy sẽ chưa dùng được.
- Khi sửa Helm hoặc [values-deploy.yaml](helm/orderly/values-deploy.yaml), seed riêng `SERVICE=chart`, rồi chạy **orderly-chart** với `PUBLISH=true`. Job này cập nhật chart chung, giữ tag đã phát hành, không build image. Nếu nhánh gitops còn dùng chart 0.1.0, chạy job này một lần trước khi phát hành riêng. Tag chung cũ vẫn áp dụng cho service chưa có tag riêng.
- [promote.sh](scripts/promote.sh) kiểm tra thay đổi trong thư mục đang build, bỏ qua bản cũ và thử lại nếu job khác vừa push. [release.py](scripts/release.py) so sánh manifest trước và sau, từ chối thay đổi ngoài Deployment đã chọn. Một job service không tự phát hành thay đổi chart chung.

### Kiểm tra cục bộ

```bash
bash orderly-infra/scripts/images.sh build orders
bash orderly-infra/scripts/images.sh test orders
```

Bộ kiểm thử liên dịch vụ chạy riêng khi cần bằng `bash orderly-infra/scripts/images.sh build all` rồi `bash orderly-infra/scripts/test-kind.sh`. Script tạo cụm kind, dùng PostgreSQL tạm ngoài cụm ở cổng 5544, chạy 7 bài kiểm thử và dọn tài nguyên. Các job service không gọi bộ test này.

## 3. Kết nối Argo CD với cụm đích

Cài sẵn Argo CD trong namespace `argocd`. Nếu repo private, cấu hình quyền đọc repo trong Argo CD. Thực hiện mục 1 trên **cụm đích** trước khi đồng bộ. Với repo fork, đổi `repoURL` trong Application, `IMAGE_REPOSITORY` trong [service.Jenkinsfile](jenkins/service.Jenkinsfile) và credential tương ứng.

```bash
kubectl config current-context
kubectl get storageclass
kubectl -n orderly get secret orderly-secrets
```

Mặc định bản deploy dùng GHCR private. Tạo pull secret với token chỉ đọc package. Với image public, đặt `imagePullSecrets: []` trong `values-deploy.yaml` và bỏ qua bước này.

```bash
(
  set -e
  dir=$(mktemp -d)
  trap 'rm -rf -- "$dir"' EXIT
  read -rp 'GitHub username: ' user
  read -rsp 'GHCR read token: ' token
  printf '%s' "$token" | docker --config "$dir" login ghcr.io -u "$user" --password-stdin
  kubectl -n orderly create secret generic ghcr-pull \
    --type=kubernetes.io/dockerconfigjson --from-file=.dockerconfigjson="$dir/config.json"
)
```

Sau khi Jenkins tạo nhánh `gitops` lần đầu, áp dụng Application.

```bash
kubectl apply -f orderly-infra/argocd/application.yaml
kubectl -n argocd get application orderly -w
# Khi đã Synced và Healthy, nhấn Ctrl+C.
kubectl -n orderly get pods,pvc
kubectl -n orderly port-forward svc/web 8080:80
```

Argo CD tạo NetworkPolicy trước, sau đó tạo ConfigMap kết nối, Service và hạ tầng, tiếp đến API, worker, cuối cùng là web. Tự đồng bộ, self-heal và prune được bật. Để rollback, revert commit triển khai cần thu hồi trên nhánh `gitops` và push bình thường. Kiểm tra khả năng tương thích schema trước khi rollback. Giữ các image cũ trong registry.

Ingress mặc định tắt. Khi đã có ingress controller, DNS và Secret TLS, thêm cấu hình tương tự vào `values-deploy.yaml`. Đặt timeout và buffering của controller phù hợp với SSE.

```yaml
ingress:
  enabled: true
  className: nginx
  host: food.example.com
  tlsSecret: orderly-tls
```

## 4. Manifest thuần và đóng gói

Chart là nguồn cấu hình. Tạo lại YAML sau khi sửa template hoặc giá trị mặc định. Job orderly-chart kiểm tra sai khác bằng `render.sh --check`.

```bash
bash orderly-infra/scripts/render.sh
helm lint --strict orderly-infra/helm/orderly
helm package orderly-infra/helm/orderly -d orderly-infra/dist
kubeconform -strict -summary -kubernetes-version 1.33.0 orderly-infra/k8s
```

Để chạy YAML thuần, chuẩn bị namespace, Secret và image local giống mục 1 rồi dùng các lệnh này **thay cho Helm**. Manifest mặc định dùng ClusterIP và image `orderly/<service>:local`.

```bash
kubectl -n orderly apply -f orderly-infra/k8s
kubectl -n orderly wait --for=condition=Ready pods --all --timeout=8m
kubectl -n orderly port-forward svc/web 8080:80
```

## 5. Giới hạn vận hành

Đây là cấu hình lab đơn nút. LocalStack mô phỏng S3 và không lưu bền object. Ứng dụng có thể tái tạo ảnh mẫu và biên nhận. Redis và RabbitMQ mỗi thành phần chạy một replica. Redis chưa có xác thực và các API nội bộ tin cậy mạng trong cụm. NetworkPolicy cần CNI hỗ trợ thực thi. Trước khi mở ra Internet, cần rà soát xác thực nội bộ, TLS, sao lưu và phục hồi, dịch vụ lưu trữ, phân quyền truy cập Secret và giám sát.
