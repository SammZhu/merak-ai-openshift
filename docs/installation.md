# 手工安装 Merak AI：一步一步操作

这是默认安装指南，适用于已有 **OpenShift 4.22 / Linux amd64** 的用户。只使用 `oc`、YAML 和控制台检查，不需要 Ansible、Helm、GitOps 或 Operator SDK。[Ansible 方法](ansible-installation.md)保留为备用；手工与备用基础安装方法不要对同一实例混用；[知识库实验](knowledge-lab.md)则是明确支持手工实例的独立扩展。

当前目标是 Operator **0.3.0** 和基础应用启动。OpenShift 与 Merak 的管理员身份不同。本文不包含任何实际环境的地址、账号口令、API Key 或 kubeconfig；产品初始账号向厂家索取。

## 1. 安装前准备

在能访问集群的 **Linux Bastion** 操作，准备 `git`、`curl` 和与集群匹配的 `oc`。`oc` 可从自己的 OpenShift 控制台「帮助 → 命令行工具」下载，由组织按标准方式安装。无需在个人电脑安装或配置 Kubernetes 客户端。

管理员在 Bastion 提供有效 kubeconfig，或指导完成正常 `oc login`。不要把 Token/密码写入仓库、示例或工单。

```bash
oc whoami
oc whoami --show-server
oc version --client
oc get clusterversion
oc get nodes
oc get sc
```

继续前确认：

- API 指向预期集群，OpenShift 为 4.22，amd64 节点 Ready。
- 安装身份有权安装 Operator 的 CRD 和集群级 RBAC；普通项目用户应由集群管理员完成 Operator 安装阶段。
- 有**一个可用的默认 StorageClass**，可动态提供 RWO PVC，至少能满足默认 35Gi 申请。容量和 CSI 可用性需要实际确认；上游 Chart 不支持通过 values 选择非默认类。
- 节点可访问并拉取 `registry.cn-beijing.aliyuncs.com`、`registry.redhat.io` 相关镜像；仓库授权由管理员配置。本文不修改全局 pull-secret。
- DNS、Ingress、CA 正常；不关闭 TLS 校验来绕过问题。
- 管理员确认没有其他 Merak 控制器跨 namespace 管理本次实例；独立 namespace 不等于 RBAC 隔离。

先列出已有安装：

```bash
oc get csv -A | grep -i merak
oc get deployments -A -l app.kubernetes.io/name=merak-operator
```

如果已有安装，由维护者检查该控制器实际 `WATCH_NAMESPACE` 和启动日志。即使它的 OperatorGroup 只指向自己的 namespace，日志仍可能是 `Watching all namespaces`。这种情况下先协调现有维护者收窄范围，再开始第二套安装；不要擅自停止、删除或修改他人的控制器。授权后的最小变更步骤见[已有控制器的范围处理](existing-controller-scope.md)。

本手册统一使用 namespace=`merak-ai-agent`、instance=`merak`。如果需要更名，必须同步修改所有手工 YAML、模板参数和命令，不只改一处。

## 2. 获取资料，确认 OperatorHub 目录

```bash
git clone https://github.com/SammZhu/merak-ai-openshift.git
cd merak-ai-openshift
oc get catalogsource certified-operators -n openshift-marketplace
oc get packagemanifest merak-ai-agent -n openshift-marketplace \
  -o jsonpath='{.status.catalogSource}{"\n"}{range .status.channels[*]}{.name}{" "}{.currentCSV}{"\n"}{end}'
```

预期源为 `certified-operators`，`alpha` 通道头版本为 `merak-ai-agent.v0.3.0`，CatalogSource 的连接状态应为 READY。也可在控制台 OperatorHub 搜索 Merak 查看详情，但**本手册接下来用 YAML 创建 Subscription，不要再从 UI 重复点 Install**。

如果包缺失、源不正确或头版本已改变，先停止，确认实际发布信息及本指南的版本适用性。不要把全局目录切到旧版，也不要直接沿用历史 SDK 临时安装方式。

## 3. 创建专用 namespace 与 OperatorGroup

先只读检查：

```bash
oc get namespace merak-ai-agent --ignore-not-found
```

**应该没有输出。** 如果 namespace 已存在，先联系原使用者，停止以下新装操作，不接管或覆盖它。确认未占用后，在仓库根目录执行：

