# 已有控制器时，先收窄监听范围

这是手工安装指南的可选前置处理，不是要求每个用户修改现有 Operator。**只能在原维护者授权后操作**；若它本来就管理多个 namespace，不能直接收窄到一个 namespace。

## 1. 先确认实际行为

由管理员列出现有 Merak 安装、所有 MerakAIAgent 实例，检查原控制器的 Deployment 环境变量、OperatorGroup 和当前 Pod 日志。OperatorGroup 即使仅选择本 namespace，控制器也可能因为缺少 `WATCH_NAMESPACE` 而记录 `Watching all namespaces`。

```bash
oc get csv -A | grep -i merak
oc get merakaiagents.merak.example.com -A
```

确定原维护者希望保留的范围。以下变量由维护者填写真实名称（示意值不是通用部署参数）：

```bash
OLD_NS=existing-merak
OLD_SUB=merak-ai-agent
```

## 2. 私下备份

```bash
umask 077
BACKUP_DIR="$HOME/.local/state/merak-scope-backup/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
oc get subscription "$OLD_SUB" -n "$OLD_NS" -o yaml > "$BACKUP_DIR/subscription.yaml"
oc get deployment merak-operator-controller-manager -n "$OLD_NS" -o yaml > "$BACKUP_DIR/deployment.yaml"
oc get service,route,statefulset,pvc -n "$OLD_NS" -o json > "$BACKUP_DIR/other-resources.json"
```

备份在仓库外，不公开提交；现有配置中可能包含敏感字段。不要删除原 Subscription、CSV、Deployment、CRD 或实例。

## 3. 只修改 Subscription 的一个环境变量

```bash
oc edit subscription "$OLD_SUB" -n "$OLD_NS"
```

在现有 `spec.config.env` 列表中加入或更新唯一的 `WATCH_NAMESPACE`，value 填写 `OLD_NS` 的实际值。以下为嵌入示意，**不要用它覆盖整个已有 config/env**：

```yaml
spec:
  config:
    env:
      - name: WATCH_NAMESPACE
        value: existing-merak
```

保留所有其他 env、envFrom、resources、volume、通道和目录设置。通过 Subscription 配置让 OLM 更新 Deployment，避免直接修改 Deployment 后被 OLM 覆盖。

本次现场操作使用带原 resourceVersion 的 merge patch，预先读取旧 env、只替换 WATCH_NAMESPACE，并保留其他项。若采用 patch-file，也必须先审阅生成的私有 patch，不用固定列表覆盖原 env。

## 4. 等待新配置与滚动更新，核对日志

```bash
oc get deployment merak-operator-controller-manager -n "$OLD_NS" \
  -o jsonpath='{.spec.template.spec.containers[0].env}{"\n"}'
oc rollout status deployment/merak-operator-controller-manager -n "$OLD_NS" --timeout=180s
oc logs deployment/merak-operator-controller-manager -n "$OLD_NS" --tail=50
```

必须先确认 Deployment 已注入新值，再判断 rollout 完成；如果 OLM 尚未更新模板，旧 Deployment 的 rollout 可能立刻报告成功。确保查看的是新 Pod 的启动日志，明确显示 `Watching namespaces` 和预期 namespace，而不是旧进程的历史日志。

正常滚动更新会替换控制器 Pod，这是此次设置的预期影响，不是删除原安装。核对原 Subscription 的其他 spec、Deployment 的其他 spec 及原 Service/Route 等资源未改变。

## 5. 再安装独立实例

范围确认后才继续[手工指南](installation.md)第 3 步，在新的 namespace 安装第二个控制器，并为它独立配置 `WATCH_NAMESPACE`。

不必删除原安装。若配置不被当前控制器识别、原安装有未知业务依赖或无法确认安全范围，先停止并协调维护者；删除原 Operator 可能影响共享 CRD、权限或实例，不是默认排障方式。
