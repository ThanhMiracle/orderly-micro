# Cài đặt Jenkins và Argo CD cho Orderly trên Proxmox

**Mọi thay đổi triển khai đều cần admin duyệt trên Jenkins**, kể cả cập nhật chart và rollback. Phê duyệt gắn với mã nguồn, image digest và nội dung GitOps cụ thể. Argo CD chỉ theo dõi nhánh `gitops`. Jenkins không cần kubeconfig hoặc mật khẩu Argo CD.

```text
feature/* → develop → release/* ─┐
hotfix/* ────────────────────────┴→ master → Jenkins build/test → Harbor
                                              ↓
                                    Admin xem diff và duyệt
                                              ↓
                                       gitops → Argo CD → orderly-lab
```

[1. Ansible](#1-chuẩn-bị-máy-ảo-và-dịch-vụ) · [2. Harbor](#2-harbor-và-quyền-pull-image) · [3. Dữ liệu](#3-khởi-tạo-tài-khoản-ứng-dụng-và-schema-một-lần) · [4. Jenkins](#4-mở-jenkins-và-kết-nối-agent) · [5. Pipeline](#5-tạo-credentials-và-seed-job) · [6. Argo CD](#6-kết-nối-argo-cd-với-repo-và-triển-khai) · [7. Rollback và lỗi](#7-cập-nhật-rollback-và-xử-lý-lỗi)

**Chọn điểm bắt đầu**

- **Lab đã có Kubernetes và Harbor** — thiết lập biến bên dưới, kiểm tra những gì đã chạy ở mục 1 rồi chỉ cài phần còn thiếu.
- **Lab mới** — đi từ mục 1 đến mục 6. Chuẩn bị hai môi trường agent tách biệt cho CI và phát hành. Terraform hiện chỉ tạo VM cho controller và các dịch vụ hạ tầng.
- **Đã có Jenkins và Argo CD** — nếu đã có đủ ba Secret và schema, kiểm tra agent ở mục 4, tạo job ở mục 5 và kết nối ứng dụng ở mục 6.

| Thành phần | Địa chỉ và nhiệm vụ |
|---|---|
| Jenkins controller | `192.168.1.108`, Docker Compose, chỉ nghe `127.0.0.1:8080` |
| Jenkins agents | Linux amd64, `orderly-ci` và `orderly-release`, mỗi agent một executor và Docker riêng |
| Harbor | `https://192.168.1.105`, project private `orderly` |
| Argo CD | `192.168.1.107`, cụm quản trị độc lập, namespace `argocd` |
| Cụm workload | `orderly-lab`, API `https://192.168.1.100:8443`, namespace `orderly` |
| PostgreSQL | VM `postgresql-01` tại `192.168.1.109:5432` |
| Redis | VM `redis-01` tại `192.168.1.110:6379`, nằm ngoài Kubernetes |
| Ứng dụng | HAProxy tại VIP `192.168.1.100`, host `orderly.lab`. RabbitMQ dùng PVC `nfs-shared` trên `.106` |

Các lệnh dùng Bash. Trên máy quản trị, cài Git, SSH, Make, curl, kubectl 1.35, Python 3 có venv và PyYAML, OpenSSL và psql 16 trở lên. Đặt các biến sau trong mỗi terminal quản trị. File `main.kubeconfig` chứa quyền quản trị cụm, giữ quyền `0600` và chỉ dùng trên máy quản trị. Chỉ chạy các lệnh chứa mật khẩu trong terminal riêng.

```bash
export LAB="$HOME/promox"
export KUBECONFIG="$LAB/orderly-ansible/artifacts/main.kubeconfig"
cd "$LAB/orderly-micro"
```

## 1. Chuẩn bị máy ảo và dịch vụ

### Kiểm tra lab hiện có

Các lệnh sau chỉ đọc trạng thái. Nếu lab mới chưa có kubeconfig, chuyển sang phần cài đặt bên dưới.

```bash
kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}'; echo
kubectl get nodes -o wide
kubectl get ingressclass haproxy
kubectl get storageclass nfs-shared
kubectl -n orderly get secret orderly-redis orderly-secrets harbor-pull -o name
ssh ubuntu@192.168.1.107 'kubectl -n argocd get pods'
ssh ubuntu@192.168.1.108 'curl -fsS -o /dev/null -w "Jenkins HTTP %{http_code}\n" http://127.0.0.1:8080/login'
```

Đích của `kubectl` trên máy quản trị phải là `https://192.168.1.100:8443`, có 3 master và 2 worker ở trạng thái `Ready`. Dừng nếu sai cụm. Trên `.107` chỉ có một node quản trị. Khi cài xong, các Pod Argo CD phải sẵn sàng và Jenkins trả HTTP 200.

| Nếu thiếu | Bước cần làm |
|---|---|
| Argo CD, namespace `orderly` hoặc quyền triển khai | Chạy `make argocd` với đầy đủ inventory sau khi có Kubernetes và Harbor |
| Jenkins controller | Chạy `make jenkins` sau khi đọc cảnh báo bên dưới |
| Secret `orderly-redis` | Kiểm tra Vault, PostgreSQL, Redis và bước `make orderly` |
| Secret `harbor-pull` | Làm mục 2 |
| Secret `orderly-secrets` | Kiểm tra DB ở mục 3. Nếu đã có dữ liệu, khôi phục Secret tương ứng từ bản sao lưu |

### Cài đặt bằng Ansible

1. Đối chiếu `orderly-proxmox-terraform/terraform.tfvars` với `orderly-ansible/inventories/lab/hosts.ini`. Nếu đủ 11 VM đúng cấu hình, bỏ qua Terraform. Nếu thiếu VM hoặc phải đổi cấu hình VM 108, dùng đúng state theo README Terraform, chạy `make init`, `make validate`, `make plan` rồi duyệt trước `make apply`. Dừng nếu kế hoạch sẽ thay thế VM 108 hoặc xóa dữ liệu. Không dùng lại file plan cũ.
2. Kiểm tra host key qua console Proxmox bằng `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. Khi SSH cảnh báo đổi key, xác minh đúng VM và fingerprint trước khi cập nhật known_hosts. Kiểm tra đường dẫn private key trong inventory.
3. Cho controller, agent và Argo CD truy cập GitHub qua HTTPS. Agent còn cần truy cập Harbor, registry của các image nền, kho npm/PyPI và nguồn schema của kubeconform. Giới hạn TCP 5432 và 6379 từ LAN cho worker `.103`, `.104`. Cấu hình giả định Cilium chuyển IP nguồn của Pod thành IP worker khi đi ra LAN. Redis dùng mật khẩu trên mạng lab riêng, chưa mã hóa TLS.

> **Nếu VM 108 đang chạy monitoring, hãy sao lưu trước.** `make common` gỡ Node Exporter trên các VM. `make jenkins` gỡ Prometheus, Grafana, cấu hình và quyền giám sát cũ, kể cả kube-state-metrics. Playbook giữ các Docker volume cũ. Chỉ chạy khi đã sẵn sàng chuyển đổi. `make orderly` thay đổi địa chỉ lắng nghe và có thể khởi động lại PostgreSQL, Redis trên hai VM chuyên dụng.

```bash
cd "$LAB/orderly-ansible"
test -x .venv/bin/ansible-playbook || python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
make deps
python scripts/validate_inventory.py
vault=inventories/lab/group_vars/all/vault.yml
if test -f "$vault"; then
  ansible-vault edit "$vault"
else
  ansible-vault create "$vault"
fi
```

Trong trình soạn thảo, đối chiếu với `vault.yml.example`. Giữ nguyên các mật khẩu đang dùng. Vault cần có `vault_harbor_admin_password` và `vault_harbor_db_password` (ít nhất 12 ký tự mỗi giá trị), `vault_postgresql_password` cho tài khoản postgres và `vault_orderly_redis_password` là chuỗi 64 ký tự hex trong dấu nháy sinh từ `openssl rand -hex 32`. Mỗi lệnh Make bên dưới sẽ hỏi mật khẩu mở Vault.

```bash
make inventory
make ping
make check
ansible-playbook -i inventories/lab/hosts.ini playbooks/85-orderly.yml --syntax-check --ask-vault-pass
```

**Lab mới** chạy lần lượt từng lệnh dưới đây. Dừng nếu có lỗi. **Lab đã chạy** chọn các lệnh còn thiếu theo bảng ở trên. Nếu đổi VM 108 từ monitoring sang Jenkins, kiểm tra RAM đã lên 4 GiB rồi chạy `make common` trước `make jenkins`.

```bash
make preflight
make common
make harbor
make kubernetes
make storage
make argocd
make jenkins
make postgresql
make redis

# Bước riêng sau khi có namespace orderly và hai dịch vụ dữ liệu
make orderly
make verify
```

`make install` không bao gồm `make orderly`. Playbook `85-orderly.yml` tạo DB `orderly` nếu chưa có, cho phép 7 role kết nối qua TLS từ IP worker, cấu hình Redis và ghi Secret `orderly-redis` trên cụm workload. Chạy lại phần kiểm tra đầu mục 1. Lúc này lab mới vẫn thiếu `harbor-pull` và `orderly-secrets`.

### Dùng Redis trên VM 110

**Nếu VM đã phục vụ Orderly**, giữ nguyên mật khẩu và dữ liệu. Bỏ qua `make redis` khi đã cài Redis. Chỉ chạy `make orderly` khi cần áp dụng cấu hình Ansible và đã đối chiếu mật khẩu, địa chỉ lắng nghe cùng danh sách máy đang dùng VM. Playbook giới hạn kết nối Redis ở localhost và hai worker `.103`, `.104`.

Trong [values-deploy.yaml](helm/orderly/values-deploy.yaml), `redis.externalHost` trỏ tới `192.168.1.110`. Các Pod `cart`, `products`, `inventory`, `orders` và `worker` kết nối trực tiếp đến VM qua TCP 6379. Chúng lấy `REDIS_PASSWORD` từ Secret `orderly-redis` trong namespace `orderly`. Chart không tạo Pod, Service hay PVC cho Redis.

Nếu VM được quản lý riêng và chưa có Secret, dùng mật khẩu **hiện tại** của VM để tạo Secret một lần trên cụm workload. Bỏ qua lệnh này nếu Ansible đã tạo Secret. Lệnh chỉ tạo thông tin đăng nhập cho Pod, không đổi cấu hình VM.

```bash
(
  set -euo pipefail
  test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = https://192.168.1.100:8443
  read -rsp 'Mật khẩu Redis hiện tại trên VM 110: ' redis_password; echo
  test -n "$redis_password"
  printf '%s' "$redis_password" | kubectl -n orderly create secret generic orderly-redis \
    --from-file=REDIS_PASSWORD=/dev/stdin
)
```

## 2. Harbor và quyền pull image

### Cài CA trên máy quản trị và máy chạy Docker của agent

Lấy chứng chỉ công khai qua SSH từ máy quản trị. So sánh fingerprint với kết quả `sudo openssl x509 -in /etc/orderly-harbor/pki/ca.crt -noout -fingerprint -sha256` trên console Harbor. Chỉ chuyển file `harbor-ca.crt` đã xác minh sang máy agent.

```bash
mkdir -p "$LAB/orderly-ansible/artifacts"
cd "$LAB/orderly-ansible/artifacts"
ssh ubuntu@192.168.1.105 'sudo cat /etc/orderly-harbor/pki/ca.crt' > harbor-ca.crt
openssl x509 -in harbor-ca.crt -noout -fingerprint -sha256
```

Trên mỗi máy Ubuntu, từ thư mục chứa `harbor-ca.crt`, cài [CA cho Docker](https://docs.docker.com/engine/security/certificates/) và hệ điều hành. Ansible đã cấu hình CA cho containerd trên các node Kubernetes.

```bash
sudo install -D -m 0644 harbor-ca.crt /etc/docker/certs.d/192.168.1.105/ca.crt
sudo install -m 0644 harbor-ca.crt /usr/local/share/ca-certificates/orderly-harbor.crt
sudo update-ca-certificates
curl -fsS https://192.168.1.105/api/v2.0/health
```

### Tách tài khoản push và pull

Đăng nhập [Harbor](https://192.168.1.105) bằng `admin` và mật khẩu ban đầu từ Vault. Vào **Projects → New Project**, tạo project private `orderly` nếu chưa có. Trong **Robot Accounts** của project, tạo hai robot và lưu tên đầy đủ gồm cả tiền tố cùng secret riêng từng robot.

| Robot | Quyền trên repository | Nơi lưu |
|---|---|---|
| CI | Pull và Push | Credential `orderly-harbor` của Jenkins ở mục 5 |
| Workload | Chỉ Pull | Secret `harbor-pull` trên cụm workload |

Trên máy quản trị, tạo [imagePullSecret](https://kubernetes.io/docs/tasks/configure-pod-container/pull-image-private-registry/) bằng robot **chỉ pull**. Lệnh sau gửi cấu hình trực tiếp qua stdin, không lưu token ra đĩa. Bỏ qua nếu Secret đã hoạt động.

```bash
(
  set -euo pipefail
  test "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')" = https://192.168.1.100:8443
  python3 -c '
import base64, getpass, json
user = getpass.getpass("Tên robot pull (ẩn): ")
token = getpass.getpass("Secret robot pull: ")
if not user or not token:
    raise SystemExit("Thiếu thông tin robot")
auth = base64.b64encode(f"{user}:{token}".encode()).decode()
config = {"auths": {"192.168.1.105": {"auth": auth}}}
print(json.dumps({"apiVersion": "v1", "kind": "Secret",
    "metadata": {"name": "harbor-pull", "namespace": "orderly"},
    "type": "kubernetes.io/dockerconfigjson",
    "stringData": {".dockerconfigjson": json.dumps(config)}}))
' | kubectl create -f -
)
```

## 3. Khởi tạo tài khoản ứng dụng và schema một lần

**Chỉ khởi tạo trên DB trống.** Nếu đã có Secret và schema thì chuyển đến mục 4. Nếu chỉ còn một trong hai, kiểm tra bản sao lưu trước khi làm tiếp. Để xem schema và các role hiện có, chạy từ máy quản trị.

```bash
ssh ubuntu@192.168.1.109 'sudo -u postgres psql -X -d orderly -c "\dn" -c "\du"'
```

Khi chưa có các role và schema `auth`, `products`, `inventory`, `orders`, `payments`, `shipping`, `notifications`, mở tunnel tới PostgreSQL và giữ terminal này chạy.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:15432:127.0.0.1:5432 ubuntu@192.168.1.109
```

Trong terminal khác đã đặt `LAB` và `KUBECONFIG`, chạy các lệnh dưới đây cho DB trống. Script đầu hỏi mật khẩu admin **ứng dụng** và sinh mật khẩu RabbitMQ cùng 7 role. Khi psql hỏi, nhập giá trị `vault_postgresql_password`.

```bash
cd "$LAB/orderly-micro"
env -u ADMIN_PASSWORD python3 orderly-infra/scripts/create-secret.py orderly && \
PGHOST=127.0.0.1 PGPORT=15432 PGDATABASE=orderly PGUSER=postgres PGSSLMODE=require \
  python3 orderly-infra/scripts/init-db.py --namespace orderly
kubectl -n orderly get secret orderly-secrets orderly-redis harbor-pull -o name
```

[init-db.py](scripts/init-db.py) dùng một giao dịch và dừng nếu role hoặc schema đã tồn tại. Nếu lỗi sau khi tạo Secret, giữ nguyên Secret và kiểm tra DB trước khi thử lại. Worker dùng role `orders`. Có thể đóng tunnel sau khi khởi tạo. Sao lưu Secret cùng dữ liệu. `sslMode: require` mã hóa kết nối PostgreSQL. Để xác minh danh tính máy chủ, dùng chứng chỉ đúng SAN, `verify-full` và `externalDatabase.caSecret`.

## 4. Mở Jenkins và kết nối agent

Từ máy quản trị, giữ tunnel chạy. Dùng cổng local 18080 để tránh trùng Docker Compose.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18080:127.0.0.1:8080 ubuntu@192.168.1.108
```

Chỉ ở lần cài đầu, lấy mật khẩu mở khóa trong terminal riêng.

```bash
ssh ubuntu@192.168.1.108 'sudo docker compose -f /opt/orderly-jenkins/compose.yml exec -T jenkins cat /var/jenkins_home/secrets/initialAdminPassword'
```

1. Mở [Jenkins](http://127.0.0.1:18080), mở khóa và tạo admin. Với cách truy cập qua tunnel này, đặt Jenkins URL là `http://127.0.0.1:18080/`.
2. Trong *Manage Jenkins → Plugins*, kiểm tra và cài các plugin còn thiếu gồm **Pipeline**, **Pipeline: Declarative**, **Git**, **Credentials Binding**, **Job DSL**, **Folders**, **Timestamper**, **GitHub Branch Source** và **Matrix Authorization Strategy**.
3. Trong *Manage Jenkins → Tools*, kiểm tra Git tên `Default` để khớp với `gitToolName` trong pipeline.
4. Trong *Manage Jenkins → Nodes → Built-In Node → Configure*, đặt **executors = 0** theo [hướng dẫn tách controller và agent](https://www.jenkins.io/doc/book/security/controller-isolation/).

### Agent Linux amd64

VM `.108` có 4 GiB RAM dành cho controller. Chọn máy Linux tin cậy dành cho build và cài [Docker Engine trên Ubuntu](https://docs.docker.com/engine/install/ubuntu/) nếu chưa có. Dùng hai máy hoặc VM tách biệt. Agent `orderly-ci` chạy mã nhánh làm việc, ưu tiên máy dùng một lần không có quyền vào mạng dữ liệu. Agent `orderly-release` chỉ chạy seed và phát hành từ master đã bảo vệ. Không chia sẻ Docker socket, cache ghi được hoặc workspace giữa hai máy. Quyền Docker trên host có thể cấp quyền quản trị máy đó. Tránh để Vault, kubeconfig và SSH key quản trị trong tài khoản build.

Trên Ubuntu agent, dùng tài khoản vận hành để cài công cụ dưới đây. Sau đó chạy các lệnh kiểm tra từ tài khoản build. Tài khoản agent cần chạy được `docker info` không qua sudo. Đảm bảo đã cài CA Harbor ở bước 2.

```bash
sudo apt-get update
sudo apt-get install -y git bash tar diffutils curl ca-certificates python3-yaml openjdk-21-jre-headless
(
  set -euo pipefail
  tmp=$(mktemp -d)
  trap 'rm -rf -- "$tmp"' EXIT
  cd "$tmp"
  file=helm-v3.19.0-linux-amd64.tar.gz
  curl -fsSLO "https://get.helm.sh/$file"
  curl -fsSL "https://get.helm.sh/$file.sha256sum" | sha256sum -c -
  tar xzf "$file" linux-amd64/helm
  sudo install -m 0755 linux-amd64/helm /usr/local/bin/helm
  url=https://github.com/yannh/kubeconform/releases/download/v0.8.0
  curl -fsSLO "$url/kubeconform-linux-amd64.tar.gz"
  curl -fsSL "$url/CHECKSUMS" | grep ' kubeconform-linux-amd64.tar.gz$' | sha256sum -c -
  tar xzf kubeconform-linux-amd64.tar.gz kubeconform
  sudo install -m 0755 kubeconform /usr/local/bin/kubeconform
)
# Chạy từ shell của tài khoản build
java -version
docker info >/dev/null
python3 -c 'import yaml'
helm version --short
kubeconform -v
```

Theo [hướng dẫn tạo agent](https://www.jenkins.io/doc/book/using/using-agents/), trong *Manage Jenkins → Nodes → New Node*, chọn **Permanent Agent**. Tạo hai node lần lượt tên và label `orderly-ci`, `orderly-release`. Mỗi node có 1 executor, Usage **Only build jobs with label expressions matching this node**, remote root là đường dẫn tuyệt đối từ `echo "$HOME/jenkins-agent"` trên agent. Chọn *Launch agent by connecting it to the controller* và **WebSocket**.

Trên máy agent, dùng tài khoản vận hành mở một tunnel giống lệnh ở đầu mục 4. Kiểm tra `curl -fsS http://127.0.0.1:18080/login >/dev/null` trên chính máy này. Chạy dưới tài khoản build, dán secret lấy từ trang node khi được hỏi.

```bash
umask 077
mkdir -p "$HOME/jenkins-agent"
cd "$HOME/jenkins-agent"
curl -fsSLo agent.jar http://127.0.0.1:18080/jnlpJars/agent.jar
read -rp 'Tên node (orderly-ci hoặc orderly-release): ' agent_name
read -rsp 'Agent secret: ' agent_secret; echo
printf '%s\n' "-jar agent.jar -url http://127.0.0.1:18080/ -name $agent_name -webSocket -secret $agent_secret" > launch.args
chmod 600 launch.args
unset agent_secret
java @launch.args
```

Đợi node **Online**. File `launch.args` chứa secret, giữ quyền `0600` và tránh đưa vào Git. Giữ tunnel và tiến trình Java hoạt động khi build. Khi chạy lâu dài, quản lý cả hai bằng service tự khởi động. Không cần mở cổng 50000 hoặc mount Docker socket vào controller.

## 5. Tạo credentials và seed job

### Luồng nhánh và quyền triển khai

| Nhánh | Tạo từ đâu | Kiểm tra và đích tiếp theo |
|---|---|---|
| `feature/ORD-123-cart` | `develop` | Chạy `orderly-check` với tên nhánh. Tạo PR vào `develop` |
| `develop` | `master` khi khởi tạo | `orderly-develop` kiểm tra tích hợp mỗi khi phát hiện thay đổi, chu kỳ khoảng 5 phút |
| `release/1.2.0` | `develop` | Kiểm tra cả 10 image qua `orderly-check`, sửa lỗi rồi PR vào `master` |
| `hotfix/ORD-456` | `master` | Kiểm tra phần thay đổi qua `orderly-check`, PR vào `master`, đưa bản sửa về `develop` |
| `master` | PR được review | Nguồn duy nhất của job phát hành. Chọn `TARGET` và yêu cầu admin duyệt |
| `gitops` | Jenkins tạo từ lần phát hành `all` đầu tiên | Chỉ chứa chart và cấu hình đã được duyệt. Argo CD theo dõi nhánh này |

Mỗi PR ghi rõ SHA đã kiểm tra và link build. Kiểm tra lại sau khi push thêm commit. Sau khi merge release hoặc hotfix, tạo PR đồng bộ `master` về `develop`. Các nhánh ngắn hạn chỉ cần tạo khi có công việc tương ứng. Chỉ có một đích triển khai `orderly-lab/orderly`. Không trỏ các nhánh thử nghiệm vào PostgreSQL và Redis của lab.

**Ví dụ** sau khi đã có `origin/develop`, bắt đầu từ working tree sạch.

```bash
cd "$LAB/orderly-micro"
git fetch origin
git switch -c feature/ORD-123-cart origin/develop
# Sau khi sửa và commit
git push -u origin feature/ORD-123-cart
```

Job `orderly-check` nhận tên nhánh trong cùng repo. Script từ `master` chọn nhánh, sau đó agent CI chạy mã của nhánh đã chọn. Feature so với `develop`, hotfix so với `master` theo merge-base. Đổi `orderly-infra/` hoặc `Jenkinsfile` sẽ kiểm tra toàn bộ image. `develop` và `release/*` luôn kiểm tra cả 10. Bài kiểm tra image gồm build, kiểm tra dependency và import ứng dụng hoặc kiểm tra Nginx. Bộ kiểm thử liên dịch vụ trên [kind](KUBERNETES.md#3-kiểm-tra-cục-bộ) chạy riêng trước khi merge release.

### Bảo vệ nhánh trước khi bật Argo CD

1. Dừng các build cũ đang chờ, vô hiệu hóa job cũ có `PUBLISH` hoặc `AUTO_BUILD`. Thu hồi token ghi toàn cục `orderly-gitops` và credential Harbor toàn cục cũ sau khi di chuyển. Kiểm tra cả quyền viết của bot cũ. Nếu Application đang tự đồng bộ từ nhánh chưa được bảo vệ, tạm dừng auto-sync trong lúc chuyển đổi.
2. Đưa pipeline, chart, các script và [CODEOWNERS](../.github/CODEOWNERS) đã duyệt lên `master`. Kiểm tra `@ThanhMiracle` có quyền review và thay bằng nhóm quản trị phù hợp nếu cần. Tạo `develop` từ bản `master` này trên GitHub nếu chưa có. Nếu đã có `develop`, đồng bộ qua PR, không ghi đè lịch sử. Jenkins đọc GitHub, các file chưa commit trên laptop sẽ không có trong job.
3. Tạo GitHub App riêng cho Jenkins, cấp **Contents: Read and write** chỉ cho repo `ThanhMiracle/orderly-micro`. Lưu App ID và private key trong kho credential Jenkins của folder phát hành ở bước sau. Không cấp quyền quản trị repo cho App.
4. Dùng [script tạo ruleset](scripts/rulesets.py) trên máy quản trị. Lệnh chỉ xuất JSON để xem trước. Nhập App ID dạng số, khác Installation ID.

```bash
cd "$LAB/orderly-micro"
read -rp 'GitHub App ID: ' app_id
python3 orderly-infra/scripts/rulesets.py "$app_id" dist/rulesets
ls dist/rulesets
```

Trong **Settings → Rules → Rulesets** của repo, kiểm tra các quy tắc hiện có và nhập từng JSON phù hợp. Xác nhận trạng thái **Active** theo [tài liệu GitHub Rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository).

| Ruleset | Phạm vi và quy tắc |
|---|---|
| `orderly-history` | Cấm xóa và force-push vào `master`, `develop`, `gitops`, kể cả với App |
| `orderly-review` | `master` và `develop` nhận PR có ít nhất một review, yêu cầu Code Owner ở các đường dẫn được bảo vệ và duyệt lại sau thay đổi |
| `orderly-gitops` | Chặn tạo và cập nhật `gitops`, chỉ App ghi GitOps được bypass quy tắc này |

Quy tắc review mã cần một người khác tác giả phê duyệt. Với repo một người, điều chỉnh yêu cầu review **mã nguồn** cho phù hợp trước khi bật. Giữ nguyên giới hạn ghi `gitops` và duyệt triển khai trong Jenkins. Các JSON không tự đăng ký Jenkins làm required status check. Muốn chặn merge theo kết quả CI, cần tích hợp báo status đúng SHA lên GitHub trước khi bật check bắt buộc.

> **Điều kiện để bật tự đồng bộ** — tài khoản developer phải bị chặn khi ghi trực tiếp vào `gitops`. Kiểm tra quyền hiệu lực trên GitHub và thử trên repo hoặc nhánh thử nghiệm có cùng ruleset. Nếu gói GitHub không hỗ trợ quy tắc cần thiết, giữ auto-sync tắt và chỉ cho admin Argo CD đồng bộ revision đã duyệt. Giới hạn quyền sửa Application, sync revision tùy ý và quyền ghi trực tiếp Kubernetes theo [RBAC của Argo CD](https://argo-cd.readthedocs.io/en/stable/operator-manual/rbac/).

### Tạo job và phân quyền Jenkins

1. Trong **Manage Jenkins → Credentials**, tạo `orderly-git` kiểu **Username with password** với username GitHub và token chỉ đọc Contents của repo. Cả seed và CI dùng credential này.
2. Chọn **New Item → Pipeline** tên `orderly-seed`, chọn **Pipeline script from SCM → Git**. URL `https://github.com/ThanhMiracle/orderly-micro.git`, credential `orderly-git`, branch `refs/heads/master`, Script Path [`Jenkinsfile`](../Jenkinsfile). Chỉ admin được cấu hình và chạy seed.
3. Bấm **Build Now**. [Job DSL](jenkins/jobs.groovy) tạo `orderly-check`, `orderly-develop` và `orderly-delivery/release`. Kiểm tra các job cũ đã dừng. Chạy `orderly-develop` một lần để thiết lập mốc polling. Pipeline CI nằm tại [ci.Jenkinsfile](jenkins/ci.Jenkinsfile).
4. Vào **orderly-delivery → Credentials**, tạo hai credential dưới đây trong folder. Không tạo chúng ở cấp toàn cục. Chỉ admin được thêm job vào folder này hoặc chọn agent `orderly-release` cho job khác.

| ID | Kiểu | Quyền |
|---|---|---|
| `orderly-harbor` | Username with password | Robot Pull + Push trong project `orderly`. Bật tag immutability và giữ digest đang chạy lẫn bản rollback |
| `orderly-gitops-writer` | GitHub App qua plugin GitHub Branch Source | App ID và private key của App đã đăng ký ở trên. [Git credentials binding](https://plugins.jenkins.io/git/) chỉ lấy credential này sau phê duyệt |

5. Dùng Matrix Authorization hoặc Role Strategy để giới hạn quyền. Tắt đăng ký tự do, anonymous và quyền quản trị mặc định cho mọi tài khoản đăng nhập. Developer chỉ cần Read/Build cho CI, người phụ trách phát hành được Build job release. Chỉ admin có Configure, Replay, sửa script, credential, cấu hình node và quyền quản trị. Không cho phép dùng script console hoặc chỉnh Jenkinsfile qua Replay để bỏ qua duyệt.
6. Trong [service.Jenkinsfile](jenkins/service.Jenkinsfile), sửa danh sách `approvers = ['admin']` qua PR nếu ID đăng nhập Jenkins của quản trị viên khác `admin`. Chỉ điền ID tài khoản admin cụ thể. [Jenkins input](https://www.jenkins.io/doc/pipeline/steps/pipeline-input-step/) cho phép quản trị viên phản hồi bất kể submitter, nên pipeline còn kiểm tra ID trả về lần nữa. Danh sách này độc lập với quyền quản trị Jenkins. Cập nhật khi có thay đổi nhân sự.

### Phát hành có phê duyệt

Vào **orderly-delivery → release → Build with Parameters**. Không có tham số bỏ qua phê duyệt.

| TARGET | Khi dùng |
|---|---|
| `all` | Khởi tạo lab mới trong một lần duyệt hoặc phát hành đồng bộ cả 10 image cùng chart |
| Tên service, ví dụ `orders` | Build, test và thay đúng một Deployment. Giữ nguyên chart cùng tag của service khác |
| `chart` | Cập nhật template và cấu hình dùng chung, giữ nguyên tag hiện có |
| `rollback` | Khôi phục cây GitOps ngay trước commit hiện tại qua một commit mới có phê duyệt |

**Lần đầu dùng `TARGET=all`**. Không tạo nhánh `gitops` bằng cách copy `master`. Nếu nhánh đã có, kiểm tra `Chart.yaml`, `values-ci.yaml` và registry. Nếu còn dùng GHCR, dừng đồng bộ, sao lưu và di chuyển image sang Harbor trước khi cập nhật repository. Script sẽ từ chối khi registry không khớp. Nếu còn Redis trong cụm, sao lưu dữ liệu giỏ hàng và kiểm tra Secret VM ở mục 1 trước khi cho phép prune. Không xóa PVC Redis cũ khi chưa xác minh dữ liệu.

Quy trình cho mỗi lần phát hành gồm các bước sau.

1. Jenkins lấy `master`, lint Helm, kiểm tra YAML, kubeconform và chạy [kiểm thử GitOps](tests/gitops.sh). Với target ứng dụng, Jenkins build và test trước khi push image lên Harbor. Image được ghim theo dạng `192.168.1.105/orderly/orders:<sha>-<build>@sha256:<digest>`.
2. [release.py](scripts/release.py) tạo `dist/changes.patch` và manifest `dist/orderly.yaml` từ phiên bản hiện tại của `gitops`. Mật khẩu không nằm trong các artifact này. Jenkins lưu Git tree ID và giải phóng agent khi chờ.
3. Admin mở build đang dừng tại **Admin approval**. Kiểm tra PR, SHA nguồn, đích `orderly-lab/orderly`, image digest trong Harbor, diff và manifest. Đặc biệt xem tài nguyên bị xóa, Ingress, Secret tham chiếu và VM Redis. Chọn **Approve deployment** hoặc **Abort**. Hết 30 phút, từ chối hoặc sai ID đều dừng trước bước ghi Git. Image ứng viên đã đẩy lên Harbor có thể còn tồn tại.
4. [promote.sh](scripts/promote.sh) kiểm tra lại SHA nguồn, base GitOps và nội dung đã duyệt. Nếu bản duyệt lỗi thời hoặc push bị từ chối, chạy build mới và duyệt lại. Không tự rebase hoặc force-push. Commit lưu `Approved-by`, `Jenkins-build` và `Approved-tree`.
5. Jenkins xuất `dist/deployed-revision` là SHA đã ghi vào Git. Chỉ xác nhận triển khai thành công khi Argo CD báo **Synced + Healthy** tại đúng SHA và health check mục 6 đạt.

```bash
cd "$LAB/orderly-micro"
git fetch origin refs/heads/gitops &&
  git log -1 --format=full FETCH_HEAD &&
  git show FETCH_HEAD:values-ci.yaml
```

## 6. Kết nối Argo CD với repo và triển khai

`make argocd` cài Argo CD trên `.107`, tạo namespace `orderly` trên cụm workload và đăng ký cụm qua Secret `orderly-lab-cluster`. Dùng kubeconfig quản trị **trên .107** để tạo Application. Tài khoản kubectl mặc định ở đây chỉ đọc được một số tài nguyên. Không cần đăng ký lại bằng `argocd cluster add`.

Trước khi mở giao diện, kiểm tra quyền trên cụm workload và tên Secret đăng ký trên cụm quản trị. Kết quả mong đợi là `yes` và `secret/orderly-lab-cluster`.

```bash
kubectl auth can-i create deployments.apps -n orderly --as=system:serviceaccount:orderly:argocd-deployer
ssh ubuntu@192.168.1.107 'sudo kubectl --kubeconfig=/etc/kubernetes/admin.conf -n argocd get secret orderly-lab-cluster -o name'
```

Mở tunnel trên máy quản trị.

```bash
ssh -o ExitOnForwardFailure=yes -L 127.0.0.1:8081:127.0.0.1:8081 ubuntu@192.168.1.107 \
  'sudo kubectl --kubeconfig=/etc/kubernetes/admin.conf -n argocd port-forward svc/argocd-server 8081:443'
```

Giữ cửa sổ này mở. Trong terminal riêng, lấy mật khẩu ban đầu nếu chưa đổi.

```bash
ssh ubuntu@192.168.1.107 'sudo kubectl --kubeconfig=/etc/kubernetes/admin.conf -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo'
```

Mở [Argo CD](https://127.0.0.1:8081) qua tunnel đã xác minh, kiểm tra chứng chỉ tự ký, đăng nhập `admin` và đổi mật khẩu. Trong *Settings → Clusters*, xác nhận `orderly-lab` có URL `https://192.168.1.100:8443`. Với [repo private](https://argo-cd.readthedocs.io/en/stable/user-guide/private-repositories/), vào *Settings → Repositories → Connect Repo*, chọn HTTPS, nhập URL GitHub như seed, username GitHub và token **chỉ đọc** riêng cho Argo CD. Đợi repo hiển thị **Successful**.

[Application](argocd/application.yaml) dùng project `default`, [ref đầy đủ](https://argo-cd.readthedocs.io/en/stable/user-guide/tracking_strategies/) `refs/heads/gitops`, path `.`, release `orderly`. Argo CD đọc `values-deploy.yaml` rồi `values-ci.yaml`. Chỉ apply khi nhánh gitops đã được bảo vệ, bản phát hành đầu tiên đã được duyệt và đích đúng namespace vì [auto-sync, self-heal và prune](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/) đều bật. Khi xóa tài nguyên khỏi Git, Argo CD có thể xóa tài nguyên tương ứng trên cụm.

```bash
cd "$LAB/orderly-micro"
ssh ubuntu@192.168.1.107 'sudo kubectl --kubeconfig=/etc/kubernetes/admin.conf apply -f -' \
  < orderly-infra/argocd/application.yaml
ssh ubuntu@192.168.1.107 'sudo kubectl --kubeconfig=/etc/kubernetes/admin.conf -n argocd get application orderly -w'
```

Đợi **Synced** và **Healthy**, nhấn Ctrl+C. Đối chiếu revision trong Argo CD với commit `gitops` ở mục 5. Trên máy quản trị, kiểm tra workload bằng `KUBECONFIG` đã đặt ở đầu tài liệu.

```bash
kubectl -n orderly get deploy,sts,pod,pvc,ingress
kubectl -n orderly rollout status deployment/web --timeout=5m
kubectl -n orderly rollout status deployment/orders --timeout=5m
kubectl -n orderly get deploy orders -o jsonpath='{.spec.template.spec.containers[0].image}'; echo
curl -fsS --resolve orderly.lab:80:192.168.1.100 http://orderly.lab/health
curl -fsS --resolve orderly.lab:80:192.168.1.100 http://orderly.lab/api/orders/health
```

Kỳ vọng 11 Deployment gồm LocalStack, một StatefulSet RabbitMQ và PVC Bound. Redis chạy ở `.110`. Thêm `192.168.1.100 orderly.lab` vào DNS hoặc hosts để mở [cửa hàng](http://orderly.lab). HTTP chỉ dùng trong lab kín. Cấu hình TLS Secret và `ingress.tlsSecret` trước khi dùng tài khoản thật. LocalStack mô phỏng S3 và có thể mất object khi tạo lại Pod.

### Xác nhận Pod kết nối được VM Redis

Chạy sau khi các Deployment đã sẵn sàng. Lệnh chỉ gửi `PING` và không in mật khẩu. Cả 5 dòng phải có `192.168.1.110 PONG`.

```bash
for app in cart products inventory orders worker; do
  printf '%s ' "$app"
  kubectl -n orderly exec "deployment/$app" -c "$app" -- python -c '
import os, redis
host = os.environ["REDIS_HOST"]
if host != "192.168.1.110":
    raise SystemExit(f"Sai REDIS_HOST: {host}")
client = redis.Redis(host=host, port=6379, password=os.environ["REDIS_PASSWORD"],
                     socket_connect_timeout=3, socket_timeout=3)
if not client.ping():
    raise SystemExit("Redis PING failed")
print(host, "PONG")'
done
```

## 7. Cập nhật, rollback và xử lý lỗi

- **Phát hành riêng** sau khi PR đã vào `master`, chạy job release với `TARGET=orders` hoặc service cần cập nhật. So sánh digest trước và sau đồng bộ.
- **Sửa chart** trong [values-deploy.yaml](helm/orderly/values-deploy.yaml) hoặc template. Nếu đổi template hoặc giá trị mặc định, chạy `bash orderly-infra/scripts/render.sh` và commit cả YAML sinh ra. Sau khi merge, chọn `TARGET=chart`. Thay đổi repo, API hay Application cần admin kiểm tra và áp dụng riêng trên `.107`.

### Rollback

1. Đối chiếu hai commit gần nhất bằng `git fetch origin gitops && git log -2 --stat FETCH_HEAD`. Kiểm tra image cũ còn trong Harbor và schema dữ liệu tương thích.
2. Chọn `TARGET=rollback`. Mở `dist/changes.patch` để xác nhận toàn bộ thay đổi của lần phát hành gần nhất sẽ được hoàn tác. Admin duyệt như mục 5. Bản phát hành đầu tiên chưa có phiên bản để quay lại.
3. Kiểm tra revision và health theo mục 6. GitOps không phục hồi dữ liệu PostgreSQL, Redis hay RabbitMQ. Nếu phải sửa riêng một service đã qua nhiều lần phát hành, tạo hotfix từ master và phát hành service đó. Không push thủ công vào `gitops`.

### Tra cứu lỗi

| Triệu chứng | Cách kiểm tra |
|---|---|
| Job chờ executor | Xem node Online, nhãn `orderly-ci` cho CI hoặc `orderly-release` cho seed và phát hành, tunnel 18080 và tiến trình Java. |
| Redis báo `AuthenticationError` hoặc timeout | Kiểm tra key `REDIS_PASSWORD` trong Secret `orderly-redis`, mật khẩu trên VM, địa chỉ lắng nghe của Redis và đường đi từ hai worker tới `192.168.1.110:6379`. |
| Docker báo x509 hoặc Pod ImagePullBackOff | Kiểm tra CA đúng IP ở Docker daemon và containerd, quyền robot, tag và Secret `harbor-pull`. |
| Git trả 403 | Tách token checkout và token ghi, kiểm tra ruleset nhánh `gitops`, Git tool `Default` và URL HTTPS. |
| Argo CD báo ComparisonError hoặc Forbidden | Kiểm tra nhánh, hai file values, quyền đọc repo, Secret đăng ký cluster và đích VIP. Không đổi đích sang `kubernetes.default.svc`. |
| Pod kẹt Init hoặc CrashLoopBackOff | Xem `kubectl -n orderly describe pod TEN_POD`, `kubectl -n orderly logs TEN_POD -c wait-for-dependencies` và log container chính. Kiểm tra firewall, PG HBA, role, secret và password Redis. |
| RabbitMQ kẹt Pending hoặc permission denied | Kiểm tra PVC, CSI NFS, quyền ghi thư mục dữ liệu và UID/GID 100/101 của image Alpine đang dùng. |
| Ingress trả 404 hoặc Progressing | Kiểm tra Host header, IngressClass `haproxy`, DNS, trạng thái địa chỉ Ingress và NodePort 30080. Thử `kubectl -n orderly port-forward svc/web 18081:80` để cô lập lỗi ingress. |

Nếu Ansible quản lý mật khẩu Redis, khi xoay mật khẩu hãy sửa Vault và chạy lại `make orderly`. Sau khi VM và Secret khớp nhau, chạy `kubectl -n orderly rollout restart deployment/cart deployment/products deployment/inventory deployment/orders deployment/worker` để các Pod đọc mật khẩu mới, rồi kiểm tra lại ở mục 6. Đổi Secret ứng dụng không tự đổi mật khẩu đã lưu trong PostgreSQL hoặc RabbitMQ.