```bash
oc create -f examples/manual/namespace.yaml
oc create -f examples/manual/operatorgroup.yaml
```

OperatorGroup 的 `targetNamespaces` 仅为 `merak-ai-agent`。namespace 使用手工安装专用标记，备用 Ansible 入口不会自动接管它。

## 4. 创建订阅，检查并批准准确的安装计划

```bash
oc create -f examples/manual/subscription.yaml
oc get subscription merak-ai-agent -n merak-ai-agent
oc get installplans -n merak-ai-agent
```

Subscription 已声明：

- 官方 `certified-operators` 源、`alpha` 通道、`startingCSV: merak-ai-agent.v0.3.0`。
- `installPlanApproval: Manual`，不会自动批准未来升级。
- `WATCH_NAMESPACE=merak-ai-agent`，从启动时限定监听范围。
- 控制器 requests 100m/128Mi、limits 500m/512Mi。512Mi 已通过本次基础启动验证，依据历史 128Mi OOM 调整；不是业务容量保证。

等 Subscription 产生 InstallPlanRef 后获取准确计划名：

```bash
PLAN=$(oc get subscription merak-ai-agent -n merak-ai-agent \
  -o jsonpath='{.status.installPlanRef.name}')
printf 'InstallPlan: %s\n' "$PLAN"
oc get installplan "$PLAN" -n merak-ai-agent -o yaml
oc get subscription merak-ai-agent -n merak-ai-agent -o jsonpath='{.metadata.uid}{"\n"}'
```

如果 PLAN 为空，等待一会后重新读取，不继续执行审批命令。人工核对：

1. 计划在 `merak-ai-agent`，ownerReferences 对应当前 Subscription 的 UID。
2. `spec.clusterServiceVersionNames` 仅包含 `merak-ai-agent.v0.3.0`。
3. 审阅 CRD、权限与镜像影响。上游 Bundle 包含集群级权限，监听范围限制不会自动缩减这些权限。

只有确认准确计划后批准：

```bash
oc patch installplan "$PLAN" -n merak-ai-agent --type=merge \
  -p '{"spec":{"approved":true}}'
oc wait csv/merak-ai-agent.v0.3.0 -n merak-ai-agent \
  --for=jsonpath='{.status.phase}'=Succeeded --timeout=600s
oc rollout status deployment/merak-operator-controller-manager \
  -n merak-ai-agent --timeout=300s
```

若 CSV 尚未出现就收到 NotFound，先用 `oc get csv -n merak-ai-agent` 确认对象已创建，再重跑 wait；不要重复创建订阅。

## 5. 核对控制器实际监听范围

```bash
oc get operatorgroup merak-manual -n merak-ai-agent \
  -o jsonpath='{.spec.targetNamespaces}{"\n"}'
oc get deployment merak-operator-controller-manager -n merak-ai-agent \
  -o jsonpath='{.spec.template.spec.containers[0].env}{"\n"}{.spec.template.spec.containers[0].resources}{"\n"}'
oc logs deployment/merak-operator-controller-manager -n merak-ai-agent --tail=50
```

应看到 `WATCH_NAMESPACE=merak-ai-agent`，并在当前 Pod 启动日志看到 `Watching namespaces` 和该 namespace。若日志仍为 `Watching all namespaces`，先停止实例创建，检查 Subscription 配置是否生效及滚动更新状态；不要只凭 OperatorGroup 判断隔离已生效。

## 6. 在私有目录生成一次实例配置

**不要直接使用控制台示例里的空 `spec: {}`。** 上游 Chart 默认值包含开发环境服务和预填凭据。仓库提供的 OpenShift Template 会生成本次 DB、Redis 和 JWT 值，并清空开发服务地址。

在同一 Bastion、同一登录 context、仓库根目录执行：

```bash
umask 077
CLUSTER_UID=$(oc get namespace kube-system -o jsonpath='{.metadata.uid}')
export MERAK_STATE_DIR="$HOME/.local/state/merak-ai-openshift/manual/$CLUSTER_UID/merak-ai-agent/merak"
mkdir -p "$MERAK_STATE_DIR"
chmod 700 "$MERAK_STATE_DIR"

# 子 shell 的 noclobber 保证已有私有文件不会被覆盖。
( set -o noclobber; oc process --local \
    -f examples/manual/instance-template.yaml -o yaml \
    > "$MERAK_STATE_DIR/instance.yaml" )
chmod 600 "$MERAK_STATE_DIR/instance.yaml"
oc create --dry-run=client -f "$MERAK_STATE_DIR/instance.yaml" -o name
```

