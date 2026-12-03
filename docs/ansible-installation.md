# 备用方法：Ansible 安装 Merak AI

默认入口是[手工安装指南](installation.md)。本页是可选备用方法，适用于尚未手工创建 namespace/实例的环境；不要用它接管手工安装。

本指南面向已有 OpenShift 的使用者。主流程是 Ansible 原生 Roles/Tasks，不是旧 Shell/Python 安装脚本的包装。示例只包含公开产品信息，不包含任何实际环境地址、Token、密码或 API Key。

## 1. 确认前提

- **OpenShift 4.22**，Linux amd64 工作节点。其他版本虽可能被发布目录收录，本工作流主动拒绝未经本项目适配的版本。
- 使用集群管理员授权的安装身份。普通项目用户不能自行安装 CRD 和集群级 RBAC；请让管理员完成 Operator 阶段。后续最小权限委派不在此版本中实现。
- 标准 OLM、健康的 `openshift-marketplace/certified-operators` CatalogSource，能找到 `merak-ai-agent`，`alpha` 头版本为 `merak-ai-agent.v0.3.0`。如目录已更新到其他版本，先停止并审查，不自动改版本。
- 一个可动态提供 RWO PVC 的**默认 StorageClass**；默认申请 20Gi + 5Gi + 10Gi，共 35Gi。预检只确认默认类存在，不能证明容量或存储服务正常。
- 集群节点能拉取 `registry.cn-beijing.aliyuncs.com` 和 `registry.redhat.io` 中的认证关联镜像；Red Hat 仓库授权由管理员预先配置。项目不收集或自动更改全局 pull-secret。
- 集群 API、DNS、Ingress 可用；控制端及浏览器信任相应证书。不要用关闭 TLS 校验代替配置 CA。
- **没有另一个 Merak 控制器跨命名空间管理本实例。** 请管理员确认实际 WATCH_NAMESPACE 与启动日志；独立命名空间不能防止别的控制器监听它，仅看 OperatorGroup 不够。本项目的预检不会自动检查/修正其他 namespace 的控制器。项目拒绝接管旧命名空间、旧 Subscription 或旧 CR。

无需先安装 Argo CD、OpenShift AI、MinIO 或 Ansible Automation Platform。模型 API、对象存储和知识库依赖属于后续业务配置，不是本指南默认启用的服务。

## 2. 准备 Linux Bastion / Ansible 控制端

以下命令都在能访问 API 的 Linux 控制端执行。RHEL 8.10/9 且已启用所需软件源时，可由管理员准备：

```bash
sudo dnf install -y git python3.12 python3.12-pip
```

其他 Linux 发行版由系统管理员提供 Python 3.11 或更高版本，下面相应替换解释器命令。使用虚拟环境，避免修改系统 Python。

```bash
git clone https://github.com/SammZhu/merak-ai-openshift.git
cd merak-ai-openshift
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ansible-galaxy collection install -r ansible/requirements.yml
ansible-playbook --version
```

这里安装的是仓库固定的工具基线；工具版本变化需要重新测试。下载这些依赖还需要控制端能访问 GitHub、PyPI 和 Ansible Galaxy，或使用组织已批准的镜像源。

管理员将 kubeconfig 安全放到控制端仓库之外。也可在控制端使用组织提供的 `oc` 完成正常登录，随后使用其 kubeconfig：

```bash
export KUBECONFIG="$HOME/.kube/config"
test -f "$KUBECONFIG"
```

`KUBECONFIG` 应指向**单个文件**。多上下文时在私有 profile 中指定 `merak_context`。有效身份、CA 和访问权由 kubeconfig 决定，不要在命令行或 vars 中直接填写 API Token。

Ansible 阶段通过 Kubernetes Python 客户端访问 API，不依赖 `oc`。第 6 步的临时端口转发和排障参考命令需要 `oc`：请从你自己的 OpenShift 控制台 **帮助 → 命令行工具** 下载匹配集群版本的 Linux 客户端，按组织要求安装在该控制端，并用 `oc version --client` 确认。项目不会在个人电脑或控制端自动安装/替换 `oc`。

## 3. 准备不含秘密的安装参数

仍在项目根目录：

```bash
mkdir -p "$HOME/.config/merak-ai-openshift"
cp examples/profile.yml "$HOME/.config/merak-ai-openshift/profile.yml"
chmod 600 "$HOME/.config/merak-ai-openshift/profile.yml"
```

编辑该文件，确定使用一个**尚不存在的独立命名空间**。默认 namespace=`merak-ai-agent`、instance=`merak`。后续每一步都传入同一个 profile；资源命名按 instance 生成，不能运行中途改名。

默认外部服务地址为空或本地占位，不会连接厂家旧开发环境。不需要提前填写 DB/JWT 密码；安装时自动生成，并保存在控制端仓库外的私有目录。

## 4. 只读预检，准备 Operator 安装计划

```bash
cd ansible
ansible-playbook preflight.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
```

预期：打印 OpenShift 版本、目标 CSV 和默认存储类，无集群资源变更。失败时先按[故障排查](troubleshooting.md)修复；不要通过改全局目录、跳过证书校验或给旧命名空间补标签绕过保护。

