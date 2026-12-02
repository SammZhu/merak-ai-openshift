# 版本与验证记录

## 当前入口与工作流

2026-12-02 建立本仓库。用户随后明确指定手工步骤为默认入口，Ansible 保留为备用；相应文档和手工 YAML 已同步。目标 OpenShift 4.22、Merak Operator 0.3.0，在线、amd64、全新独立 namespace。**当前 Ansible 实现尚未在真实集群完成安装/重跑/恢复验收。** 实际完成的本地测试见 CI 和维护说明；不能把历史手工记录改写为新入口已验证。

## 为什么从 OperatorHub 安装

历史 0.1.0 声明的目录范围为 `v4.8-v4.14`，在原 4.22 实验集群没有 PackageManifest，因此当时通过 `operator-sdk run bundle` 创建临时 Catalog 安装。该测试方式不是本仓库主入口。

0.3.0 的公开 annotations 修正为 `v4.22`；发布记录列出已更新 4.22 等认证索引，因此本项目使用官方目录的 Subscription，但仍在用户集群检查实际可见性。

- [0.3.0 CSV](https://github.com/redhat-openshift-ecosystem/certified-operators/blob/main/operators/merak-ai-agent/0.3.0/manifests/merak-ai-agent.clusterserviceversion.yaml)
- [0.3.0 Bundle annotations](https://github.com/redhat-openshift-ecosystem/certified-operators/blob/main/operators/merak-ai-agent/0.3.0/metadata/annotations.yaml)
- [PR #9928 发布摘要](https://github.com/redhat-openshift-ecosystem/certified-operators/pull/9928#issuecomment-6439287068)

## 0.1.0 与 0.3.0

检查时，两版各 8 个 Bundle 文件，6 个完全相同，主要差异是 CSV 版本、OpenShift 范围和 `olm.skipRange`。控制器镜像 digest 相同，因而内置 Chart 仍相同；关联业务镜像 digest 也未改变。不能把 Bundle 升版等同于产品功能已升级。

0.3.0 中 `olm.skipRange: '>=1.0.0 <0.3.0'` 是空区间，且 CSV 未增加 replaces。实际 FBC channel graph 可能另行定义路径，因此不能只凭 CSV 断言可以或不能升级。本项目**不执行旧环境升级或临时 Catalog 迁移**。

## 历史现场证据的边界

此前在 OpenShift 4.22.17 手工安装 0.1.0：五类业务组件运行、三个 PVC Bound、外部 HTTPS Route 可访问。控制器原 128Mi 限制发生过 OOM，后来限制监听 namespace。业务功能未完成整体验收。

NooBaa 另有独立 S3 接口测试证据：上传下载、分段上传、预签名 HTTPS 成功；没有接入 Merak 完成端到端验证。这个实验不能被当成本仓库已支持 NooBaa/知识库的证据。

公开资料只引用产品版本和去敏结论，不分发历史环境地址、真实配置、账号口令、API Key、原始业务日志、厂家内置开发凭据或提取出的应用源码。

## 上游机制参考

- [OpenShift Operator 安装及 Subscription 配置](https://docs.redhat.com/en/documentation/openshift_container_platform/4.22/html/operators/administrator-tasks)
- [OLM 升级图与 skipRange](https://olm.operatorframework.io/docs/concepts/olm-architecture/operator-catalog/creating-an-update-graph/)
- [Ansible kubernetes.core.k8s](https://docs.ansible.com/projects/ansible/latest/collections/kubernetes/core/k8s_module.html)
- [Ansible kubernetes.core.k8s_info](https://docs.ansible.com/projects/ansible/latest/collections/kubernetes/core/k8s_info_module.html)

## 本次 0.3.0 手工现场验证（进行中）

使用新环境的 Bastion，只读确认 OpenShift 4.22.22、五节点 Ready、默认 Ceph RBD，以及 certified-operators 中 alpha/0.3.0 可见。

发现环境已有另一个 0.3.0 控制器：OperatorGroup 虽限定其 namespace，但启动日志仍为 Watching all namespaces。未改动该安装，也未创建第二套实例；正在等待原维护者协调或用户授权收窄已有控制器范围。已在该 Bastion 验证手工示例的 `oc process --local` 生成和 `oc create --dry-run=client`，均成功；仅生成仓库外的私有文件，没有创建 CR 或 namespace。不能把预检通过描述为全新手工安装已完成。

公开记录只保留去敏结论，不包含此环境域名、SSH 入口、用户名或口令。后续实际结果再更新本节。