预期 dry-run 只打印资源名称，不输出密码。模板的 `${...}` 只在 Bastion 处理，生成文件包含秘密，位于仓库外。私有文件若已存在，noclobber 会拒绝覆盖：**保留原文件，确认其属于本集群，不删除重生密码**。本地生成失败时先检查文件完整性，不应用空文件或半成品。

该文件包含：

- `MerakAIAgent/merak`，`fullnameOverride: merak`。
- 三个新生成的值：PostgreSQL 密码、Redis 密码、JWT secret。
- 20Gi PostgreSQL、5Gi Redis、10Gi skill-data。
- 已审阅 CSV 的关联镜像 digest（通过 Chart 支持的 `tag@sha256:digest` 固定）。
- 对象存储 `localhost:9000` 占位，MatrixOne/MOI/Embedding 地址和凭据为空；**没有完成这些功能配置**。

需要调整容量或配置时，只编辑私有副本：

```bash
vi "$MERAK_STATE_DIR/instance.yaml"
```

不要打印或公开提交整个 CR；上游 spec/status 均可能包含凭据。当前没有 existingSecret 支持；HTTPS 对象存储、模型与知识库配置另见[配置说明](configuration.md)。

## 7. 创建产品实例并等待组件就绪

```bash
oc create -f "$MERAK_STATE_DIR/instance.yaml"
oc get merakaiagent -n merak-ai-agent
oc get deployments,statefulsets,pods,pvc,services -n merak-ai-agent
```

等待 Operator 生成资源。资源尚未出现时先观察上面的列表，待 Deployment/StatefulSet 出现后逐条执行：

```bash
oc rollout status deployment/merak-backend -n merak-ai-agent --timeout=600s
oc rollout status deployment/merak-scheduler -n merak-ai-agent --timeout=600s
oc rollout status deployment/merak-web -n merak-ai-agent --timeout=600s
oc rollout status deployment/merak-redis -n merak-ai-agent --timeout=600s
oc rollout status statefulset/merak-postgres -n merak-ai-agent --timeout=600s
oc get pvc -n merak-ai-agent
```

三个 PVC 应为 Bound，五类组件都 Ready。数据库首次初始化阶段后端可能暂时重启；持续失败则按[排障说明](troubleshooting.md)调查，不反复重建实例。

上游后端没有 HTTP readinessProbe，首次迁移和导入依赖时，Pod/Deployment 可能先显示 Ready/Available，但端口还没监听。先查看日志，确认出现 `Application startup complete`：

```bash
oc logs deployment/merak-backend -n merak-ai-agent --tail=50
```

再检查后端健康接口，返回 healthy：

```bash
oc exec deployment/merak-backend -n merak-ai-agent -- \
  /app/backend/.venv/bin/python -c \
  'import urllib.request; print(urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=10).read().decode())'
```

若首次检查暂时 Connection refused，先检查迁移和启动日志，等待后重新执行健康请求；不要把容器 Running 当作 HTTP 已就绪，也不要删除数据库或实例来重试。持续失败则按排障说明处理。

