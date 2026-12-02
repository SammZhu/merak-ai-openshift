# Merak AI on OpenShift

面向**已经拥有 OpenShift 集群**的用户，以 Ansible 为主入口安装 Merak AI Agent Operator 和应用实例。无需 RHDP、GitOps、OpenShift AI 或 Operator SDK；不创建集群，不替换官方 Catalog，也不提供产品许可证。

**当前目标：OpenShift 4.22、Merak Operator 0.3.0、在线安装、独立命名空间。** 这是第三方部署辅助项目，不是 Isoftstone 或 Red Hat 的官方产品安装器。

## 从这里开始

按照 [一步一步安装指南](docs/installation.md)准备 Linux 控制端、凭据和非敏感配置。以下命令在**能访问集群的 Linux Bastion/控制端**运行；不需要在个人电脑配置客户端。

```bash
git clone https://github.com/SammZhu/merak-ai-openshift.git
cd merak-ai-openshift
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ansible-galaxy collection install -r ansible/requirements.yml

# 使用管理员提供的 kubeconfig，不把文件放在 Git 仓库中。
export KUBECONFIG="$HOME/.kube/config"
mkdir -p "$HOME/.config/merak-ai-openshift"
cp examples/profile.yml "$HOME/.config/merak-ai-openshift/profile.yml"

cd ansible
ansible-playbook preflight.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
ansible-playbook operator.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
# 到 OpenShift 控制台检查刚创建的 InstallPlan，再显式批准并安装目标版本。
ansible-playbook install.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml" -e merak_approve_installplan=true
```

`install.yml` 默认**不创建公网 Route**。先按[首次访问与初始账号处理](docs/installation.md#6-首次访问和初始账号)通过本地端口转发完成账号处理，再设置私有 profile 中的 `merak_admin_password_changed: true`：

```bash
# 仍在 ansible/ 目录，仍使用同一个 kubeconfig 和 profile。
ansible-playbook expose.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
ansible-playbook verify.yml -e @"$HOME/.config/merak-ai-openshift/profile.yml"
```

## 范围与验证状态

- 自动化覆盖：预检、官方目录 Subscription、指定 InstallPlan 审批、单命名空间监听、私有凭据生成、实例创建、PVC/工作负载及健康检查、独立 HTTPS Route。
- 默认实例是**基础启动配置**：禁用厂家开发环境地址；没有配置可用的对象存储、Embedding 或聊天模型。页面可访问不代表这些业务可用。
- 初始产品账号由厂家提供，首次口令变更仍需用户在产品中完成；该步骤没有伪装成无人值守自动化。
- 历史现场证据：0.1.0 在 OpenShift 4.22.17 手动安装，五类组件及 HTTPS 页面可用。0.3.0 Bundle 引用同一个控制器镜像。
- **本仓库的新 Ansible 工作流尚未在真实集群完整执行。** 本地语法、模板与失败保护检查不能替代现场验收，也不构成厂家支持声明。

## 导航

| 内容 | 文档 |
| --- | --- |
| 安装前提、每一步命令、预期结果 | [安装指南](docs/installation.md) |
| 参数、私有状态、镜像与存储 | [配置说明](docs/configuration.md) |
| 基础验收与业务功能逐项验收 | [验收说明](docs/acceptance.md) |
| OLM、镜像、PVC、OOM、Route 故障 | [故障排查](docs/troubleshooting.md) |
| 凭据、权限与公开发布边界 | [安全说明](SECURITY.md) |
| 0.1.0/0.3.0 比较及历史证据 | [版本与验证记录](docs/versions.md) |
| 本地开发、测试和更新入口核对 | [维护说明](CONTRIBUTING.md) |

集群级影响：OLM 会按上游 Bundle 安装 CRD、ClusterRole/Binding 等。`WATCH_NAMESPACE` 仅限制控制器监听范围，**不会缩减上游声明的集群级权限**。已有其他 Merak 控制器、旧实例或生产数据时不要直接运行本项目；升级与迁移暂不覆盖。