创建专用 Namespace、OperatorGroup 和 Manual Subscription：

```bash
ansible-playbook operator.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
```

预期：显示一个 InstallPlan 名称及其 CSV 列表。此命令不批准新的计划、不创建业务实例。到控制台 **Operators → Installed Operators** 选择目标命名空间，查看 Subscription / InstallPlan 的 YAML（控制台路径可能随版本调整）。也可以在控制端只读查看：

```bash
# 以下默认名称仅适用于未修改 profile 的情况。
oc get subscriptions,installplans -n merak-ai-agent
oc get installplan <上一步显示的计划名> -n merak-ai-agent -o yaml
```

核对 CSV 必须仅为 `merak-ai-agent.v0.3.0`，以及 CRD、权限和镜像影响。上游 Operator 有集群级 Secret 等资源权限；本项目不会把它重新包装为最小权限 Operator。

## 5. 显式批准并部署基础实例

审批人确认后，在同一个 `ansible/` 目录执行：

```bash
ansible-playbook install.yml \
  -e @"$HOME/.config/merak-ai-openshift/profile.yml" \
  -e merak_approve_installplan=true
```

流程只批准当前 Subscription 所引用、CSV 严格匹配的 InstallPlan。后续升级仍是 Manual；外来计划、多 CSV 计划或新版本会被拒绝。

随后生成/复用本地私有密码，创建 `MerakAIAgent`，等待五类应用组件、三个 PVC 和后端 `/health`。控制器通过 Subscription 从一开始设置 `WATCH_NAMESPACE` 和 512Mi 内存上限；后者针对历史 128Mi OOM，不是已验证的容量承诺。

关联业务镜像通过上游 Chart 支持的 tag 字段组合 `tag@sha256:digest`，固定到已审阅 CSV 的 digest，避免 tag 漂移。实际兼容性仍需新集群验证。

预期：Operator CSV Succeeded、Deployments Available、PostgreSQL Ready、PVC Bound、后端健康响应。**此时不会自动创建外部 Route，也没有完成业务验收。**

## 6. 首次访问和初始账号

在控制端另开终端，使用同一 kubeconfig（自定义 namespace/instance 时替换名称）：

```bash
oc port-forward --address=127.0.0.1 \
  -n merak-ai-agent svc/merak-web 18080:8080
```

如果浏览器位于另一台电脑，用该电脑的终端建立到控制端的 SSH 本地转发：

```bash
ssh -N -L 18080:127.0.0.1:18080 <控制端SSH别名>
```

浏览器打开 <http://127.0.0.1:18080>。只绑定回环地址，不使用 `0.0.0.0`。这是管理员首次访问的临时通道，不是生产入口。

向厂家索取该版本有效的初始账号和口令，登录后按厂家支持的方式修改初始口令。**本仓库不发布口令，也未验证当前 UI 的改密流程。** 如果产品没有可确认的改密方式，暂停外部 Route 阶段，联系厂家提供操作说明；不要仅为了通过断言而填写确认标志。本项目不会执行未经验证的 SQL 改密或账户删除。

关闭临时访问时，在端口转发终端按 Ctrl+C。

## 7. 创建外部 HTTPS Route

完成初始账号处理后，在私有 profile 中设置：

```yaml
merak_admin_password_changed: true
```

这是操作人确认，不代表 Playbook 已验证密码。在 `ansible/` 目录执行：

```bash
ansible-playbook expose.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
```

独立创建 edge TLS Route，指向 `<instance>-web` Service 的 `http` 端口（8080），HTTP 重定向 HTTPS，使用集群 Ingress 证书。输出当前新集群的 URL，并从控制端验证 HTTPS 200；没有硬编码历史集群域名。

上游 Chart 的 `web.ingress` 参数没有实际模板，因此 Route 是本项目管理的额外资源。

## 8. 验收、保存状态与后续操作

```bash
ansible-playbook verify.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
```

依据[验收说明](acceptance.md)分别记录基础部署和业务功能结果。`verify.yml` 不执行写操作，但会在后端 Pod 中发起本地 `/health` GET，并在 Route 存在时请求其 HTTPS 首页。

私有状态目录为 `~/.local/state/merak-ai-openshift/<集群UID>/<命名空间>/<实例>/`，文件 600、叶目录 700。备份该目录和 kubeconfig，遵从组织的秘密管理策略。更换控制端时应恢复原状态，禁止为同一数据库实例重新生成密码。

只支持同一控制端、同一 profile 串行重试。暂不支持并发部署、接管旧安装、0.1.0 升级、数据迁移、卸载和恢复自动化。不要删除 CR 或 namespace 来“修复”失败，可能导致 PVC/数据丢失。

`--check` 只检查本地参数且跳过集群访问，**不是在线预检，也不证明可部署**。新集群验收前先看[验证边界](versions.md)。

## 与知识库扩展的边界

本文是备用的基础安装入口，不接管手工实例。[知识库实验](knowledge-lab.md)中的两个独立 Playbook 专门扩展手工归属的验证实例，与本基础安装 Role 的归属和 profile 不同；不要把两份 profile 混用。基础 Ansible 安装仍未完成真实新集群验收，不能借用知识库扩展的实测结果作证明。