**持久化检查：** 在上传文档或开始记录需要保留的会话前，按[重启前核对 PostgreSQL 数据目录](acceptance.md#重启前核对-postgresql-数据目录)检查实际目录和 PVC 的对应关系。当前验收的镜像与 Chart 组合存在[挂载路径不匹配](troubleshooting.md#postgresql-重启后数据丢失)。PVC Bound 和 HTTP 健康都不能确认数据库文件落在卷上。

## 8. 首次访问与初始账号

在 Bastion 另开一个终端，同一 kubeconfig：

```bash
oc port-forward --address=127.0.0.1 -n merak-ai-agent svc/merak-web 18080:8080
```

如果浏览器不在 Bastion，在个人电脑另开 SSH 本地转发（这是 SSH 操作，不安装本地 Kubernetes 客户端）：

```bash
ssh -N -L 18080:127.0.0.1:18080 <Bastion的SSH别名>
```

访问 <http://127.0.0.1:18080>，使用厂家提供的初始账号，不把口令写进 GitHub。当前 UI 改密入口未验证；0.3.0 已实测下面的自身用户 API 方法。仅操作本次新实例的产品账号，不使用 OpenShift 管理员身份。

在 Bastion 再开一个终端，将后端仅转发到 loopback：

```bash
oc port-forward --address=127.0.0.1 -n merak-ai-agent svc/merak-backend 18000:8000
```

若浏览器不在 Bastion，在个人电脑另开 SSH 转发：

```bash
ssh -N -L 18000:127.0.0.1:18000 <Bastion的SSH别名>
```

打开 <http://127.0.0.1:18000/docs>，在当前实例的 API 文档逐项操作。以下 API 请求已实测，Swagger 按钮交互未做端到端验证：

1. 展开 `POST /api/v1/auth/login`，用厂家提供的邮箱及初始密码执行登录，预期 HTTP 200。私下记录响应中自身用户的 `id` 和 `access_token`。
2. 点击 Authorize，使用该 Bearer access token 授权；不要向其他站点发送 Token 或公开截图。
3. 展开 `PATCH /api/v1/users/{user_id}`，填写自身 `id`，请求 JSON 只保留 `password` 字段并输入新密码，执行后应返回 200。现场使用随机 16 位、包含大小写字母、数字和特殊字符的密码。
4. 用新密码重新调用登录应返回 200，初始密码应返回 401。两项都通过才算完成，不只凭 PATCH 成功创建 Route。
5. 新密码保存到组织密码管理器，或 Bastion 仓库外私有文件（目录 700、文件 600）。清除 Swagger 授权并关闭 API 页面。

如果接口或 schema 不符，停止并联系厂家，不直接修改数据库。完成后在各临时终端 Ctrl+C 结束 port-forward 与 SSH 转发。

## 9. 单独创建 HTTPS Route

在完成账号处理、确认允许对外开放后，在 Bastion 执行。先检查是否已有同名 Route；如已有则核对归属，不覆盖别人的入口：

```bash
oc get route merak -n merak-ai-agent --ignore-not-found
oc create route edge merak --service=merak-web --port=http \
  --insecure-policy=Redirect -n merak-ai-agent
oc get route merak -n merak-ai-agent
oc get route merak -n merak-ai-agent \
  -o jsonpath='{range .status.ingress[*].conditions[*]}{.type}{"="}{.status}{"\n"}{end}'
```

应为 `Admitted=True`。获取本集群 URL 并验证 HTTPS，不使用历史集群域名：

```bash
MERAK_HOST=$(oc get route merak -n merak-ai-agent -o jsonpath='{.spec.host}')
printf 'https://%s\n' "$MERAK_HOST"
curl -sS -o /dev/null --connect-timeout 10 --max-time 30 \
  -w 'HTTPS status: %{http_code}\n' "https://$MERAK_HOST"
```

预期 HTTPS 200，再从用户浏览器验证。TLS 为 edge termination，HTTP 重定向 HTTPS，使用集群 Ingress 证书。上游 Chart 虽有 `web.ingress` 参数但没有对应资源模板，因此 Route 是**额外创建的资源**。

## 10. 验收与保存

先按[模型与聊天指南](model-chat.md)配置自己的 API；如需验证文件和知识库，可继续[可选知识库实验](knowledge-lab.md)，再按[验收说明](acceptance.md)逐项记录。基础通过条件是 CSV、控制器监听范围、五类组件、PVC、后端健康、Route 和浏览器访问；**不等于模型对话、知识库、文件服务和恢复全部可用**。

保存私有的 `instance.yaml`、kubeconfig 和必要的去敏操作记录；不要公开完整 CR/Secret 或原始应用日志。重试只观察或重跑失败的等待命令，不重新生成密码，不直接删除 CR/namespace/PVC。升级、卸载和数据库恢复不属于本手册。

若要更新已创建实例，先备份数据并审查私有 YAML 及镜像变化，再由管理员决定变更方式；本文只覆盖全新安装，不给出无差别 apply 或强制接管命令。

参考：[OpenShift Template 与参数](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/building_applications/creating-applications)。[验证记录](versions.md)区分历史实验、本地检查与本次现场结果。
